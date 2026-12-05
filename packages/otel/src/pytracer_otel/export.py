"""Export ``pytracer reproduce`` verdicts as OpenTelemetry spans.

Each scenario's verdict becomes a span, so it shows in whatever already holds the
team's traces (Langfuse, LangSmith, Braintrust, or any OpenTelemetry backend):

- a scenario replayed from an imported trace (``pytracer import``) gets its
  verdict span **in that trace**, under its root span, beside the run it judges;
- any other scenario's verdict goes under one span for the reproduce run, in a
  trace of its own.

A verdict span carries ``pytracer.verdict`` and ``pytracer.reason`` and the GenAI
conventions' evaluation attributes (``gen_ai.evaluation.name``,
``gen_ai.evaluation.score.label``, ``gen_ai.evaluation.score.value`` for a
decisive verdict, ``gen_ai.evaluation.explanation``), with a
``gen_ai.evaluation.result`` event, so a backend that reads evaluations picks it
up. Its status is OK for fixed, ERROR for still failing or diverged, and unset
when pyTracer abstained.

:func:`otlp_json` writes the spans as OTLP/JSON with no dependency.
:func:`send` sends them with OpenTelemetry's OTLP/HTTP exporter
(``pip install "pytracer-otel[export]"``), configured the standard way, by
``OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`` or ``OTEL_EXPORTER_OTLP_ENDPOINT`` and
``OTEL_EXPORTER_OTLP_HEADERS``, so pyTracer never handles a backend's key.
"""

from __future__ import annotations

import os
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _version
from typing import Any

from pytracer_sdk.ids import new_span_id, new_trace_id

EVALUATION = "pytracer.verdict"
_SCORES = {"fixed": 1.0, "still_failing": 0.0, "diverged": 0.0}
_STATUS = {"fixed": "ok", "still_failing": "error", "diverged": "error"}

try:
    _PYTRACER_VERSION = _version("pytracer-otel")
except PackageNotFoundError:  # a source tree without an installed dist
    _PYTRACER_VERSION = "0.0.0+unknown"


@dataclass
class VerdictSpan:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    start_time_ns: int
    end_time_ns: int
    attributes: dict[str, Any]
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    status: str = "unset"  # "unset", "ok" or "error"


def _value(verdict: Any) -> str:
    return str(getattr(verdict, "value", verdict))


def _scenarios(results: Mapping[str, Any] | None) -> dict[str, Mapping[str, Any]]:
    return {s["name"]: s for s in (results or {}).get("scenarios", []) if "name" in s}


def verdict_spans(
    *,
    collection: str,
    baseline_ref: str,
    candidate_ref: str,
    verdicts: Mapping[str, Any],
    reasons: Mapping[str, str] | None = None,
    baseline: Mapping[str, Any] | None = None,
    candidate: Mapping[str, Any] | None = None,
    now_ns: int | None = None,
) -> list[VerdictSpan]:
    """The spans for one reproduce run: the run's own span, then one per verdict.

    ``baseline`` and ``candidate`` are the two refs' ``pytracer run --json``
    results; a scenario's ``source_trace`` there places its verdict in the
    imported trace it was replayed from.
    """
    reasons = reasons or {}
    base, cand = _scenarios(baseline), _scenarios(candidate)
    now = now_ns if now_ns is not None else time.time_ns()
    common = {
        "pytracer.collection": collection,
        "pytracer.baseline_ref": baseline_ref,
        "pytracer.candidate_ref": candidate_ref,
    }
    counts: dict[str, int] = {}
    for verdict in verdicts.values():
        counts[_value(verdict)] = counts.get(_value(verdict), 0) + 1
    run = VerdictSpan(
        trace_id=new_trace_id(),
        span_id=new_span_id(),
        parent_span_id=None,
        name=f"pytracer reproduce {collection}",
        start_time_ns=now,
        end_time_ns=now,
        attributes={**common, **{f"pytracer.verdicts.{k}": n for k, n in sorted(counts.items())}},
    )
    spans = [run]
    for name, verdict in verdicts.items():
        value = _value(verdict)
        scenario = cand.get(name) or {}
        source = scenario.get("source_trace") or (base.get(name) or {}).get("source_trace")
        evaluation: dict[str, Any] = {
            "gen_ai.evaluation.name": EVALUATION,
            "gen_ai.evaluation.score.label": value,
        }
        if value in _SCORES:
            evaluation["gen_ai.evaluation.score.value"] = _SCORES[value]
        if reasons.get(name):
            evaluation["gen_ai.evaluation.explanation"] = reasons[name]
        attributes: dict[str, Any] = {
            **common,
            "pytracer.scenario": name,
            "pytracer.verdict": value,
            **evaluation,
        }
        if reasons.get(name):
            attributes["pytracer.reason"] = reasons[name]
        for which, found in (("baseline", base.get(name)), ("candidate", scenario)):
            if found and found.get("fingerprint"):
                attributes[f"pytracer.fingerprint.{which}"] = found["fingerprint"]
        repeats = ((candidate or {}).get("live_repeats") or {}).get(name)
        if repeats:
            attributes["pytracer.live_repeats"] = [str(r) for r in repeats]
        trace_id, parent_span_id, in_source = run.trace_id, run.span_id, False
        if isinstance(source, Mapping) and source.get("trace_id") and source.get("span_id"):
            trace_id, parent_span_id, in_source = str(source["trace_id"]), str(source["span_id"]), True
        spans.append(
            VerdictSpan(
                trace_id=trace_id,
                span_id=new_span_id(),
                parent_span_id=parent_span_id,
                name=f"pytracer verdict {name}",
                start_time_ns=now,
                end_time_ns=now,
                attributes=attributes,
                events=[("gen_ai.evaluation.result", evaluation)],
                status=_STATUS.get(value, "unset"),
            )
        )
        if in_source:
            # The run span names it too, so the run's own trace lists every verdict.
            run.attributes.setdefault("pytracer.verdicts.in_source_traces", []).append(name)
    return spans


