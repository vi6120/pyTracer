"""Importing traces from other tools as draft recordings."""

from __future__ import annotations

import base64
import json
from typing import Any

import pytest
from pytracer_otel import (
    DRAFT_MISSING,
    draft_gaps,
    import_file,
    import_trace,
    model_call_input,
    normalize_messages,
)
from pytracer_sdk import Span, SpanKind, SpanStatus

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
OTHER_TRACE = "0af7651916cd43dd8448eb211c80319c"
EPOCH = 1_795_000_000_000_000_000  # November 2026, in nanoseconds


def _value(v: Any) -> dict[str, Any]:
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, list):
        return {"arrayValue": {"values": [_value(x) for x in v]}}
    return {"stringValue": v}


def _span(
    span_id: str,
    name: str,
    start: int,
    attrs: dict[str, Any],
    *,
    parent: str | None = None,
    trace: str = TRACE,
    status: int = 1,
    message: str = "",
    events: list[Any] | None = None,
) -> dict[str, Any]:
    return {
        "traceId": trace,
        "spanId": span_id,
        "parentSpanId": parent or "",
        "name": name,
        "kind": 1,
        "startTimeUnixNano": str(EPOCH + start * 1_000_000),
        "endTimeUnixNano": str(EPOCH + (start + 5) * 1_000_000),
        "attributes": [{"key": k, "value": _value(v)} for k, v in attrs.items()],
        "events": [
            {"name": n, "attributes": [{"key": k, "value": _value(v)} for k, v in a.items()]}
            for n, a in (events or [])
        ],
        "status": {"code": status, "message": message},
    }


def _otlp(*spans: dict[str, Any]) -> dict[str, Any]:
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "weather"}}]},
                "scopeSpans": [{"scope": {"name": "strands.telemetry"}, "spans": list(spans)}],
            }
        ]
    }


ASK = [{"role": "user", "parts": [{"type": "text", "content": "Weather in Paris?"}]}]
CALL = [
    {
        "role": "assistant",
        "parts": [
            {"type": "tool_call", "id": "call_1", "name": "get_weather", "arguments": {"city": "Paris"}}
        ],
        "finish_reason": "tool_call",
    }
]
ANSWER = [
    {"role": "assistant", "parts": [{"type": "text", "content": "Rainy, 14C."}], "finish_reason": "stop"}
]
RESULT = [
    {"role": "tool", "parts": [{"type": "tool_call_response", "id": "call_1", "response": "rainy, 14C"}]}
]


def _strands_trace(*, content: bool = True) -> dict[str, Any]:
    """A run as Strands emits it: GenAI v0.1.0 attributes, messages as JSON strings."""

    def chat(span_id: str, start: int, messages: Any, output: Any, parent: str) -> dict[str, Any]:
        attrs: dict[str, Any] = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": "aws.bedrock",
            "gen_ai.request.model": "claude-opus-5-5",
            "gen_ai.usage.input_tokens": 100,
            "gen_ai.usage.output_tokens": 20,
        }
        if content:
            attrs["gen_ai.system_instructions"] = json.dumps([{"type": "text", "content": "Be brief."}])
            attrs["gen_ai.input.messages"] = json.dumps(messages)
            attrs["gen_ai.output.messages"] = json.dumps(output)
        return _span(span_id, "chat", start, attrs, parent=parent)

    tool_attrs: dict[str, Any] = {
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.tool.name": "get_weather",
        "gen_ai.tool.call.id": "call_1",
    }
    if content:
        tool_attrs["gen_ai.tool.call.arguments"] = json.dumps({"city": "Paris"})
        tool_attrs["gen_ai.tool.call.result"] = "rainy, 14C"
    return _otlp(
        _span(
            "a000000000000001",
            "invoke_agent weather_agent",
            0,
            {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "weather_agent"},
        ),
        # A framework span the conventions do not describe: dropped, children re-attached.
        _span(
            "a000000000000002", "event_loop_cycle", 1, {"event_loop.cycle_id": "x"}, parent="a000000000000001"
        ),
        chat("a000000000000003", 2, ASK, CALL, "a000000000000002"),
        _span("a000000000000004", "execute_tool get_weather", 10, tool_attrs, parent="a000000000000002"),
        chat("a000000000000005", 20, ASK + CALL + RESULT, ANSWER, "a000000000000002"),
    )


