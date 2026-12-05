"""Read traces exported from Langfuse.

Langfuse's public API returns a trace with its observations
(``GET /api/public/traces/{id}``: ``{"id", "observations": [...]}``), or pages of
observations (``GET /api/public/observations``: ``{"data": [...]}``). Either, or a
bare list of observations, is accepted. An observation's ``type`` says what it is:
``GENERATION`` is a model call, ``TOOL`` a tool call, ``AGENT`` an agent; the rest
(``SPAN``, ``CHAIN``, ``EVENT``, ...) only give the run its structure.

A trace sent to Langfuse over OpenTelemetry can also be exported as OTLP and read
with the OpenTelemetry importer; this reader is for the Langfuse API's own form.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from datetime import datetime, timezone
from typing import Any

from pytracer_sdk import SpanKind

from .conventions import Interpretation
from .messages import model_call_input, model_call_name, normalize_messages, parse_json, tool_names
from .otlp import RawSpan, hex_id

_KINDS = {"GENERATION": SpanKind.LLM, "TOOL": SpanKind.TOOL, "AGENT": SpanKind.AGENT}
_HINT = "Langfuse stores no content when the SDK's masking drops it"


def _observations(data: Any) -> Iterator[tuple[Mapping[str, Any], Any]]:
    """(observation, its trace id) for every observation in ``data``."""
    if isinstance(data, list):
        for item in data:
            yield from _observations(item)
    elif isinstance(data, Mapping):
        if isinstance(data.get("observations"), list):
            for obs in data["observations"]:
                if isinstance(obs, Mapping):
                    yield obs, obs.get("traceId") or data.get("id")
        elif isinstance(data.get("data"), list):
            yield from _observations(data["data"])
        elif "type" in data and "startTime" in data:
            yield data, data.get("traceId")


def is_langfuse(data: Any) -> bool:
    return next(_observations(data), None) is not None


def _nanos(value: Any) -> int | None:
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp()) * 1_000_000_000 + moment.microsecond * 1_000


def _usage(obs: Mapping[str, Any]) -> int | None:
    usage = obs.get("usageDetails") or obs.get("usage") or {}
    if not isinstance(usage, Mapping):
        return None
    if usage.get("total") is not None:
        return int(usage["total"])
    first, second = usage.get("input"), usage.get("output")
    return None if first is None and second is None else int(first or 0) + int(second or 0)


def _interpret(obs: Mapping[str, Any], kind: SpanKind, name: str) -> Interpretation:
    out = Interpretation(kind, name)
    if kind is SpanKind.AGENT:
        out.agent_name = name
    elif kind is SpanKind.TOOL:
        out.tool_name = name
        if obs.get("input") is None:
            out.missing.append(f"arguments of tool {name!r} not captured ({_HINT})")
        else:
            out.input = parse_json(obs["input"])
        if obs.get("output") is not None:
            out.output = parse_json(obs["output"])
        elif obs.get("level") != "ERROR":
            out.missing.append(f"result of tool {name!r} not captured ({_HINT})")
    else:
        model = obs.get("model")
        out.name = model_call_name(str(model) if model else None)
        raw_input = parse_json(obs.get("input"))
        offered = None
        out.unrecorded = ["tools", "tool_choice", "stop", "output_format"]
        if isinstance(raw_input, Mapping) and "messages" in raw_input:
            # Langfuse's OpenAI integration logs the request's tools beside its messages.
            if "tools" in raw_input:
                out.unrecorded.remove("tools")
            offered = tool_names(raw_input.get("tools"))
            raw_input = raw_input["messages"]
        messages = normalize_messages(raw_input)
        if messages is None:
            out.missing.append(f"model input not captured ({_HINT})")
        else:
            out.input = model_call_input(str(model) if model else None, messages, tools=offered)
        raw_output = parse_json(obs.get("output"))
        if isinstance(raw_output, Mapping) and isinstance(raw_output.get("choices"), list):
            raw_output = [c.get("message") for c in raw_output["choices"] if isinstance(c, Mapping)]
        elif isinstance(raw_output, str):
            raw_output = {"role": "assistant", "content": raw_output}
        output = normalize_messages(raw_output)
        if output is not None:
            out.output = {"messages": output, "finish_reasons": [], "model": model}
        elif obs.get("level") != "ERROR":
            out.missing.append(f"model output not captured ({_HINT})")
        out.token_count = _usage(obs)
    if obs.get("level") == "ERROR":
        out.error_type = "Exception"
        out.error_message = obs.get("statusMessage")
    return out


def read_observations(data: Any) -> list[tuple[RawSpan, Interpretation | None]]:
    """Every observation as a span skeleton, with its meaning when it has one."""
    found: list[tuple[RawSpan, Interpretation | None]] = []
    for obs, trace in _observations(data):
        trace_id = hex_id(trace, 32)
        span_id = hex_id(obs.get("id"), 16)
        start = _nanos(obs.get("startTime"))
        if trace_id is None or span_id is None or start is None:
            continue
        end = _nanos(obs.get("endTime"))
        name = str(obs.get("name") or obs.get("type") or "")
        error = obs.get("level") == "ERROR"
        raw = RawSpan(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=hex_id(obs.get("parentObservationId"), 16),
            name=name,
            start_time_ns=start,
            end_time_ns=end if end is None or end >= start else start,
            status="error" if error else "ok",
            status_message=obs.get("statusMessage") if error else None,
        )
        kind = _KINDS.get(str(obs.get("type") or "").upper())
        found.append((raw, _interpret(obs, kind, name) if kind else None))
    found.sort(key=lambda pair: pair[0].start_time_ns)
    return found
