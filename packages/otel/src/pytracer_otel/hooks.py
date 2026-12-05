"""Replay a model call in any framework: a hook on the model clients themselves.

pyTracer's adapters replay a framework's model calls at the framework's own call
boundary. A framework with no adapter (Strands, Pydantic AI, Google ADK, a
hand-written loop) still calls a provider's client, so the hook sits there, on:

- OpenAI chat completions and the Responses API (``create``, ``stream=True`` or
  not, the ``stream`` helpers, and ``parse`` for structured outputs);
- Anthropic messages (``create``, ``stream=True`` or not, and the ``stream``
  helper; beta included);
- AWS Bedrock Converse and ConverseStream (boto3's ``bedrock-runtime``; every
  other AWS call passes through untouched);
- Google Gemini (google-genai's ``generate_content`` and
  ``generate_content_stream``).

Sync and async clients alike. Each call goes through pyTracer's op path, where it
is recorded, or served from a recording at replay.

A call is keyed by :func:`~pytracer_otel.messages.model_call_input`, the GenAI
conventions' message form without call ids, so a model call imported from a trace
(``pytracer import``) matches the same call made at replay. What a recording holds
is served back in the client's own types:

- a recording made through the hook holds the provider's response (or, for a
  stream, its chunks), served as it was;
- an imported recording holds the GenAI output messages, from which the hook
  builds the provider's response, or a stream of its chunks, with the same text,
  tool calls and finish reason.

A live stream is read to its end before the framework sees it (recorded whole),
so a recorded run is not streamed token by token; the chunks are the same.

    from pytracer_otel import instrument_model_clients

    hooks = instrument_model_clients()   # every installed client
    ...
    hooks.uninstall()

``pytracer run`` installs the hooks itself while it replays an imported recording.
Calls made through a framework adapter's own seam are recorded once, by the adapter.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from pytracer_sdk import SpanKind
from pytracer_sdk.seam import ClassSeams, acall_through, call_through, key_data

from .messages import (
    model_call_input,
    model_call_name,
    native_part,
    normalize_messages,
    output_format,
    parse_json,
    stop_sequences,
    tool_choice,
    tool_names,
)

Settings = dict[str, Any]  # model_call_input's keyword arguments: tools, choice, stop, output

REPLAY_ID = "pytracer-replay"


# --- streams served back to the framework -----------------------------------------


class ReplayedResponse:
    """Stands in for the HTTP response a client's stream carries.

    There is none at replay, and a recorded live stream was read whole first; the
    SDKs' stream helpers only read its headers and close it.
    """

    status_code = 200

    def __init__(self) -> None:
        self.headers: dict[str, str] = {}

    def close(self) -> None:
        pass

    async def aclose(self) -> None:
        pass


class ReplayedStream:
    """A recorded stream's chunks, used the way a client's ``Stream`` is."""

    def __init__(self, items: list[Any]) -> None:
        self._items = list(items)
        self._iterator: Iterator[Any] = iter(self._items)
        self.response = ReplayedResponse()

    def __iter__(self) -> Iterator[Any]:
        return self._iterator

    def __next__(self) -> Any:
        return next(self._iterator)

    def __enter__(self) -> ReplayedStream:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._iterator = iter(())


class AsyncReplayedStream:
    """Async counterpart of :class:`ReplayedStream`."""

    def __init__(self, items: list[Any]) -> None:
        self._items = list(items)
        self._index = 0
        self.response = ReplayedResponse()

    def __aiter__(self) -> AsyncReplayedStream:
        return self

    async def __anext__(self) -> Any:
        if self._index >= len(self._items):
            raise StopAsyncIteration
        self._index += 1
        return self._items[self._index - 1]

    async def __aenter__(self) -> AsyncReplayedStream:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def close(self) -> None:
        self._index = len(self._items)


# --- reading the GenAI output of an imported recording ----------------------------


def _is_genai_output(value: Any) -> bool:
    return isinstance(value, Mapping) and isinstance(value.get("messages"), list)


@dataclass
class _Answer:
    text: str | None
    tool_calls: list[dict[str, Any]]  # {"id", "name", "arguments"}
    finish: str  # "stop", "tool_call" or "length"
    model: str | None


def _answer(output: Mapping[str, Any], model: str | None) -> _Answer:
    texts: list[str] = []
    calls: list[dict[str, Any]] = []
    finish_reasons = list(output.get("finish_reasons") or [])
    for message in normalize_messages(output.get("messages")) or []:
        if message.get("finish_reason"):
            finish_reasons.append(message["finish_reason"])
        for part in message.get("parts") or []:
            if part.get("type") == "text" and part.get("content"):
                texts.append(str(part["content"]))
            elif part.get("type") == "tool_call":
                arguments = part.get("arguments")
                calls.append(
                    {
                        "id": part.get("id") or f"call_{len(calls)}",
                        "name": part.get("name"),
                        "arguments": arguments if arguments is not None else {},
                    }
                )
    reason = str(finish_reasons[0]).lower() if finish_reasons else ""
    if "length" in reason or "max_tokens" in reason:
        finish = "length"
    elif calls or "tool" in reason:
        finish = "tool_call"
    else:
        finish = "stop"
    return _Answer("".join(texts) or None, calls, finish, output.get("model") or model)


def _json_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value)


# --- OpenAI chat completions ------------------------------------------------------

_OPENAI_FINISH = {"stop": "stop", "tool_call": "tool_calls", "length": "length"}


def _openai_request(kwargs: Mapping[str, Any]) -> tuple[str | None, list[dict[str, Any]]]:
    messages = [key_data(m) for m in kwargs.get("messages") or []]
    return kwargs.get("model"), normalize_messages(messages) or []


def _openai_tool_calls(answer: _Answer) -> list[dict[str, Any]]:
    return [
        {
            "id": call["id"],
            "type": "function",
            "function": {"name": call["name"], "arguments": _json_text(call["arguments"])},
        }
        for call in answer.tool_calls
    ]


def _openai_response(output: Mapping[str, Any], model: str | None) -> Any:
    from openai.types.chat import ChatCompletion

    answer = _answer(output, model)
    return ChatCompletion.model_validate(
        {
            "id": REPLAY_ID,
            "object": "chat.completion",
            "created": 0,
            "model": answer.model or "",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": _OPENAI_FINISH[answer.finish],
                    "message": {
                        "role": "assistant",
                        "content": answer.text,
                        "tool_calls": _openai_tool_calls(answer) or None,
                    },
                }
            ],
        }
    )


def _openai_chunks(output: Mapping[str, Any], model: str | None) -> list[Any]:
    from openai.types.chat import ChatCompletionChunk

    answer = _answer(output, model)
    base = {"id": REPLAY_ID, "object": "chat.completion.chunk", "created": 0, "model": answer.model or ""}

    def chunk(delta: dict[str, Any], finish: str | None = None) -> Any:
        choice = {"index": 0, "delta": delta, "finish_reason": finish}
        return ChatCompletionChunk.model_validate({**base, "choices": [choice]})

    chunks = [chunk({"role": "assistant", "content": answer.text})]
    for index, call in enumerate(_openai_tool_calls(answer)):
        chunks.append(chunk({"tool_calls": [{"index": index, **call}]}))
    chunks.append(chunk({}, _OPENAI_FINISH[answer.finish]))
    return chunks


def _openai_tokens(response: Any) -> int | None:
    usage = getattr(response, "usage", None)
    return getattr(usage, "total_tokens", None)


# --- Anthropic messages -----------------------------------------------------------

_ANTHROPIC_STOP = {"stop": "end_turn", "tool_call": "tool_use", "length": "max_tokens"}


def _anthropic_request(kwargs: Mapping[str, Any]) -> tuple[str | None, list[dict[str, Any]]]:
    messages: list[dict[str, Any]] = []
    system = key_data(kwargs.get("system"))
    if isinstance(system, str) and system:
        messages.append({"role": "system", "parts": [native_part(system)]})
    elif isinstance(system, list) and system:
        messages.append({"role": "system", "parts": [native_part(b) for b in system]})
    for message in kwargs.get("messages") or []:
        message = key_data(message)
        content = message.get("content")
        blocks = [content] if isinstance(content, str) else content or []
        messages.append(
            {"role": str(message.get("role") or "user"), "parts": [native_part(b) for b in blocks]}
        )
    return kwargs.get("model"), messages


def _anthropic_blocks(answer: _Answer) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    if answer.text:
        blocks.append({"type": "text", "text": answer.text})
    for call in answer.tool_calls:
        arguments = parse_json(call["arguments"])
        blocks.append(
            {
                "type": "tool_use",
                "id": call["id"],
                "name": call["name"],
                "input": arguments if isinstance(arguments, Mapping) else {"input": arguments},
            }
        )
    return blocks


def _anthropic_message(answer: _Answer, content: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": REPLAY_ID,
        "type": "message",
        "role": "assistant",
        "model": answer.model or "",
        "content": content,
        "stop_reason": _ANTHROPIC_STOP[answer.finish],
        "stop_sequence": None,
        "usage": {"input_tokens": 0, "output_tokens": 0},
    }


def _anthropic_response(output: Mapping[str, Any], model: str | None) -> Any:
    from anthropic.types import Message

    answer = _answer(output, model)
    return Message.model_validate(_anthropic_message(answer, _anthropic_blocks(answer)))


def _anthropic_events(output: Mapping[str, Any], model: str | None) -> list[Any]:
    from anthropic import types

    answer = _answer(output, model)
    start = _anthropic_message(answer, [])
    start["stop_reason"] = None
    events: list[Any] = [
        types.RawMessageStartEvent.model_validate({"type": "message_start", "message": start})
    ]
    for index, block in enumerate(_anthropic_blocks(answer)):
        if block["type"] == "text":
            opened: dict[str, Any] = {"type": "text", "text": ""}
            delta: dict[str, Any] = {"type": "text_delta", "text": block["text"]}
        else:
            opened = {**block, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
        events += [
            types.RawContentBlockStartEvent.model_validate(
                {"type": "content_block_start", "index": index, "content_block": opened}
            ),
            types.RawContentBlockDeltaEvent.model_validate(
                {"type": "content_block_delta", "index": index, "delta": delta}
            ),
            types.RawContentBlockStopEvent.model_validate({"type": "content_block_stop", "index": index}),
        ]
    events += [
        types.RawMessageDeltaEvent.model_validate(
            {
                "type": "message_delta",
                "delta": {"stop_reason": _ANTHROPIC_STOP[answer.finish], "stop_sequence": None},
                "usage": {"output_tokens": 0},
            }
        ),
        types.RawMessageStopEvent.model_validate({"type": "message_stop"}),
    ]
    return events


def _anthropic_tokens(response: Any) -> int | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    return (getattr(usage, "input_tokens", 0) or 0) + (getattr(usage, "output_tokens", 0) or 0)


# --- AWS Bedrock Converse ---------------------------------------------------------

_BEDROCK_OPERATIONS = {"Converse": False, "ConverseStream": True}
_BEDROCK_STOP = {"stop": "end_turn", "tool_call": "tool_use", "length": "max_tokens"}


def _bedrock_call(args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> tuple[Any, Mapping[str, Any]]:
    """(operation name, parameters) of a botocore ``_make_api_call``."""
    operation = args[0] if args else kwargs.get("operation_name")
    params = args[1] if len(args) > 1 else kwargs.get("api_params")
    return operation, params if isinstance(params, Mapping) else {}


def _bedrock_request(
    _attr: str, args: tuple[Any, ...], kwargs: Mapping[str, Any]
) -> tuple[str | None, list[dict[str, Any]]] | None:
    operation, params = _bedrock_call(args, kwargs)
    if operation not in _BEDROCK_OPERATIONS:
        return None  # any other AWS call goes through untouched
    messages: list[dict[str, Any]] = []
    system = [native_part(b) for b in params.get("system") or [] if "text" in b]
    if system:
        messages.append({"role": "system", "parts": system})
    for message in params.get("messages") or []:
        parts = [native_part(block) for block in message.get("content") or []]
        messages.append({"role": str(message.get("role") or "user"), "parts": parts})
    model = params.get("modelId")
    return (str(model) if model else None), messages


def _bedrock_settings(_attr: str, args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> Settings:
    params = _bedrock_call(args, kwargs)[1]
    tools = params.get("toolConfig") or {}
    return {
        "tools": tool_names(tools.get("tools")),
        "choice": tool_choice(tools.get("toolChoice")),
        "stop": stop_sequences((params.get("inferenceConfig") or {}).get("stopSequences")),
    }


def _bedrock_is_stream(_attr: str, args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> bool:
    return bool(_BEDROCK_OPERATIONS.get(_bedrock_call(args, kwargs)[0]))


def _bedrock_blocks(answer: _Answer) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = [{"text": answer.text}] if answer.text else []
    for call in answer.tool_calls:
        arguments = parse_json(call["arguments"])
        blocks.append(
            {
                "toolUse": {
                    "toolUseId": call["id"],
                    "name": call["name"],
                    "input": arguments if isinstance(arguments, Mapping) else {"input": arguments},
                }
            }
        )
    return blocks


_BEDROCK_USAGE = {"inputTokens": 0, "outputTokens": 0, "totalTokens": 0}


def _bedrock_response(output: Mapping[str, Any], model: str | None) -> Any:
    answer = _answer(output, model)
    return {
        "output": {"message": {"role": "assistant", "content": _bedrock_blocks(answer)}},
        "stopReason": _BEDROCK_STOP[answer.finish],
        "usage": dict(_BEDROCK_USAGE),
        "metrics": {"latencyMs": 0},
    }


def _bedrock_events(output: Mapping[str, Any], model: str | None) -> list[Any]:
    answer = _answer(output, model)
    events: list[Any] = [{"messageStart": {"role": "assistant"}}]
    for index, block in enumerate(_bedrock_blocks(answer)):
        if "toolUse" in block:
            use = block["toolUse"]
            events.append(
                {
                    "contentBlockStart": {
                        "start": {"toolUse": {"toolUseId": use["toolUseId"], "name": use["name"]}},
                        "contentBlockIndex": index,
                    }
                }
            )
            delta: dict[str, Any] = {"toolUse": {"input": json.dumps(use["input"])}}
        else:
            delta = {"text": block["text"]}
        events += [
            {"contentBlockDelta": {"delta": delta, "contentBlockIndex": index}},
            {"contentBlockStop": {"contentBlockIndex": index}},
        ]
    events += [
        {"messageStop": {"stopReason": _BEDROCK_STOP[answer.finish]}},
        {"metadata": {"usage": dict(_BEDROCK_USAGE), "metrics": {"latencyMs": 0}}},
    ]
    return events


def _bedrock_tokens(response: Any) -> int | None:
    usage = response.get("usage") if isinstance(response, Mapping) else None
    return usage.get("totalTokens") if isinstance(usage, Mapping) else None


# --- Google Gemini (google-genai) -------------------------------------------------


def _field(obj: Any, name: str, camel: str) -> Any:
    """A field of a google-genai config, given as its pydantic type or a dict."""
    if isinstance(obj, Mapping):
        return obj.get(name, obj.get(camel))
    return getattr(obj, name, None)


def _gemini_content(content: Any) -> dict[str, Any]:
    if isinstance(content, Mapping) and "parts" in content:
        role = str(content.get("role") or "user")
        return {
            "role": "assistant" if role == "model" else role,
            "parts": [native_part(p) for p in content.get("parts") or []],
        }
    return {"role": "user", "parts": [native_part(content)]}


def _gemini_request(
    _attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]
) -> tuple[str | None, list[dict[str, Any]]]:
    contents = key_data(kwargs.get("contents"))
    messages: list[dict[str, Any]] = []
    # Read field by field: a config's tools may be Python functions, which a whole
    # dump of the config cannot carry.
    system = key_data(_field(kwargs.get("config"), "system_instruction", "systemInstruction"))
    if system:
        parts = (
            [native_part(p) for p in system] if isinstance(system, list) else _gemini_content(system)["parts"]
        )
        messages.append({"role": "system", "parts": parts})
    if isinstance(contents, list) and not any(isinstance(c, Mapping) and "parts" in c for c in contents):
        # A list of parts (or strings) is one user turn.
        messages.append({"role": "user", "parts": [native_part(p) for p in contents]})
    else:
        messages.extend(_gemini_content(c) for c in (contents if isinstance(contents, list) else [contents]))
    model = kwargs.get("model")
    return (str(model) if model else None), messages


def _gemini_settings(_attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> Settings:
    config = kwargs.get("config")
    tools = _field(config, "tools", "tools")
    offered = [t if callable(t) and not hasattr(t, "model_dump") else key_data(t) for t in tools or []]
    schema = _field(config, "response_schema", "responseSchema") or _field(
        config, "response_json_schema", "responseJsonSchema"
    )
    mime = _field(config, "response_mime_type", "responseMimeType")
    return {
        "tools": tool_names(offered),
        "choice": tool_choice(key_data(_field(config, "tool_config", "toolConfig"))),
        "stop": stop_sequences(_field(config, "stop_sequences", "stopSequences")),
        "output": output_format(schema) or ({"mime_type": mime} if mime and mime != "text/plain" else None),
    }


def _gemini_is_stream(attr: str, _args: tuple[Any, ...], _kwargs: Mapping[str, Any]) -> bool:
    return attr == "generate_content_stream"


def _gemini_response(output: Mapping[str, Any], model: str | None) -> Any:
    from google.genai import types

    answer = _answer(output, model)
    parts: list[dict[str, Any]] = [{"text": answer.text}] if answer.text else []
    for call in answer.tool_calls:
        arguments = parse_json(call["arguments"])
        parts.append(
            {
                "function_call": {
                    "id": call["id"],
                    "name": call["name"],
                    "args": arguments if isinstance(arguments, Mapping) else {"input": arguments},
                }
            }
        )
    return types.GenerateContentResponse.model_validate(
        {
            "candidates": [
                {
                    "index": 0,
                    "content": {"role": "model", "parts": parts},
                    "finish_reason": "MAX_TOKENS" if answer.finish == "length" else "STOP",
                }
            ],
            "model_version": answer.model,
        }
    )


def _gemini_chunks(output: Mapping[str, Any], model: str | None) -> list[Any]:
    return [_gemini_response(output, model)]


def _gemini_tokens(response: Any) -> int | None:
    usage = getattr(response, "usage_metadata", None)
    return getattr(usage, "total_token_count", None)


# --- OpenAI Responses -------------------------------------------------------------


def _responses_text(content: Any) -> list[dict[str, Any]]:
    if isinstance(content, str):
        return [native_part(content)] if content else []
    return [
        native_part(
            {k: v for k, v in block.items() if k != "annotations"} if isinstance(block, Mapping) else block
        )
        for block in content or []
    ]


def _responses_request(kwargs: Mapping[str, Any]) -> tuple[str | None, list[dict[str, Any]]]:
    """The Responses API's ``instructions`` and ``input`` items as GenAI messages.

    A function call is its own item there, while chat completions put it on the
    assistant message: it joins the assistant message before it, so the same turns
    key alike through either API. Reasoning items (opaque, encrypted) are left out.
    """
    messages: list[dict[str, Any]] = []
    instructions = kwargs.get("instructions")
    if isinstance(instructions, str) and instructions:
        messages.append({"role": "system", "parts": [{"type": "text", "content": instructions}]})
    items = key_data(kwargs.get("input"))
    if isinstance(items, str):
        items = [{"role": "user", "content": items}]
    for item in items or []:
        kind = item.get("type")
        if kind == "reasoning":
            continue
        if kind == "function_call":
            call = {
                "type": "tool_call",
                "id": item.get("call_id"),
                "name": item.get("name"),
                "arguments": parse_json(item.get("arguments")),
            }
            if messages and messages[-1]["role"] == "assistant":
                messages[-1]["parts"].append(call)
            else:
                messages.append({"role": "assistant", "parts": [call]})
        elif kind == "function_call_output":
            output = item.get("output")
            if isinstance(output, list):  # a list of content parts: their text
                output = "".join(
                    str(p.get("content", "")) for p in _responses_text(output) if p.get("type") == "text"
                )
            part = {"type": "tool_call_response", "id": item.get("call_id"), "response": parse_json(output)}
            messages.append({"role": "tool", "parts": [part]})
        elif "role" in item:
            role = str(item.get("role"))
            messages.append(
                {
                    "role": "system" if role == "developer" else role,
                    "parts": _responses_text(item.get("content")),
                }
            )
        else:
            messages.append({"role": "assistant", "parts": [{k: v for k, v in item.items() if k != "id"}]})
    return kwargs.get("model"), messages


def _responses_items(answer: _Answer) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if answer.text:
        items.append(
            {
                "type": "message",
                "id": "msg_replay",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": answer.text, "annotations": []}],
            }
        )
    for index, call in enumerate(answer.tool_calls):
        items.append(
            {
                "type": "function_call",
                "id": f"fc_replay_{index}",
                "call_id": call["id"],
                "name": call["name"],
                "arguments": _json_text(call["arguments"]),
                "status": "completed",
            }
        )
    return items


def _responses_body(answer: _Answer, items: list[dict[str, Any]], status: str) -> dict[str, Any]:
    return {
        "id": REPLAY_ID,
        "object": "response",
        "created_at": 0,
        "model": answer.model or "",
        "output": items,
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
        "status": status,
        "incomplete_details": {"reason": "max_output_tokens"} if answer.finish == "length" else None,
    }


def _responses_response(output: Mapping[str, Any], model: str | None) -> Any:
    from openai.types.responses import Response

    answer = _answer(output, model)
    status = "incomplete" if answer.finish == "length" else "completed"
    return Response.model_validate(_responses_body(answer, _responses_items(answer), status))


def _responses_events(output: Mapping[str, Any], model: str | None) -> list[Any]:
    from openai.types.responses import ResponseStreamEvent
    from pydantic import TypeAdapter

    answer = _answer(output, model)
    items = _responses_items(answer)
    status = "incomplete" if answer.finish == "length" else "completed"
    events: list[dict[str, Any]] = [
        {"type": "response.created", "response": _responses_body(answer, [], "in_progress")}
    ]
    for index, item in enumerate(items):
        where = {"item_id": item["id"], "output_index": index}
        if item["type"] == "message":
            text = item["content"][0]["text"]
            events += [
                {
                    "type": "response.output_item.added",
                    "output_index": index,
                    "item": {**item, "content": [], "status": "in_progress"},
                },
                {
                    "type": "response.content_part.added",
                    **where,
                    "content_index": 0,
                    "part": {"type": "output_text", "text": "", "annotations": []},
                },
                {
                    "type": "response.output_text.delta",
                    **where,
                    "content_index": 0,
                    "delta": text,
                    "logprobs": [],
                },
                {
                    "type": "response.output_text.done",
                    **where,
                    "content_index": 0,
                    "text": text,
                    "logprobs": [],
                },
                {
                    "type": "response.content_part.done",
                    **where,
                    "content_index": 0,
                    "part": item["content"][0],
                },
            ]
        else:
            events += [
                {
                    "type": "response.output_item.added",
                    "output_index": index,
                    "item": {**item, "arguments": "", "status": "in_progress"},
                },
                {"type": "response.function_call_arguments.delta", **where, "delta": item["arguments"]},
                {
                    "type": "response.function_call_arguments.done",
                    **where,
                    "name": item["name"],
                    "arguments": item["arguments"],
                },
            ]
        events.append({"type": "response.output_item.done", "output_index": index, "item": item})
    events.append(
        {
            "type": "response.incomplete" if status == "incomplete" else "response.completed",
            "response": _responses_body(answer, items, status),
        }
    )
    adapter: TypeAdapter[Any] = TypeAdapter(ResponseStreamEvent)
    return [adapter.validate_python({**event, "sequence_number": n}) for n, event in enumerate(events)]


# --- structured outputs: parse() ---------------------------------------------------


def _omit() -> Any:
    from openai import _types

    return getattr(_types, "omit", None) or _types.NOT_GIVEN


def _plain(result: Any, module: str, name: str) -> Any:
    """A parsed response as the plain response it parses: the parsed values are
    rebuilt from it, and a plain one serializes without pydantic's warnings."""
    cls = getattr(importlib.import_module(module), name)
    return cls.model_validate(result.model_dump(mode="json", warnings=False, exclude_none=True))


