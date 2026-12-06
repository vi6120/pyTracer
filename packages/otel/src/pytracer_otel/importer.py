"""Turn a trace from another tool into a pyTracer draft recording.

A recording made by pyTracer carries everything replay needs. A trace made by an
observability tool usually does not: content capture may be off, a tool's result
may be left out, and no trace records the clock or the random draws. So an
imported trace becomes a **draft** recording: the spans that carry their payloads
replay like any other, and every gap is listed, on the span it belongs to
(``pytracer.draft.missing``) and in :attr:`DraftRecording.gaps`, so ``pytracer
reproduce`` can abstain with the reason instead of judging on a guess.

Only agent, model and tool spans are kept. A span the conventions do not describe
(an HTTP request, a framework's internal step) is dropped, and its children are
attached to its nearest kept ancestor.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pytracer_sdk import Resource, Span, SpanKind, SpanStatus

from . import langfuse, otlp
from .conventions import Interpretation, interpret

DRAFT = "pytracer.draft"
DRAFT_SOURCE = "pytracer.draft.source"
DRAFT_MISSING = "pytracer.draft.missing"
# The settings of a model call its trace does not record (tools offered, tool choice,
# stop sequences, output format): replay matches the call without them, and reproduce
# compares what the two refs send instead.
DRAFT_UNRECORDED = "pytracer.draft.unrecorded"
_SETTING_WORDS = {
    "tools": "the tools offered to the model",
    "tool_choice": "the tool choice",
    "stop": "the stop sequences",
    "output_format": "the output format",
}

# True of every imported trace, whatever it carries.
RECORDING_GAPS = (
    "the clock and random draws are not in the trace: values the agent read from "
    "them during the run cannot be served again",
)


@dataclass(frozen=True)
class Gap:
    """Something replay needs that the trace does not carry."""

    span_id: str | None  # None for a gap of the whole recording
    span_name: str | None
    reason: str


@dataclass
class DraftRecording:
    spans: list[Span]
    source: str  # the convention(s) read, e.g. "otel-genai/0.1.0"
    gaps: list[Gap] = field(default_factory=list)
    dropped: int = 0  # spans that were neither agent, model nor tool calls

    def to_jsonl(self) -> str:
        return "".join(span.to_json() + "\n" for span in self.spans)

    @property
    def replayable(self) -> list[Span]:
        """Model and tool spans that carry everything replay needs."""
        return [
            s for s in self.spans if s.kind.value in ("llm", "tool") and not s.attributes.get(DRAFT_MISSING)
        ]


def _select_trace(pairs: list[tuple[otlp.RawSpan, Interpretation | None, str]], trace_id: str | None) -> str:
    traces = sorted({raw.trace_id for raw, _, _ in pairs})
    if not traces:
        raise ValueError("the file holds no spans")
    if trace_id is not None:
        wanted = trace_id.lower()
        if wanted not in traces:
            raise ValueError(f"trace {trace_id} is not in the file; it holds {', '.join(traces)}")
        return wanted
    if len(traces) > 1:
        raise ValueError(f"the file holds {len(traces)} traces; pick one with trace_id: {', '.join(traces)}")
    return traces[0]


def _build(
    pairs: list[tuple[otlp.RawSpan, Interpretation | None, str]], trace_id: str | None
) -> DraftRecording:
    chosen = _select_trace(pairs, trace_id)
    pairs = [p for p in pairs if p[0].trace_id == chosen]
    parents = {raw.span_id: raw.parent_span_id for raw, _, _ in pairs}
    kept = {raw.span_id for raw, meaning, _ in pairs if meaning is not None}

    def kept_parent(span_id: str | None) -> str | None:
        seen: set[str] = set()
        while span_id is not None and span_id not in kept and span_id not in seen:
            seen.add(span_id)
            span_id = parents.get(span_id)
        return span_id if span_id in kept else None

    meanings = {raw.span_id: meaning for raw, meaning, _ in pairs if meaning is not None}

    def agent_tools(span_id: str | None) -> list[str] | None:
        """The tools the nearest agent span above lists (gen_ai.agent.tools)."""
        seen: set[str] = set()
        while span_id is not None and span_id not in seen:
            seen.add(span_id)
            found = meanings.get(span_id)
            if found is not None and found.kind is SpanKind.AGENT and found.agent_tools:
                return found.agent_tools
            span_id = parents.get(span_id)
        return None

    spans: list[Span] = []
    gaps: list[Gap] = []
    sources: list[str] = []
    for raw, meaning, source in pairs:
        if meaning is None:
            continue
        if source not in sources:
            sources.append(source)
        if meaning.kind is SpanKind.LLM and "tools" in meaning.unrecorded and isinstance(meaning.input, dict):
            # A model call whose span does not list its tools (Strands) was offered
            # the tools of the agent that made it.
            inherited = agent_tools(raw.parent_span_id)
            if inherited:
                meaning.input["tools"] = sorted(inherited)
                meaning.unrecorded.remove("tools")
        attributes: dict[str, Any] = {DRAFT: True, DRAFT_SOURCE: source}
        if meaning.unrecorded:
            attributes[DRAFT_UNRECORDED] = list(meaning.unrecorded)
        if meaning.missing:
            attributes[DRAFT_MISSING] = list(meaning.missing)
            gaps.extend(Gap(raw.span_id, meaning.name, reason) for reason in meaning.missing)
        error = raw.status == "error" or meaning.error_type is not None
        spans.append(
            Span(
                trace_id=raw.trace_id,
                span_id=raw.span_id,
                parent_span_id=kept_parent(raw.parent_span_id),
                name=meaning.name,
                kind=meaning.kind,
                agent_name=meaning.agent_name,
                tool_name=meaning.tool_name,
                input=meaning.input,
                output=meaning.output,
                start_time_ns=raw.start_time_ns,
                end_time_ns=raw.end_time_ns,
                token_count=meaning.token_count,
                status=SpanStatus.ERROR if error else SpanStatus.OK,
                error_type=(meaning.error_type or "Exception") if error else None,
                error_module=meaning.error_module if error else None,
                error_message=(meaning.error_message or raw.status_message) if error else None,
                attributes=attributes,
                resource=Resource(service_name=str(raw.resource.get("service.name") or "imported-trace")),
            )
        )
    if not spans:
        raise ValueError(
            "no agent, model or tool spans found: the trace follows neither the OpenTelemetry "
            "GenAI conventions nor OpenInference"
        )
    gaps.extend(Gap(None, None, reason) for reason in _recording_gaps(spans))
    return DraftRecording(spans, ", ".join(sources), gaps, dropped=len(pairs) - len(spans))


def _pairs_from_otlp(data: Any) -> list[tuple[otlp.RawSpan, Interpretation | None, str]]:
    pairs: list[tuple[otlp.RawSpan, Interpretation | None, str]] = []
    for raw in otlp.read_spans(data):
        found = interpret(raw)
        pairs.append((raw, *found) if found else (raw, None, ""))
    return pairs


def import_trace(data: Any, *, trace_id: str | None = None) -> DraftRecording:
    """A draft recording from parsed trace data (OTLP/JSON or a Langfuse export)."""
    if otlp.is_otlp(data):
        return _build(_pairs_from_otlp(data), trace_id)
    if langfuse.is_langfuse(data):
        pairs = [(raw, meaning, "langfuse") for raw, meaning in langfuse.read_observations(data)]
        return _build(pairs, trace_id)
    raise ValueError("not a trace pyTracer can read: expected OTLP/JSON (resourceSpans) or a Langfuse export")


def import_file(path: str | Path, *, trace_id: str | None = None) -> DraftRecording:
    """A draft recording from a trace file: OTLP/JSON, OTLP JSON lines, or a Langfuse export."""
    return import_trace(otlp.load_json(Path(path).read_text(encoding="utf-8")), trace_id=trace_id)


def draft_gaps(spans: Iterable[Span]) -> list[Gap]:
    """The gaps an imported recording carries, read back from its spans.

    Empty for a recording pyTracer made itself, which has none.
    """
    spans = list(spans)
    gaps = [
        Gap(s.span_id, s.name, str(reason)) for s in spans for reason in s.attributes.get(DRAFT_MISSING) or []
    ]
    if any(s.attributes.get(DRAFT) for s in spans):
        gaps.extend(Gap(None, None, reason) for reason in _recording_gaps(spans))
    return gaps


def _recording_gaps(spans: list[Span]) -> list[str]:
    """What the whole recording lacks: always the clock and random draws, and any
    model-call setting its trace did not record."""
    reasons = list(RECORDING_GAPS)
    unrecorded = {name for s in spans for name in s.attributes.get(DRAFT_UNRECORDED) or []}
    if unrecorded:
        named = [words for name, words in _SETTING_WORDS.items() if name in unrecorded]
        listed = ", ".join(named[:-1]) + (" and " if len(named) > 1 else "") + named[-1]
        reasons.append(
            f"the trace does not record {listed}: model calls are matched without them, and a "
            "verdict abstains if the branch sends the model something different there than the "
            "baseline"
        )
    return reasons