def test_strands_trace_becomes_a_replayable_recording() -> None:
    draft = import_trace(_strands_trace())

    assert [(s.kind, s.name) for s in draft.spans] == [
        (SpanKind.AGENT, "invoke_agent weather_agent"),
        (SpanKind.LLM, "chat claude-opus-5-5"),
        (SpanKind.TOOL, "get_weather"),
        (SpanKind.LLM, "chat claude-opus-5-5"),
    ]
    agent, first, tool, second = draft.spans
    assert agent.agent_name == "weather_agent"
    assert {first.parent_span_id, tool.parent_span_id, second.parent_span_id} == {agent.span_id}
    assert draft.dropped == 1
    assert first.input["model"] == "claude-opus-5-5"
    assert first.input["messages"][0] == {
        "role": "system",
        "parts": [{"type": "text", "content": "Be brief."}],
    }
    assert first.output["messages"][0]["parts"][0]["arguments"] == {"city": "Paris"}
    assert first.output["messages"][0]["parts"][0]["id"] == "call_1"  # the agent reads the id back
    assert first.token_count == 120
    assert (tool.tool_name, tool.input, tool.output) == ("get_weather", {"city": "Paris"}, "rainy, 14C")
    assert draft.source == "otel-genai/0.1.0"
    assert len(draft.replayable) == 3
    # The clock and RNG, and the offered tools, which this trace does not record.
    assert [g.span_id for g in draft.gaps] == [None, None]
    assert draft.gaps[1].reason.startswith(
        "the trace does not record the tools offered to the model, the tool choice, the stop "
        "sequences and the output format"
    )
    assert first.attributes["pytracer.draft.unrecorded"] == ["tools", "tool_choice", "stop", "output_format"]
    assert draft.spans[0].resource.service_name == "weather"


def test_call_ids_are_left_out_of_the_match_key() -> None:
    draft = import_trace(_strands_trace())
    second = draft.spans[3]
    parts = [p for m in second.input["messages"] for p in m["parts"]]
    assert all("id" not in p for p in parts)


def test_a_trace_without_content_lists_every_gap() -> None:
    draft = import_trace(_strands_trace(content=False))
    reasons = [g.reason for g in draft.gaps if g.span_id]
    assert reasons == [
        "model input not captured (set OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY where the trace is captured)",
        "model output not captured (set OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY where the trace is captured)",
        "arguments of tool 'get_weather' not captured",
        "result of tool 'get_weather' not captured",
        "model input not captured (set OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY where the trace is captured)",
        "model output not captured (set OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY where the trace is captured)",
    ]
    assert draft.replayable == []
    assert draft.spans[1].attributes[DRAFT_MISSING][0].startswith("model input not captured")


def test_content_stored_outside_the_trace_is_named() -> None:
    trace = _otlp(
        _span(
            "b000000000000001",
            "chat",
            0,
            {
                "gen_ai.operation.name": "chat",
                "gen_ai.request.model": "m",
                "gen_ai.input.messages_ref": "s3://bucket/in.json",
                "gen_ai.output.messages_ref": "s3://bucket/out.json",
            },
        )
    )
    reasons = [g.reason for g in import_trace(trace).gaps if g.span_id]
    assert reasons == [
        "model input is stored outside the trace (s3://bucket/in.json) and was not fetched",
        "model output is stored outside the trace (s3://bucket/out.json) and was not fetched",
    ]


def test_the_recording_round_trips_with_its_gaps(tmp_path: Any) -> None:
    source = tmp_path / "trace.json"
    source.write_text(json.dumps(_strands_trace(content=False)))
    draft = import_file(source)
    spans = [Span.from_json(line) for line in draft.to_jsonl().splitlines()]
    assert [g.reason for g in draft_gaps(spans)] == [g.reason for g in draft.gaps]
    assert draft_gaps([Span(trace_id=TRACE, span_id="c000000000000001", name="x", start_time_ns=1)]) == []