def _parse_chat(served: Any, kwargs: Mapping[str, Any]) -> Any:
    """``chat.completions.parse``'s result: the completion parsed into the response format."""
    from openai.lib._parsing._completions import parse_chat_completion

    return parse_chat_completion(
        response_format=kwargs.get("response_format", _omit()),
        input_tools=kwargs.get("tools", _omit()),
        chat_completion=served,
    )


def _parse_responses(served: Any, kwargs: Mapping[str, Any]) -> Any:
    """``responses.parse``'s result: the response parsed into the text format."""
    from openai.lib._parsing._responses import parse_response

    return parse_response(
        text_format=kwargs.get("text_format", _omit()),
        input_tools=kwargs.get("tools", _omit()),
        response=served,
    )


# --- the providers and the hook itself ---------------------------------------------

Request = Callable[
    [str, tuple[Any, ...], Mapping[str, Any]], "tuple[str | None, list[dict[str, Any]]] | None"
]


def _kwargs_request(
    read: Callable[[Mapping[str, Any]], tuple[str | None, list[dict[str, Any]]]],
) -> Request:
    return lambda _attr, _args, kwargs: read(kwargs)


def _tools(kwargs: Mapping[str, Any]) -> Settings:
    """Offered tools and tool choice as OpenAI, the Responses API and Anthropic pass them."""
    return {
        "tools": tool_names(key_data(kwargs.get("tools"))),
        "choice": tool_choice(key_data(kwargs.get("tool_choice"))),
    }


