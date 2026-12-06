"""Model messages in one neutral form, the GenAI semantic conventions' own.

A model call is recorded with its input and output as lists of messages in the
shape of ``gen_ai.input.messages`` (semantic-conventions-genai v0.1.0): each
message is ``{"role", "parts"}``, each part a dict with a ``type``. The importers
(OpenTelemetry GenAI, OpenInference, Langfuse) and the model-client hook all
convert to this form, so a call imported from a trace and the same call made at
replay produce the same match key.

Only what decides a model's answer goes into the key (:func:`model_call_input`):
the model, the roles, the text, the tool calls with their names and arguments,
and the tools offered to the model with the tool choice, as pyTracer's adapters
key them. Tool-call ids are left out, since the provider generates them fresh on
every run; they are kept in the output, which the agent reads back.

A trace may hold a provider's own content blocks rather than the conventions'
parts (Anthropic ``tool_use``, Bedrock ``toolUse``, Gemini ``function_call``);
:func:`native_part` reads every one of them, for the importers and the hooks alike.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

ROLES = frozenset({"system", "user", "assistant", "tool"})


def parse_json(value: Any) -> Any:
    """A JSON string's value, or ``value`` unchanged if it is not JSON text."""
    if isinstance(value, (str, bytes)):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _result_text(content: Any) -> Any:
    """A tool result's content: its JSON value, or its text (parsed if it is JSON)."""
    if isinstance(content, list):
        if len(content) == 1 and isinstance(content[0], Mapping) and "json" in content[0]:
            return content[0]["json"]  # Bedrock's {"json": ...}
        texts = [b for b in content if isinstance(b, Mapping) and ("text" in b or b.get("type") == "text")]
        if texts and len(texts) == len(content):
            return parse_json("".join(str(b.get("text", b.get("content", ""))) for b in texts))
        return content
    return parse_json(content)


def native_part(block: Any) -> dict[str, Any]:
    """One content part in the conventions' form, whatever shape it came in.

    Reads the conventions' own parts and the providers' blocks: OpenAI and
    Anthropic ``{"type": "text", "text"}``, Anthropic ``tool_use`` and
    ``tool_result``, Bedrock ``{"text"}``, ``toolUse`` and ``toolResult``, Gemini
    ``function_call`` and ``function_response`` (in either casing). Anything else
    is kept as it is, with a ``type`` so the key can always read one.
    """
    if isinstance(block, str):
        return {"type": "text", "content": block}
    if not isinstance(block, Mapping):
        return {"type": "text", "content": "" if block is None else str(block)}
    kind = block.get("type")
    if kind in ("text", "input_text", "output_text"):
        return {"type": "text", "content": block.get("content", block.get("text", ""))}
    if kind == "tool_call":
        return {**block, "arguments": parse_json(block.get("arguments"))}
    if kind == "tool_call_response":
        # The conventions name the value "response"; Pydantic AI writes "result".
        response = block["response"] if "response" in block else block.get("result")
        # A result given as content blocks (Strands: [{"text": ...}]) is read as its text.
        return {**{k: v for k, v in block.items() if k != "result"}, "response": _result_text(response)}
    if kind == "tool_use":
        return {
            "type": "tool_call",
            "id": block.get("id"),
            "name": block.get("name"),
            "arguments": block.get("input"),
        }
    if kind == "tool_result":
        return {
            "type": "tool_call_response",
            "id": block.get("tool_use_id"),
            "response": _result_text(block.get("content")),
        }
    if kind is None:
        if "text" in block:
            return {"type": "text", "content": block["text"]}
        use = block.get("toolUse")
        if isinstance(use, Mapping):
            return {
                "type": "tool_call",
                "id": use.get("toolUseId"),
                "name": use.get("name"),
                "arguments": use.get("input"),
            }
        result = block.get("toolResult")
        if isinstance(result, Mapping):
            return {
                "type": "tool_call_response",
                "id": result.get("toolUseId"),
                "response": _result_text(result.get("content")),
            }
        call = block.get("function_call") or block.get("functionCall")
        if isinstance(call, Mapping):
            return {
                "type": "tool_call",
                "id": call.get("id"),
                "name": call.get("name"),
                "arguments": call.get("args"),
            }
        response = block.get("function_response") or block.get("functionResponse")
        if isinstance(response, Mapping):
            return {
                "type": "tool_call_response",
                "id": response.get("id"),
                "response": response.get("response"),
            }
        return {"type": next(iter(block), "unknown"), **block}
    return dict(block)


def _content_parts(content: Any) -> list[dict[str, Any]]:
    """Parts for a message's ``content``: a string, or a list of blocks of any provider."""
    if content is None or content == "":
        return []
    if isinstance(content, list):
        return [native_part(block) for block in content]
    return [native_part(content)]


_ROLES = {"developer": "system", "model": "assistant", "function": "tool"}


