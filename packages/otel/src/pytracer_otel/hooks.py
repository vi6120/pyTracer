"""Replay a model call in any framework: a hook on the model clients themselves.

pyTracer's adapters replay a framework's model calls at the framework's own call
boundary. A framework with no adapter (Strands, Pydantic AI, Google ADK, a
hand-written loop) still calls a provider's client, so the hook sits there, on:

- OpenAI chat completions (``create``, ``stream=True`` or not);
- Anthropic messages (``create``, ``stream=True`` or not, beta included);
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

from .messages import model_call_input, model_call_name, normalize_messages, parse_json

REPLAY_ID = "pytracer-replay"


# --- streams served back to the framework -----------------------------------------


class ReplayedStream:
    """A recorded stream's chunks, used the way a client's ``Stream`` is."""

    def __init__(self, items: list[Any]) -> None:
        self._items = list(items)
        self._iterator: Iterator[Any] = iter(self._items)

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


def _anthropic_result(content: Any) -> Any:
    """A ``tool_result`` block's content: its text, parsed if it is JSON."""
    if isinstance(content, list):
        texts = [b.get("text", "") for b in content if isinstance(b, Mapping) and b.get("type") == "text"]
        if len(texts) == len(content):
            return parse_json("".join(texts))
        return content
    return parse_json(content)


def _anthropic_request(kwargs: Mapping[str, Any]) -> tuple[str | None, list[dict[str, Any]]]:
    messages: list[dict[str, Any]] = []
    system = key_data(kwargs.get("system"))
    if isinstance(system, str) and system:
        messages.append({"role": "system", "parts": [{"type": "text", "content": system}]})
    elif isinstance(system, list) and system:
        texts = [{"type": "text", "content": b.get("text", "")} for b in system if isinstance(b, Mapping)]
        messages.append({"role": "system", "parts": texts})
    for message in kwargs.get("messages") or []:
        message = key_data(message)
        content = message.get("content")
        parts: list[dict[str, Any]] = []
        for block in [content] if isinstance(content, str) else content or []:
            if isinstance(block, str):
                parts.append({"type": "text", "content": block})
            elif block.get("type") == "text":
                parts.append({"type": "text", "content": block.get("text", "")})
            elif block.get("type") == "tool_use":
                parts.append(
                    {
                        "type": "tool_call",
                        "id": block.get("id"),
                        "name": block.get("name"),
                        "arguments": block.get("input"),
                    }
                )
            elif block.get("type") == "tool_result":
                parts.append(
                    {
                        "type": "tool_call_response",
                        "id": block.get("tool_use_id"),
                        "response": _anthropic_result(block.get("content")),
                    }
                )
            else:
                parts.append(dict(block))
        messages.append({"role": str(message.get("role") or "user"), "parts": parts})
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


def _bedrock_result(content: Any) -> Any:
    """A ``toolResult``'s content: its JSON value, or its text parsed if it is JSON."""
    if (
        isinstance(content, list)
        and len(content) == 1
        and isinstance(content[0], Mapping)
        and "json" in content[0]
    ):
        return content[0]["json"]
    if isinstance(content, list) and all(isinstance(b, Mapping) and "text" in b for b in content):
        return parse_json("".join(str(b["text"]) for b in content))
    return content


def _bedrock_request(
    _attr: str, args: tuple[Any, ...], kwargs: Mapping[str, Any]
) -> tuple[str | None, list[dict[str, Any]]] | None:
    operation, params = _bedrock_call(args, kwargs)
    if operation not in _BEDROCK_OPERATIONS:
        return None  # any other AWS call goes through untouched
    messages: list[dict[str, Any]] = []
    system = [{"type": "text", "content": b["text"]} for b in params.get("system") or [] if "text" in b]
    if system:
        messages.append({"role": "system", "parts": system})
    for message in params.get("messages") or []:
        parts: list[dict[str, Any]] = []
        for block in message.get("content") or []:
            if "text" in block:
                parts.append({"type": "text", "content": block["text"]})
            elif "toolUse" in block:
                use = block["toolUse"]
                parts.append(
                    {
                        "type": "tool_call",
                        "id": use.get("toolUseId"),
                        "name": use.get("name"),
                        "arguments": use.get("input"),
                    }
                )
            elif "toolResult" in block:
                result = block["toolResult"]
                parts.append(
                    {
                        "type": "tool_call_response",
                        "id": result.get("toolUseId"),
                        "response": _bedrock_result(result.get("content")),
                    }
                )
            else:
                parts.append({"type": next(iter(block), "unknown"), **block})
        messages.append({"role": str(message.get("role") or "user"), "parts": parts})
    model = params.get("modelId")
    return (str(model) if model else None), messages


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


def _gemini_part(part: Any) -> dict[str, Any]:
    if isinstance(part, str):
        return {"type": "text", "content": part}
    if not isinstance(part, Mapping):
        return {"type": "text", "content": str(part)}
    if part.get("text") is not None:
        return {"type": "text", "content": part["text"]}
    call = part.get("function_call") or part.get("functionCall")
    if call:
        return {
            "type": "tool_call",
            "id": call.get("id"),
            "name": call.get("name"),
            "arguments": call.get("args"),
        }
    response = part.get("function_response") or part.get("functionResponse")
    if response:
        return {"type": "tool_call_response", "id": response.get("id"), "response": response.get("response")}
    return {"type": next(iter(part), "unknown"), **part}


