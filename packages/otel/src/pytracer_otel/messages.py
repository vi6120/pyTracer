"""Model messages in one neutral form, the GenAI semantic conventions' own.

A model call is recorded with its input and output as lists of messages in the
shape of ``gen_ai.input.messages`` (semantic-conventions-genai v0.1.0): each
message is ``{"role", "parts"}``, each part a dict with a ``type``. The importers
(OpenTelemetry GenAI, OpenInference, Langfuse) and the model-client hook all
convert to this form, so a call imported from a trace and the same call made at
replay produce the same match key.

Only what decides a model's answer goes into the key (:func:`model_call_input`):
the model, the roles, the text, and the tool calls with their names and
arguments. Tool-call ids are left out, since the provider generates them fresh on
every run; they are kept in the output, which the agent reads back.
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


def _text_parts(content: Any) -> list[dict[str, Any]]:
    """Parts for OpenAI-style ``content``: a string, or a list of content blocks."""
    if content is None or content == "":
        return []
    if isinstance(content, str):
        return [{"type": "text", "content": content}]
    if isinstance(content, list):
        parts: list[dict[str, Any]] = []
        for block in content:
            if isinstance(block, str):
                parts.append({"type": "text", "content": block})
            elif isinstance(block, Mapping):
                kind = block.get("type")
                if kind in ("text", "input_text", "output_text"):
                    parts.append({"type": "text", "content": block.get("text", block.get("content", ""))})
                else:
                    parts.append(dict(block))
        return parts
    return [{"type": "text", "content": str(content)}]


def _normalize_part(part: Any) -> dict[str, Any]:
    if not isinstance(part, Mapping):
        return {"type": "text", "content": "" if part is None else str(part)}
    out = dict(part)
    if out.get("type") == "tool_call":
        out["arguments"] = parse_json(out.get("arguments"))
    elif out.get("type") == "tool_call_response":
        out["response"] = parse_json(out.get("response"))
    return out


def from_openai_message(message: Mapping[str, Any]) -> dict[str, Any]:
    """One OpenAI chat message (``{"role", "content", "tool_calls"}``) as a GenAI message."""
    role = str(message.get("role") or "user")
    if role == "developer":
        role = "system"
    if role in ("tool", "function"):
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
    parts = _text_parts(message.get("content"))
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
            normalized: dict[str, Any] = {
                "role": str(message.get("role") or "user"),
                "parts": [_normalize_part(p) for p in message.get("parts") or []],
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
    return [{"role": "system", "parts": [_normalize_part(p) for p in instructions]}]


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
    if all(p["type"] == "tool_call_response" for p in parts):
        role = "tool"
    return {"role": role, "parts": parts}


def model_call_name(model: str | None) -> str:
    """The name a model call is recorded and looked up under: ``chat <model>``,
    after the GenAI conventions' span names, whatever the trace called the span."""
    return f"chat {model}" if model else "chat"


def model_call_input(model: str | None, messages: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The match key of a model call: the model, and each message's role and the
    parts that decide the answer (text, tool calls by name and arguments, tool
    results), without call ids or empty text."""
    keyed = [_key_message(m) for m in messages]
    return {"model": model, "messages": [m for m in keyed if m is not None]}