def _is_result_block(block: Any) -> bool:
    return isinstance(block, Mapping) and (
        "toolResult" in block
        or block.get("type") == "tool_result"
        or "function_response" in block
        or "functionResponse" in block
    )


def from_openai_message(message: Mapping[str, Any]) -> dict[str, Any]:
    """One OpenAI chat message (``{"role", "content", "tool_calls"}``) as a GenAI message."""
    role = _ROLES.get(str(message.get("role") or "user"), str(message.get("role") or "user"))
    content = message.get("content")
    if role == "tool" and isinstance(content, list) and any(_is_result_block(b) for b in content):
        # A tool message holding a provider's result blocks (Bedrock toolResult,
        # Anthropic tool_result, Gemini function_response): one part per block.
        return {"role": "tool", "parts": [native_part(b) for b in content]}
    if role == "tool":
        return {
            "role": "tool",
            "parts": [
                {
                    "type": "tool_call_response",
                    "id": message.get("tool_call_id"),
                    "response": parse_json(message.get("content")),
                }
            ],
        }
    parts = _content_parts(message.get("content"))
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        parts.append(
            {
                "type": "tool_call",
                "id": call.get("id"),
                "name": function.get("name", call.get("name")),
                "arguments": parse_json(function.get("arguments", call.get("arguments"))),
            }
        )
    return {"role": role, "parts": parts}


def normalize_messages(messages: Any) -> list[dict[str, Any]] | None:
    """Messages in the neutral form, from GenAI messages or OpenAI chat messages.

    Accepts a JSON string, one message, or a list. A bare string is one user
    message. ``None`` (nothing captured) stays ``None``.
    """
    messages = parse_json(messages)
    if messages is None:
        return None
    if isinstance(messages, str):
        return [{"role": "user", "parts": [{"type": "text", "content": messages}]}]
    if isinstance(messages, Mapping):
        messages = [messages]
    if not isinstance(messages, list):
        return [{"role": "user", "parts": [{"type": "text", "content": str(messages)}]}]
    out: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, Mapping):
            out.append({"role": "user", "parts": [{"type": "text", "content": str(message)}]})
        elif "parts" in message:
            role = str(message.get("role") or "user")
            normalized: dict[str, Any] = {
                "role": _ROLES.get(role, role),
                "parts": [native_part(p) for p in message.get("parts") or []],
            }
            if message.get("finish_reason") is not None:
                normalized["finish_reason"] = message["finish_reason"]
            out.append(normalized)
        else:
            out.append(from_openai_message(message))
    return out


def system_messages(instructions: Any) -> list[dict[str, Any]]:
    """``gen_ai.system_instructions`` (a list of parts, or text) as system messages."""
    instructions = parse_json(instructions)
    if not instructions:
        return []
    if isinstance(instructions, str):
        return [{"role": "system", "parts": [{"type": "text", "content": instructions}]}]
    if isinstance(instructions, Mapping):
        instructions = [instructions]
    return [{"role": "system", "parts": [native_part(p) for p in instructions]}]


def _key_part(part: Mapping[str, Any]) -> dict[str, Any]:
    """A part with only what decides the answer: no call ids, which a fresh run
    regenerates, and no fields a provider adds alongside (cache hints, signatures)."""
    kind = part.get("type")
    if kind == "text":
        return {"type": "text", "content": part.get("content")}
    if kind == "tool_call":
        return {"type": "tool_call", "name": part.get("name"), "arguments": part.get("arguments")}
    if kind == "tool_call_response":
        return {"type": "tool_call_response", "response": part.get("response")}
    return {k: v for k, v in part.items() if k != "id"}


def _key_message(message: Mapping[str, Any]) -> dict[str, Any] | None:
    parts = [
        _key_part(p)
        for p in message.get("parts") or []
        if not (p.get("type") == "text" and not p.get("content"))
    ]
    if not parts:
        return None
    role = message.get("role")
    # Tool results travel as a "tool" message (OpenAI, the GenAI conventions) or
    # inside a "user" message (Anthropic): the same input to the model either way.
    if all(p.get("type") == "tool_call_response" for p in parts):
        role = "tool"
    return {"role": role, "parts": parts}


def model_call_name(model: str | None) -> str:
    """The name a model call is recorded and looked up under: ``chat <model>``,
    after the GenAI conventions' span names, whatever the trace called the span."""
    return f"chat {model}" if model else "chat"


