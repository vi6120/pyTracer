"""What a span means: the GenAI semantic conventions and OpenInference.

Pinned to **semantic-conventions-genai v0.1.0** (21 November 2026). The
conventions are still in Development status and v0.1.0 broke several names, so
this module is the only place that knows them, and older spellings that are still
common in the wild are read too:

- content as span events (``gen_ai.user.message``, ``gen_ai.choice``) and as
  JSON strings, from instrumentations written before v0.1.0;
- OpenLLMetry's indexed ``gen_ai.prompt.{i}.role`` / ``gen_ai.completion.{i}.content``;
- OpenInference (Arize Phoenix, and Langfuse's OpenInference ingestion):
  ``openinference.span.kind``, ``llm.input_messages.{i}.message.*``, ``input.value``.

:func:`interpret` turns a span into an :class:`Interpretation`: its kind, names,
replayable input and output, and the list of what replay needs but the span does
not carry (``missing``). Spans that are neither an agent, a model call nor a tool
call are not interpreted (``None``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from pytracer_sdk import SpanKind

from .messages import (
    model_call_input,
    model_call_name,
    normalize_messages,
    parse_json,
    output_format,
    stop_sequences,
    system_messages,
    tool_choice,
    tool_names,
)
from .otlp import RawSpan

SEMCONV_VERSION = "0.1.0"

CONTENT_HINT = "set OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY where the trace is captured"

_AGENT_OPS = frozenset({"invoke_agent", "create_agent", "invoke_workflow", "invoke_runner"})
_MODEL_OPS = frozenset(
    {"chat", "text_completion", "generate_content", "realtime_inference", "fetch_response"}
)
_OI_KINDS = {"LLM": SpanKind.LLM, "TOOL": SpanKind.TOOL, "AGENT": SpanKind.AGENT}


@dataclass
class Interpretation:
    kind: SpanKind
    name: str
    agent_name: str | None = None
    tool_name: str | None = None
    input: Any = None
    output: Any = None
    token_count: int | None = None
    error_type: str | None = None
    error_module: str | None = None
    error_message: str | None = None
    missing: list[str] = field(default_factory=list)
    # The settings of a model call (messages.SETTINGS) its trace does not record.
    unrecorded: list[str] = field(default_factory=list)
    # An agent span's tools (gen_ai.agent.tools), which its model calls were offered
    # when their own spans do not list them.
    agent_tools: list[str] | None = None


def unflatten(attrs: Mapping[str, Any], prefix: str) -> Any:
    """Rebuild a nested value from flattened keys: ``prefix.0.role`` -> ``[{"role": ...}]``."""
    root: dict[str, Any] = {}
    dotted = prefix + "."
    for key, value in attrs.items():
        if not key.startswith(dotted):
            continue
        node = root
        parts = key[len(dotted) :].split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                break
        else:
            node[parts[-1]] = value
    return _lists(root) if root else None


def _lists(node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    converted = {k: _lists(v) for k, v in node.items()}
    if converted and all(k.isdigit() for k in converted):
        return [converted[k] for k in sorted(converted, key=int)]
    return converted


def _errors(raw: RawSpan, out: Interpretation) -> None:
    if raw.status != "error":
        return
    error_type = raw.attributes.get("error.type")
    message = raw.status_message
    for name, attrs in raw.events:
        if name == "exception" or name.endswith(".exception"):
            error_type = attrs.get("exception.type") or error_type
            message = attrs.get("exception.message") or message
    error_type = str(error_type or "Exception")
    module, dot, short = error_type.rpartition(".")
    out.error_type = short if dot else error_type
    out.error_module = module or None
    out.error_message = message


def _tokens(attrs: Mapping[str, Any], *pairs: tuple[str, str]) -> int | None:
    for first, second in pairs:
        if attrs.get(first) is not None or attrs.get(second) is not None:
            return int(attrs.get(first) or 0) + int(attrs.get(second) or 0)
    return None


def _event_messages(raw: RawSpan, suffixes: tuple[str, ...]) -> list[dict[str, Any]] | None:
    """Messages carried as span events by instrumentations before v0.1.0."""
    found: list[dict[str, Any]] = []
    for name, attrs in raw.events:
        if not name.endswith(suffixes):
            continue
        role = name.rsplit(".", 2)[-2] if name.endswith(".message") else "assistant"
        body = parse_json(attrs.get("message") or attrs.get("content") or attrs.get("gen_ai.event.content"))
        if isinstance(body, Mapping) and "role" not in body and "parts" not in body:
            body = {"role": role, **body}
        elif not isinstance(body, Mapping):
            body = {"role": role, "content": body}
        found.extend(normalize_messages(body) or [])
    return found or None


def _model_call(raw: RawSpan, out: Interpretation) -> None:
    attrs = raw.attributes
    model = attrs.get("gen_ai.request.model") or attrs.get("gen_ai.response.model")
    out.name = model_call_name(str(model) if model else None)
    messages = normalize_messages(attrs.get("gen_ai.input.messages"))
    if messages is None:
        messages = normalize_messages(attrs.get("gen_ai.prompt")) or normalize_messages(
            unflatten(attrs, "gen_ai.prompt")
        )
    if messages is None:
        messages = _event_messages(
            raw, (".system.message", ".user.message", ".assistant.message", ".tool.message")
        )
    system = system_messages(attrs.get("gen_ai.system_instructions"))
    if messages is not None or system:
        # The conventions record the offered tools and the stop sequences when the
        # instrumentation captures them; never the tool choice or output format.
        definitions = attrs.get("gen_ai.tool.definitions")
        stop = attrs.get("gen_ai.request.stop_sequences")
        out.unrecorded = [
            *(["tools"] if definitions is None else []),
            "tool_choice",
            *(["stop"] if stop is None else []),
            "output_format",
        ]
        out.input = model_call_input(
            str(model) if model else None,
            [*system, *(messages or [])],
            tools=tool_names(definitions),
            stop=stop_sequences(stop),
        )
    elif attrs.get("gen_ai.input.messages_ref"):
        out.missing.append(
            f"model input is stored outside the trace ({attrs['gen_ai.input.messages_ref']}) and was not fetched"
        )
    else:
        out.missing.append(f"model input not captured ({CONTENT_HINT})")

    output = normalize_messages(attrs.get("gen_ai.output.messages"))
    if output is None:
        output = normalize_messages(attrs.get("gen_ai.completion")) or normalize_messages(
            unflatten(attrs, "gen_ai.completion")
        )
    if output is None:
        output = _event_messages(raw, (".choice",))
    if output is not None:
        out.output = {
            "messages": output,
            "finish_reasons": list(attrs.get("gen_ai.response.finish_reasons") or []),
            "model": attrs.get("gen_ai.response.model") or model,
        }
    elif raw.status != "error":
        if attrs.get("gen_ai.output.messages_ref"):
            out.missing.append(
                f"model output is stored outside the trace ({attrs['gen_ai.output.messages_ref']}) and was not fetched"
            )
        else:
            out.missing.append(f"model output not captured ({CONTENT_HINT})")
    out.token_count = _tokens(
        attrs,
        ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens"),
        ("gen_ai.usage.prompt_tokens", "gen_ai.usage.completion_tokens"),
    )


def _tool_call(raw: RawSpan, out: Interpretation, name: Any, arguments: Any, result: Any) -> None:
    out.tool_name = str(name) if name else raw.name.removeprefix("execute_tool ").strip() or raw.name
    out.name = out.tool_name
    if arguments is None:
        out.missing.append(f"arguments of tool {out.tool_name!r} not captured")
    else:
        out.input = parse_json(arguments)
    if result is not None:
        out.output = parse_json(result)
    elif raw.status != "error":
        out.missing.append(f"result of tool {out.tool_name!r} not captured")


def _genai(raw: RawSpan) -> Interpretation | None:
    attrs = raw.attributes
    if not any(k.startswith("gen_ai.") for k in attrs):
        return None
    operation = attrs.get("gen_ai.operation.name")
    if operation == "execute_tool" or (operation is None and attrs.get("gen_ai.tool.name")):
        out = Interpretation(SpanKind.TOOL, raw.name)
        arguments = attrs.get("gen_ai.tool.call.arguments")
        result = attrs.get("gen_ai.tool.call.result")
        # Before the v0.1.0 attributes, instrumentations (Strands without the opt-in)
        # put them on events: the arguments on gen_ai.tool.message, the result on
        # gen_ai.choice.
        for name, event in raw.events:
            if arguments is None and name.endswith(".tool.message"):
                arguments = event.get("content")
            elif result is None and name.endswith(".choice"):
                result = event.get("message", event.get("content"))
        _tool_call(raw, out, attrs.get("gen_ai.tool.name"), arguments, result)
        return out
    if operation in _AGENT_OPS:
        agent = attrs.get("gen_ai.agent.name")
        return Interpretation(
            SpanKind.AGENT,
            raw.name,
            agent_name=str(agent) if agent else None,
            agent_tools=tool_names(attrs.get("gen_ai.agent.tools")),
        )
    if operation in _MODEL_OPS or (
        operation is None and (attrs.get("gen_ai.request.model") or attrs.get("gen_ai.response.model"))
    ):
        out = Interpretation(SpanKind.LLM, raw.name)
        _model_call(raw, out)
        return out
    return None


def _oi_messages(attrs: Mapping[str, Any], prefix: str) -> list[dict[str, Any]] | None:
    rows = unflatten(attrs, prefix)
    if not isinstance(rows, list):
        return None
    messages: list[dict[str, Any]] = []
    for row in rows:
        message = (row or {}).get("message") or {}
        calls = message.get("tool_calls")
        messages.append(
            {
                "role": message.get("role"),
                "content": message.get("content"),
                "tool_call_id": message.get("tool_call_id"),
                "tool_calls": [
                    {
                        "id": (c.get("tool_call") or {}).get("id"),
                        "function": (c.get("tool_call") or {}).get("function") or {},
                    }
                    for c in (calls if isinstance(calls, list) else [])
                ],
            }
        )
    return normalize_messages(messages)


def _openinference(raw: RawSpan) -> Interpretation | None:
    attrs = raw.attributes
    kind = _OI_KINDS.get(str(attrs.get("openinference.span.kind") or "").upper())
    if kind is None:
        return None
    out = Interpretation(kind, raw.name)
    if kind is SpanKind.AGENT:
        out.agent_name = raw.name
    elif kind is SpanKind.TOOL:
        _tool_call(raw, out, attrs.get("tool.name"), attrs.get("input.value"), attrs.get("output.value"))
    else:
        model = attrs.get("llm.model_name")
        out.name = model_call_name(str(model) if model else None)
        messages = _oi_messages(attrs, "llm.input_messages")
        if messages is None:
            value = parse_json(attrs.get("input.value"))
            messages = normalize_messages(value.get("messages") if isinstance(value, Mapping) else value)
        if messages is not None:
            schemas = unflatten(attrs, "llm.tools")
            offered = [parse_json((s or {}).get("tool", {}).get("json_schema")) for s in schemas or []]
            # OpenInference records the request's parameters whole, so a setting
            # missing from them was not set; without them, none is known.
            params = parse_json(attrs.get("llm.invocation_parameters"))
            known = isinstance(params, Mapping)
            params = params if isinstance(params, Mapping) else {}
            out.unrecorded = [
                *(["tools"] if schemas is None and "tools" not in params else []),
                *([] if known else ["tool_choice", "stop", "output_format"]),
            ]
            out.input = model_call_input(
                str(model) if model else None,
                messages,
                tools=tool_names(offered) or tool_names(params.get("tools")),
                choice=tool_choice(params.get("tool_choice")),
                stop=stop_sequences(params.get("stop")),
                output=output_format(params.get("response_format")),
            )
        else:
            out.missing.append(
                "model input not captured (OpenInference hides inputs when OPENINFERENCE_HIDE_INPUTS is set)"
            )
        output = _oi_messages(attrs, "llm.output_messages")
        if output is None and attrs.get("output.value") is not None:
            output = normalize_messages({"role": "assistant", "content": attrs.get("output.value")})
        if output is not None:
            out.output = {"messages": output, "finish_reasons": [], "model": model}
        elif raw.status != "error":
            out.missing.append(
                "model output not captured (OpenInference hides outputs when OPENINFERENCE_HIDE_OUTPUTS is set)"
            )
        out.token_count = _tokens(attrs, ("llm.token_count.prompt", "llm.token_count.completion"))
    return out


# Content the v0.1.0 conventions also allow on a span's events (Strands puts it on
# gen_ai.client.inference.operation.details events rather than the span).
_EVENT_CONTENT = (
    "gen_ai.input.messages",
    "gen_ai.output.messages",
    "gen_ai.system_instructions",
    "gen_ai.tool.definitions",
)


def _with_event_content(raw: RawSpan) -> RawSpan:
    """The span with any content its events carry lifted onto it, where it has none."""
    lifted = {
        key: value
        for _name, attrs in raw.events
        for key, value in attrs.items()
        if key in _EVENT_CONTENT and key not in raw.attributes
    }
    return replace(raw, attributes={**lifted, **raw.attributes}) if lifted else raw


def interpret(raw: RawSpan) -> tuple[Interpretation, str] | None:
    """The span's meaning and the convention it was read with, or ``None``."""
    raw = _with_event_content(raw)
    for convention, reader in ((f"otel-genai/{SEMCONV_VERSION}", _genai), ("openinference", _openinference)):
        found = reader(raw)
        if found is not None:
            _errors(raw, found)
            return found, convention
    return None