def test_json_lines_and_base64_ids() -> None:
    trace = _strands_trace()
    span = trace["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    span["traceId"] = base64.b64encode(bytes.fromhex(TRACE)).decode()
    span["spanId"] = base64.b64encode(bytes.fromhex("a000000000000001")).decode()
    lines = "\n".join([json.dumps(trace), json.dumps(_otlp())])
    from pytracer_otel.otlp import load_json

    draft = import_trace(load_json(lines))
    assert draft.spans[0].trace_id == TRACE
    assert draft.spans[1].parent_span_id == "a000000000000001"


def test_several_traces_need_a_choice() -> None:
    trace = _strands_trace()
    trace["resourceSpans"][0]["scopeSpans"][0]["spans"].append(
        _span("d000000000000001", "chat", 50, {"gen_ai.operation.name": "chat"}, trace=OTHER_TRACE)
    )
    with pytest.raises(ValueError, match="holds 2 traces"):
        import_trace(trace)
    assert len(import_trace(trace, trace_id=OTHER_TRACE).spans) == 1
    with pytest.raises(ValueError, match="is not in the file"):
        import_trace(trace, trace_id="f" * 32)


def test_a_failed_tool_keeps_its_exception_type() -> None:
    trace = _otlp(
        _span(
            "e000000000000001",
            "execute_tool lookup",
            0,
            {
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.tool.name": "lookup",
                "gen_ai.tool.call.arguments": '{"id": 7}',
            },
            status=2,
            message="db down",
            events=[
                (
                    "exception",
                    {"exception.type": "neo4j.exceptions.ServiceUnavailable", "exception.message": "db down"},
                )
            ],
        )
    )
    span = import_trace(trace).spans[0]
    assert span.status is SpanStatus.ERROR
    assert (span.error_type, span.error_module, span.error_message) == (
        "ServiceUnavailable",
        "neo4j.exceptions",
        "db down",
    )
    assert DRAFT_MISSING not in span.attributes  # a failed call has no result to miss


def test_older_spellings_events_and_openllmetry() -> None:
    events = _otlp(
        _span(
            "f000000000000001",
            "chat gpt-4o",
            0,
            {"gen_ai.system": "openai", "gen_ai.request.model": "gpt-4o"},
            events=[
                ("gen_ai.user.message", {"content": "Weather in Paris?"}),
                ("gen_ai.choice", {"message": json.dumps({"content": "Rainy."}), "finish_reason": "stop"}),
            ],
        )
    )
    span = import_trace(events).spans[0]
    assert span.input == model_call_input("gpt-4o", ASK)
    assert span.output["messages"][0]["parts"] == [{"type": "text", "content": "Rainy."}]

    indexed = _otlp(
        _span(
            "f000000000000002",
            "openai.chat",
            0,
            {
                "gen_ai.request.model": "gpt-4o",
                "gen_ai.prompt.0.role": "user",
                "gen_ai.prompt.0.content": "Weather in Paris?",
                "gen_ai.completion.0.role": "assistant",
                "gen_ai.completion.0.content": "Rainy.",
            },
        )
    )
    span = import_trace(indexed).spans[0]
    assert span.input == model_call_input("gpt-4o", ASK)
    assert span.output["messages"] == [
        {"role": "assistant", "parts": [{"type": "text", "content": "Rainy."}]}
    ]


def test_openinference_trace() -> None:
    trace = _otlp(
        _span("1000000000000001", "agent", 0, {"openinference.span.kind": "AGENT"}),
        _span(
            "1000000000000002",
            "ChatCompletion",
            1,
            {
                "openinference.span.kind": "LLM",
                "llm.model_name": "gpt-4o",
                "llm.input_messages.0.message.role": "user",
                "llm.input_messages.0.message.content": "Weather in Paris?",
                "llm.output_messages.0.message.role": "assistant",
                "llm.output_messages.0.message.tool_calls.0.tool_call.id": "call_1",
                "llm.output_messages.0.message.tool_calls.0.tool_call.function.name": "get_weather",
                "llm.output_messages.0.message.tool_calls.0.tool_call.function.arguments": '{"city": "Paris"}',
                "llm.token_count.prompt": 10,
                "llm.token_count.completion": 5,
            },
            parent="1000000000000001",
        ),
        _span(
            "1000000000000003",
            "get_weather",
            5,
            {
                "openinference.span.kind": "TOOL",
                "tool.name": "get_weather",
                "input.value": '{"city": "Paris"}',
                "output.value": "rainy, 14C",
            },
            parent="1000000000000001",
        ),
        _span(
            "1000000000000004",
            "retrieve",
            6,
            {"openinference.span.kind": "RETRIEVER"},
            parent="1000000000000001",
        ),
    )
    draft = import_trace(trace)
    agent, llm, tool = draft.spans
    assert draft.source == "openinference" and draft.dropped == 1
    assert llm.input == model_call_input("gpt-4o", ASK)
    assert llm.output["messages"][0]["parts"][0] == {
        "type": "tool_call",
        "id": "call_1",
        "name": "get_weather",
        "arguments": {"city": "Paris"},
    }
    assert llm.token_count == 15
    assert (tool.tool_name, tool.input, tool.output) == ("get_weather", {"city": "Paris"}, "rainy, 14C")


def test_langfuse_export_matches_the_same_call_from_opentelemetry() -> None:
    export = {
        "id": "trace-123",
        "observations": [
            {
                "id": "obs-agent",
                "type": "AGENT",
                "name": "weather_agent",
                "startTime": "2026-11-20T10:00:00Z",
                "endTime": "2026-11-20T10:00:05Z",
            },
            {
                "id": "obs-gen",
                "type": "GENERATION",
                "name": "chat",
                "parentObservationId": "obs-agent",
                "startTime": "2026-11-20T10:00:01.250Z",
                "endTime": "2026-11-20T10:00:02Z",
                "model": "claude-opus-5-5",
                "input": [
                    {"role": "system", "content": "Be brief."},
                    {"role": "user", "content": "Weather in Paris?"},
                ],
                "output": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_9",
                            "type": "function",
                            "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'},
                        }
                    ],
                },
                "usageDetails": {"input": 100, "output": 20, "total": 120},
            },
            {
                "id": "obs-tool",
                "type": "TOOL",
                "name": "get_weather",
                "parentObservationId": "obs-agent",
                "startTime": "2026-11-20T10:00:02Z",
                "level": "ERROR",
                "statusMessage": "timeout",
                "input": {"city": "Paris"},
            },
            {
                "id": "obs-span",
                "type": "SPAN",
                "name": "glue",
                "parentObservationId": "obs-agent",
                "startTime": "2026-11-20T10:00:03Z",
            },
        ],
    }
    draft = import_trace(export)
    agent, gen, tool = draft.spans
    assert draft.source == "langfuse" and draft.dropped == 1
    assert gen.parent_span_id == agent.span_id and gen.start_time_ns % 1_000_000_000 == 250_000_000
    # The same call imported from OpenTelemetry gets the same key, so either source replays it.
    assert gen.input == import_trace(_strands_trace()).spans[1].input
    assert gen.token_count == 120
    assert tool.status is SpanStatus.ERROR and tool.error_message == "timeout"
    assert [g.reason for g in draft.gaps if g.span_id] == []