# --- OTLP/JSON ----------------------------------------------------------------------


def _any(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, (list, tuple)):
        return {"arrayValue": {"values": [_any(v) for v in value]}}
    return {"stringValue": str(value)}


def _kv(attributes: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [{"key": k, "value": _any(v)} for k, v in attributes.items()]


_OTLP_STATUS = {"unset": 0, "ok": 1, "error": 2}


def otlp_json(spans: list[VerdictSpan]) -> dict[str, Any]:
    """The spans as an OTLP/JSON ``ExportTraceServiceRequest``."""
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": _kv({"service.name": "pytracer"})},
                "scopeSpans": [
                    {
                        "scope": {"name": "pytracer", "version": _PYTRACER_VERSION},
                        "spans": [
                            {
                                "traceId": s.trace_id,
                                "spanId": s.span_id,
                                "parentSpanId": s.parent_span_id or "",
                                "name": s.name,
                                "kind": 1,
                                "startTimeUnixNano": str(s.start_time_ns),
                                "endTimeUnixNano": str(s.end_time_ns),
                                "attributes": _kv(s.attributes),
                                "events": [
                                    {"name": n, "timeUnixNano": str(s.end_time_ns), "attributes": _kv(a)}
                                    for n, a in s.events
                                ],
                                "status": {"code": _OTLP_STATUS[s.status]},
                            }
                            for s in spans
                        ],
                    }
                ],
            }
        ]
    }


# --- sending ------------------------------------------------------------------------

ENDPOINT_VARS = ("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT")


class ExportError(RuntimeError):
    """The verdicts could not be sent; the message says why and what to set."""


def send(spans: list[VerdictSpan]) -> None:
    """Send the spans with OpenTelemetry's OTLP/HTTP (protobuf) exporter.

    The endpoint and headers come from the standard ``OTEL_EXPORTER_OTLP_*``
    variables. Nothing is sent to a default address: with no endpoint set, this
    raises instead.
    """
    if not any(os.getenv(var) for var in ENDPOINT_VARS):
        raise ExportError(
            "set OTEL_EXPORTER_OTLP_ENDPOINT (or OTEL_EXPORTER_OTLP_TRACES_ENDPOINT) to your "
            "backend's OTLP/HTTP endpoint, and OTEL_EXPORTER_OTLP_HEADERS to its authorization"
        )
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import Event, ReadableSpan
        from opentelemetry.sdk.trace.export import SpanExportResult
        from opentelemetry.sdk.util.instrumentation import InstrumentationScope
        from opentelemetry.trace import SpanContext, SpanKind, Status, StatusCode, TraceFlags
    except ImportError as exc:
        raise ExportError(
            'sending verdicts needs the OTLP exporter: pip install "pytracer-otel[export]"'
        ) from exc

    codes = {"unset": StatusCode.UNSET, "ok": StatusCode.OK, "error": StatusCode.ERROR}
    resource = Resource.create({"service.name": "pytracer"})
    scope = InstrumentationScope("pytracer", _PYTRACER_VERSION)

    def context(trace_id: str, span_id: str) -> Any:
        return SpanContext(int(trace_id, 16), int(span_id, 16), is_remote=False, trace_flags=TraceFlags(1))

    readable = [
        ReadableSpan(
            name=s.name,
            context=context(s.trace_id, s.span_id),
            parent=context(s.trace_id, s.parent_span_id) if s.parent_span_id else None,
            resource=resource,
            attributes=s.attributes,
            events=[Event(n, a, s.end_time_ns) for n, a in s.events],
            kind=SpanKind.INTERNAL,
            status=Status(codes[s.status]),
            start_time=s.start_time_ns,
            end_time=s.end_time_ns,
            instrumentation_scope=scope,
        )
        for s in spans
    ]
    exporter = OTLPSpanExporter()
    try:
        result = exporter.export(readable)
    finally:
        exporter.shutdown()
    if result is not SpanExportResult.SUCCESS:
        raise ExportError("the OTLP endpoint did not accept the verdicts (see the exporter's log above)")