def _gemini_content(content: Any) -> dict[str, Any]:
    if isinstance(content, Mapping) and "parts" in content:
        role = str(content.get("role") or "user")
        return {
            "role": "assistant" if role == "model" else role,
            "parts": [_gemini_part(p) for p in content.get("parts") or []],
        }
    return {"role": "user", "parts": [_gemini_part(content)]}


def _gemini_request(
    _attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]
) -> tuple[str | None, list[dict[str, Any]]]:
    contents = key_data(kwargs.get("contents"))
    config = key_data(kwargs.get("config")) or {}
    messages: list[dict[str, Any]] = []
    system = (
        (config.get("system_instruction") or config.get("systemInstruction"))
        if isinstance(config, Mapping)
        else None
    )
    if system:
        parts = (
            [_gemini_part(p) for p in system]
            if isinstance(system, list)
            else _gemini_content(system)["parts"]
        )
        messages.append({"role": "system", "parts": parts})
    if isinstance(contents, list) and not any(isinstance(c, Mapping) and "parts" in c for c in contents):
        # A list of parts (or strings) is one user turn.
        messages.append({"role": "user", "parts": [_gemini_part(p) for p in contents]})
    else:
        messages.extend(_gemini_content(c) for c in (contents if isinstance(contents, list) else [contents]))
    model = kwargs.get("model")
    return (str(model) if model else None), messages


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


# --- the providers and the hook itself ---------------------------------------------

Request = Callable[
    [str, tuple[Any, ...], Mapping[str, Any]], "tuple[str | None, list[dict[str, Any]]] | None"
]


def _kwargs_request(
    read: Callable[[Mapping[str, Any]], tuple[str | None, list[dict[str, Any]]]],
) -> Request:
    return lambda _attr, _args, kwargs: read(kwargs)


def _stream_flag(_attr: str, _args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> bool:
    return bool(kwargs.get("stream"))


@dataclass(frozen=True)
class _Target:
    module: str
    cls: str
    methods: tuple[str, ...]
    is_async: bool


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


PROVIDERS: dict[str, _Provider] = {
    "openai": _Provider(
        "openai",
        (
            _Target("openai.resources.chat.completions", "Completions", ("create",), False),
            _Target("openai.resources.chat.completions", "AsyncCompletions", ("create",), True),
        ),
        _kwargs_request(_openai_request),
        _stream_flag,
        _openai_response,
        _openai_chunks,
        _openai_tokens,
    ),
    "anthropic": _Provider(
        "anthropic",
        (
            _Target("anthropic.resources.messages", "Messages", ("create",), False),
            _Target("anthropic.resources.messages", "AsyncMessages", ("create",), True),
            _Target("anthropic.resources.beta.messages", "Messages", ("create",), False),
            _Target("anthropic.resources.beta.messages", "AsyncMessages", ("create",), True),
        ),
        _kwargs_request(_anthropic_request),
        _stream_flag,
        _anthropic_response,
        _anthropic_events,
        _anthropic_tokens,
    ),
    "bedrock": _Provider(
        "botocore",
        (_Target("botocore.client", "BaseClient", ("_make_api_call",), False),),
        _bedrock_request,
        _bedrock_is_stream,
        _bedrock_response,
        _bedrock_events,
        _bedrock_tokens,
        stream_items=lambda result: result["stream"],
        stream_result=lambda stream: {"stream": stream},
    ),
    "gemini": _Provider(
        "google.genai",
        (
            _Target("google.genai.models", "Models", ("generate_content", "generate_content_stream"), False),
            _Target(
                "google.genai.models", "AsyncModels", ("generate_content", "generate_content_stream"), True
            ),
        ),
        _gemini_request,
        _gemini_is_stream,
        _gemini_response,
        _gemini_chunks,
        _gemini_tokens,
    ),
}


def _serve(provider: _Provider, served: Any, model: str | None, stream: bool, is_async: bool) -> Any:
    """What the client returns: the recorded response, or one built from GenAI output."""
    if _is_genai_output(served):
        served = provider.chunks(served, model) if stream else provider.response(served, model)
    if not stream:
        return served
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
                return list(provider.stream_items(result)) if stream else result

            served = call_through(
                live,
                kind=SpanKind.LLM,
                name=model_call_name(model),
                input=model_call_input(model, messages),
                tokens=None if stream else provider.tokens,
            )
            return _serve(provider, served, model, stream, is_async=False)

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
                return [item async for item in provider.stream_items(result)] if stream else result

            served = await acall_through(
                live,
                kind=SpanKind.LLM,
                name=model_call_name(model),
                input=model_call_input(model, messages),
                tokens=None if stream else provider.tokens,
            )
            return _serve(provider, served, model, stream, is_async=True)

        return call

    return make


class ModelHooks:
    """The installed hooks; :meth:`uninstall` (or leaving the ``with``) removes them."""

    def __init__(self, providers: list[str]) -> None:
        self.providers = providers
        wrappers: dict[type, list[tuple[str, Callable[[str, Callable[..., Any]], Callable[..., Any]]]]] = {}
        for name in providers:
            provider = PROVIDERS[name]
            for target in provider.targets:
                try:
                    cls = getattr(importlib.import_module(target.module), target.cls)
                except (ImportError, AttributeError):
                    continue  # an SDK version without this client (e.g. no beta)
                hook = _async_hook(provider) if target.is_async else _sync_hook(provider)
                wrappers[cls] = [(method, hook) for method in target.methods]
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
    return ModelHooks([p for p in chosen if _installed(PROVIDERS[p].package)])


def _installed(package: str) -> bool:
    try:
        return importlib.util.find_spec(package) is not None
    except ModuleNotFoundError:  # a dotted name whose parent package is missing
        return False