def test_unreadable_input_says_why() -> None:
    with pytest.raises(ValueError, match="not a trace"):
        import_trace({"hello": "world"})
    with pytest.raises(ValueError, match="no agent, model or tool spans"):
        import_trace(_otlp(_span("2000000000000001", "GET /", 0, {"http.method": "GET"})))


def test_openai_and_genai_messages_normalize_alike() -> None:
    openai = [
        {"role": "developer", "content": [{"type": "text", "text": "Be brief."}]},
        {"role": "tool", "tool_call_id": "c", "content": '{"t": 14}'},
    ]
    assert normalize_messages(openai) == [
        {"role": "system", "parts": [{"type": "text", "content": "Be brief."}]},
        {"role": "tool", "parts": [{"type": "tool_call_response", "id": "c", "response": {"t": 14}}]},
    ]
    assert normalize_messages(None) is None
    assert normalize_messages("hi") == [{"role": "user", "parts": [{"type": "text", "content": "hi"}]}]


def test_the_attribute_names_match_what_replay_reads() -> None:
    # Replay skips a span with a gap by this name: if the two ever drifted apart,
    # a gap would be served as a recording again.
    mocks = pytest.importorskip("pytracer_replay.mocks")
    from pytracer_otel import DRAFT, DRAFT_UNRECORDED

    assert (DRAFT, DRAFT_MISSING, DRAFT_UNRECORDED) == (
        mocks.DRAFT,
        mocks.DRAFT_MISSING,
        mocks.DRAFT_UNRECORDED,
    )