def tool_names(tools: Any) -> list[str] | None:
    """The sorted names of the tools offered to a model, in any provider's shape.

    OpenAI chat ``{"function": {"name"}}``, the Responses API, Anthropic and the
    conventions' definitions ``{"name"}``, Bedrock ``{"toolSpec": {"name"}}``,
    Gemini ``{"function_declarations": [...]}`` (or Python functions), and built-in
    tools by their type (``web_search``). ``None`` when no tools are offered.
    """
    tools = parse_json(tools)
    if not tools:
        return None
    names: list[str] = []
    for tool in tools if isinstance(tools, (list, tuple)) else [tools]:
        if callable(tool) and not isinstance(tool, Mapping):
            names.append(str(getattr(tool, "__name__", tool)))
            continue
        if not isinstance(tool, Mapping):
            names.append(str(getattr(tool, "name", tool)))
            continue
        declarations = tool.get("function_declarations") or tool.get("functionDeclarations")
        if isinstance(declarations, list):
            names.extend(str(d.get("name")) for d in declarations if isinstance(d, Mapping))
            continue
        function, spec = tool.get("function"), tool.get("toolSpec")
        if isinstance(function, Mapping) and function.get("name"):
            names.append(str(function["name"]))
        elif isinstance(spec, Mapping) and spec.get("name"):
            names.append(str(spec["name"]))
        elif tool.get("name"):
            names.append(str(tool["name"]))
        else:
            names.append(str(tool.get("type") or next(iter(tool), "tool")))
    return sorted(names) or None


def tool_choice(choice: Any) -> str | None:
    """A tool choice in one vocabulary: ``"none"``, ``"required"``, or the name of
    the tool the model must call. ``None`` for the default (the model decides),
    which every provider also means when the choice is left out."""
    choice = parse_json(choice)
    if choice is None:
        return None
    if isinstance(choice, str):
        lowered = choice.lower()
        if lowered == "auto":
            return None
        return "required" if lowered in ("required", "any") else lowered
    if not isinstance(choice, Mapping):
        return None
    config = choice.get("function_calling_config") or choice.get("functionCallingConfig")
    if isinstance(config, Mapping):  # Gemini
        mode = str(config.get("mode") or "AUTO").lower()
        allowed = config.get("allowed_function_names") or config.get("allowedFunctionNames") or []
        if mode == "any":
            return str(allowed[0]) if len(allowed) == 1 else "required"
        return None if mode in ("auto", "mode_unspecified", "validated") else mode
    for key in ("auto", "any", "tool"):  # Bedrock
        if key in choice and choice.get("type") is None:
            value = choice[key]
            if key == "tool" and isinstance(value, Mapping):
                return str(value.get("name"))
            return None if key == "auto" else "required"
    kind = str(choice.get("type") or "")
    function = choice.get("function")
    if isinstance(function, Mapping) and function.get("name"):  # OpenAI chat
        return str(function["name"])
    if kind in ("function", "tool") and choice.get("name"):  # Responses, Anthropic
        return str(choice["name"])
    if kind == "auto":
        return None
    return "required" if kind in ("any", "required") else (kind or None)


def stop_sequences(stop: Any) -> list[str] | None:
    """Stop sequences as a sorted list (order does not change where a model stops);
    ``None`` when there are none."""
    stop = parse_json(stop)
    if not stop:
        return None
    return sorted(str(s) for s in (stop if isinstance(stop, (list, tuple)) else [stop]))


def output_format(fmt: Any) -> Any:
    """The structured output a call asks for, as data: a pydantic model class as its
    JSON schema, a provider's format dict as it is. ``None`` for plain text or none."""
    if not fmt:  # also the SDKs' "not given" markers, which are falsy
        return None
    schema = getattr(fmt, "model_json_schema", None)
    if isinstance(fmt, type) and callable(schema):
        return schema()
    from pytracer_sdk.seam import key_data

    data = key_data(parse_json(fmt))
    if data in ("text", {"type": "text"}) or not isinstance(data, (Mapping, list)):
        return None
    return data


# The settings beside the messages that a model call's key holds, which a trace may
# leave out (see pytracer_otel.importer: an imported call is matched without them).
SETTINGS = ("tools", "tool_choice", "stop", "output_format")


def model_call_input(
    model: str | None,
    messages: Iterable[Mapping[str, Any]],
    *,
    tools: list[str] | None = None,
    choice: str | None = None,
    stop: list[str] | None = None,
    output: Any = None,
) -> dict[str, Any]:
    """The match key of a model call: the model, each message's role and the parts
    that decide the answer (text, tool calls by name and arguments, tool results,
    without call ids or empty text), and the settings that change the answer for the
    same messages: the tools offered and the tool choice (:func:`tool_names`,
    :func:`tool_choice`), the stop sequences and the output format
    (:func:`stop_sequences`, :func:`output_format`). A setting left at its default
    is left out, so a call without any keys only on its messages."""
    keyed = [_key_message(m) for m in messages]
    key: dict[str, Any] = {"model": model, "messages": [m for m in keyed if m is not None]}
    for name, value in (
        ("tools", sorted(tools) if tools else None),
        ("tool_choice", choice),
        ("stop", stop),
        ("output_format", output),
    ):
        if value is not None:
            key[name] = value
    return key