def _openai_settings(_attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> Settings:
    return {
        **_tools(kwargs),
        "stop": stop_sequences(kwargs.get("stop")),
        "output": output_format(kwargs.get("response_format")),
    }


def _responses_settings(_attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> Settings:
    text = key_data(kwargs.get("text"))
    fmt = kwargs.get("text_format") or (text.get("format") if isinstance(text, Mapping) else None)
    return {**_tools(kwargs), "output": output_format(fmt)}


def _anthropic_settings(_attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> Settings:
    config = key_data(kwargs.get("output_config"))
    fmt = kwargs.get("output_format") or (config.get("format") if isinstance(config, Mapping) else None)
    return {
        **_tools(kwargs),
        "stop": stop_sequences(kwargs.get("stop_sequences")),
        "output": output_format(fmt),
    }


def _key(
    provider: _Provider,
    attr: str,
    args: tuple[Any, ...],
    kwargs: Mapping[str, Any],
    model: str | None,
    messages: list[dict[str, Any]],
) -> dict[str, Any]:
    return model_call_input(model, messages, **provider.settings(attr, args, kwargs))


def _stream_flag(_attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> bool:
    return bool(kwargs.get("stream"))


def _never(_attr: str, _args: tuple[Any, ...], _kwargs: Mapping[str, Any]) -> bool:
    return False


@dataclass(frozen=True)
class _Target:
    module: str
    cls: str
    methods: tuple[str, ...]
    is_async: bool
    # "call": the method makes the model call; "stream_manager": it returns a
    # manager whose request is made when the ``with`` block is entered.
    hook: str = "call"


@dataclass(frozen=True)
class _Provider:
    package: str  # the distribution's import name, checked before anything is imported
    targets: tuple[_Target, ...]
    # The call's model and messages, or None when the method call is not a model call.
    request: Request
    is_stream: Callable[[str, tuple[Any, ...], Mapping[str, Any]], bool]
    response: Callable[[Mapping[str, Any], str | None], Any]
    chunks: Callable[[Mapping[str, Any], str | None], list[Any]]
    tokens: Callable[[Any], int | None]
    # Where a streaming call's chunks are in its result, and how they are handed back
    # (Bedrock returns {"stream": events}; the others return the stream itself).
    stream_items: Callable[[Any], Any] = lambda result: result
    stream_result: Callable[[Any], Any] = lambda stream: stream
    # The settings beside the messages that change the answer (offered tools, tool
    # choice, stop sequences, output format), for the key.
    settings: Callable[[str, tuple[Any, ...], Mapping[str, Any]], Settings] = lambda _attr, _args, _kwargs: {}
    # A last step on a whole (not streamed) result, given the call's arguments
    # (``parse`` turns the response into the requested structured output).
    finish: Callable[[Any, Mapping[str, Any]], Any] = lambda result, _kwargs: result
    # What a live whole result is recorded as (``parse`` records the plain response;
    # ``finish`` parses it again, live and at replay alike).
    record: Callable[[Any], Any] = lambda result: result


_CHAT = "openai.resources.chat.completions"
_RESPONSES = "openai.resources.responses"
_OPENAI_CHAT = dict(
    request=_kwargs_request(_openai_request),
    settings=_openai_settings,
    response=_openai_response,
    chunks=_openai_chunks,
    tokens=_openai_tokens,
)
_OPENAI_RESPONSES = dict(
    request=_kwargs_request(_responses_request),
    settings=_responses_settings,
    response=_responses_response,
    chunks=_responses_events,
    tokens=_openai_tokens,
)
_ANTHROPIC = dict(
    request=_kwargs_request(_anthropic_request),
    settings=_anthropic_settings,
    response=_anthropic_response,
    chunks=_anthropic_events,
    tokens=_anthropic_tokens,
)

# Each name covers every call on that client that reaches the model: ``chat.completions``
# ``create`` and ``parse`` (whose ``stream`` helper calls ``create``), the Responses
# API's ``create`` and ``parse`` (likewise), Anthropic's ``create`` and its ``stream``
# helper, Bedrock's Converse operations and Gemini's ``generate_content`` methods.
PROVIDERS: dict[str, tuple[_Provider, ...]] = {
    "openai": (
        _Provider(
            "openai",
            (
                _Target(_CHAT, "Completions", ("create",), False),
                _Target(_CHAT, "AsyncCompletions", ("create",), True),
            ),
            is_stream=_stream_flag,
            **_OPENAI_CHAT,  # type: ignore[arg-type]
        ),
        _Provider(
            "openai",
            (
                _Target(_CHAT, "Completions", ("parse",), False),
                _Target(_CHAT, "AsyncCompletions", ("parse",), True),
            ),
            is_stream=_never,
            finish=_parse_chat,
            record=lambda result: _plain(result, "openai.types.chat", "ChatCompletion"),
            **_OPENAI_CHAT,  # type: ignore[arg-type]
        ),
        _Provider(
            "openai",
            (
                _Target(_RESPONSES, "Responses", ("create",), False),
                _Target(_RESPONSES, "AsyncResponses", ("create",), True),
            ),
            is_stream=_stream_flag,
            **_OPENAI_RESPONSES,  # type: ignore[arg-type]
        ),
        _Provider(
            "openai",
            (
                _Target(_RESPONSES, "Responses", ("parse",), False),
                _Target(_RESPONSES, "AsyncResponses", ("parse",), True),
            ),
            is_stream=_never,
            finish=_parse_responses,
            record=lambda result: _plain(result, "openai.types.responses", "Response"),
            **_OPENAI_RESPONSES,  # type: ignore[arg-type]
        ),
    ),
    "anthropic": (
        _Provider(
            "anthropic",
            (
                _Target("anthropic.resources.messages", "Messages", ("create",), False),
                _Target("anthropic.resources.messages", "AsyncMessages", ("create",), True),
                _Target("anthropic.resources.beta.messages", "Messages", ("create",), False),
                _Target("anthropic.resources.beta.messages", "AsyncMessages", ("create",), True),
                _Target("anthropic.resources.messages", "Messages", ("stream",), False, "stream_manager"),
                _Target("anthropic.resources.messages", "AsyncMessages", ("stream",), True, "stream_manager"),
                _Target(
                    "anthropic.resources.beta.messages", "Messages", ("stream",), False, "stream_manager"
                ),
                _Target(
                    "anthropic.resources.beta.messages", "AsyncMessages", ("stream",), True, "stream_manager"
                ),
            ),
            is_stream=_stream_flag,
            **_ANTHROPIC,  # type: ignore[arg-type]
        ),
    ),
    "bedrock": (
        _Provider(
            "botocore",
            (_Target("botocore.client", "BaseClient", ("_make_api_call",), False),),
            _bedrock_request,
            _bedrock_is_stream,
            _bedrock_response,
            _bedrock_events,
            _bedrock_tokens,
            stream_items=lambda result: result["stream"],
            stream_result=lambda stream: {"stream": stream},
            settings=_bedrock_settings,
        ),
    ),
    "gemini": (
        _Provider(
            "google.genai",
            (
                _Target(
                    "google.genai.models", "Models", ("generate_content", "generate_content_stream"), False
                ),
                _Target(
                    "google.genai.models",
                    "AsyncModels",
                    ("generate_content", "generate_content_stream"),
                    True,
                ),
            ),
            _gemini_request,
            _gemini_is_stream,
            _gemini_response,
            _gemini_chunks,
            _gemini_tokens,
            settings=_gemini_settings,
        ),
    ),
}


def _serve(
    provider: _Provider,
    served: Any,
    model: str | None,
    stream: bool,
    is_async: bool,
    kwargs: Mapping[str, Any],
) -> Any:
    """What the client returns: the recorded response, or one built from GenAI output."""
    if _is_genai_output(served):
        served = provider.chunks(served, model) if stream else provider.response(served, model)
    if not stream:
        return provider.finish(served, kwargs)
    items = list(served) if isinstance(served, (list, tuple)) else [served]
    return provider.stream_result(AsyncReplayedStream(items) if is_async else ReplayedStream(items))


def _sync_hook(provider: _Provider) -> Callable[[str, Callable[..., Any]], Callable[..., Any]]:
    def make(attr: str, original: Callable[..., Any]) -> Callable[..., Any]:
        def call(self: Any, *args: Any, **kwargs: Any) -> Any:
            request = provider.request(attr, args, kwargs)
            if request is None:
                return original(self, *args, **kwargs)
            model, messages = request
            stream = provider.is_stream(attr, args, kwargs)

            def live() -> Any:
                result = original(self, *args, **kwargs)
                return list(provider.stream_items(result)) if stream else provider.record(result)

            served = call_through(
                live,
                kind=SpanKind.LLM,
                name=model_call_name(model),
                input=_key(provider, attr, args, kwargs, model, messages),
                tokens=None if stream else provider.tokens,
            )
            return _serve(provider, served, model, stream, False, kwargs)

        return call

    return make


def _async_hook(provider: _Provider) -> Callable[[str, Callable[..., Any]], Callable[..., Any]]:
    def make(attr: str, original: Callable[..., Any]) -> Callable[..., Any]:
        async def call(self: Any, *args: Any, **kwargs: Any) -> Any:
            request = provider.request(attr, args, kwargs)
            if request is None:
                return await original(self, *args, **kwargs)
            model, messages = request
            stream = provider.is_stream(attr, args, kwargs)

            async def live() -> Any:
                result = await original(self, *args, **kwargs)
                return (
                    [item async for item in provider.stream_items(result)]
                    if stream
                    else provider.record(result)
                )

            served = await acall_through(
                live,
                kind=SpanKind.LLM,
                name=model_call_name(model),
                input=_key(provider, attr, args, kwargs, model, messages),
                tokens=None if stream else provider.tokens,
            )
            return _serve(provider, served, model, stream, True, kwargs)

        return call

    return make


def _request_slot(manager: Any) -> str | None:
    """The attribute holding a stream manager's pending request (name-mangled)."""
    return next((name for name in vars(manager) if name.endswith("__api_request")), None)


def _stream_manager_hook(
    provider: _Provider, is_async: bool
) -> Callable[[str, Callable[..., Any]], Callable[..., Any]]:
    """Hook a ``stream`` helper that returns a manager and sends the request itself.

    Anthropic's ``messages.stream`` builds its request without going through
    ``create`` and makes it when the ``with`` block is entered. The manager's
    pending request is swapped for one through pyTracer's op path, which records
    the events, or serves them at replay. A manager of another shape is left as it
    is, so its call runs live and the run shows it.
    """

    def make(attr: str, original: Callable[..., Any]) -> Callable[..., Any]:
        def stream(self: Any, *args: Any, **kwargs: Any) -> Any:
            manager = original(self, *args, **kwargs)
            slot = _request_slot(manager)
            found = provider.request(attr, args, kwargs) if slot else None
            if slot is None or found is None:
                return manager
            model, messages = found
            pending = getattr(manager, slot)
            options = dict(
                kind=SpanKind.LLM,
                name=model_call_name(model),
                input=_key(provider, attr, args, kwargs, model, messages),
            )
            if is_async:
                # The async manager holds the request as a coroutine, already made.
                async def request_async() -> Any:
                    awaited = False

                    async def live() -> Any:
                        nonlocal awaited
                        awaited = True
                        return [event async for event in await pending]

                    try:
                        served = await acall_through(live, **options)  # type: ignore[arg-type]
                    finally:
                        if not awaited:
                            pending.close()  # served from the recording: never sent
                    return _serve(provider, served, model, True, True, kwargs)

                setattr(manager, slot, request_async())
            else:

                def request() -> Any:
                    served = call_through(lambda: list(pending()), **options)  # type: ignore[arg-type]
                    return _serve(provider, served, model, True, False, kwargs)

                setattr(manager, slot, request)
            return manager

        return stream

    return make


class ModelHooks:
    """The installed hooks; :meth:`uninstall` (or leaving the ``with``) removes them."""

    def __init__(self, providers: list[str]) -> None:
        self.providers = providers
        wrappers: dict[type, list[tuple[str, Callable[[str, Callable[..., Any]], Callable[..., Any]]]]] = {}
        for name in providers:
            for provider in PROVIDERS[name]:
                for target in provider.targets:
                    try:
                        cls = getattr(importlib.import_module(target.module), target.cls)
                    except (ImportError, AttributeError):
                        continue  # an SDK version without this client (e.g. no beta)
                    if target.hook == "stream_manager":
                        hook = _stream_manager_hook(provider, target.is_async)
                    else:
                        hook = _async_hook(provider) if target.is_async else _sync_hook(provider)
                    wrappers.setdefault(cls, []).extend(
                        (method, hook) for method in target.methods if hasattr(cls, method)
                    )
        self._seams = ClassSeams(wrappers)
        self._seams.install()

    def uninstall(self) -> None:
        self._seams.uninstall()

    def __enter__(self) -> ModelHooks:
        return self

    def __exit__(self, *exc: object) -> None:
        self.uninstall()


def instrument_model_clients(providers: list[str] | None = None) -> ModelHooks:
    """Hook the model clients that are installed (all of :data:`PROVIDERS` by default).

    A client library that is not installed is skipped, never imported.
    """
    chosen = list(PROVIDERS) if providers is None else providers
    unknown = sorted(set(chosen) - set(PROVIDERS))
    if unknown:
        raise ValueError(
            f"no model hook for {', '.join(unknown)}; there are hooks for {', '.join(PROVIDERS)}"
        )
    return ModelHooks([p for p in chosen if _installed(PROVIDERS[p][0].package)])


def _installed(package: str) -> bool:
    try:
        return importlib.util.find_spec(package) is not None
    except ModuleNotFoundError:  # a dotted name whose parent package is missing
        return False
