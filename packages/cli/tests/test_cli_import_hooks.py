"""Replaying an imported trace of an agent with no adapter: model calls through the hooks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from cli_testkit import write_collection
from typer.testing import CliRunner

from pytracer_cli.main import app

pytest.importorskip("pytracer_otel")
pytest.importorskip("openai")
pytest.importorskip("httpx")

runner = CliRunner()
TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
START = 1_795_000_000_000_000_000
ASK = {"role": "user", "parts": [{"type": "text", "content": "Weather in Paris?"}]}
CALL = {"role": "assistant", "parts": [
    {"type": "text", "content": "Checking."},
    {"type": "tool_call", "id": "call_7", "name": "get_weather", "arguments": {"city": "Paris"}},
]}
RESULT = {"role": "tool", "parts": [{"type": "tool_call_response", "id": "call_7", "response": "rainy, 14C"}]}
ANSWER = {"role": "assistant", "parts": [{"type": "text", "content": "Rainy, 14C."}]}


def _span(span_id: str, name: str, offset: int, attrs: dict[str, str]) -> dict[str, Any]:
    return {
        "traceId": TRACE, "spanId": span_id, "parentSpanId": "a000000000000001", "name": name,
        "startTimeUnixNano": str(START + offset), "endTimeUnixNano": str(START + offset + 5),
        "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in attrs.items()],
        "status": {"code": 1},
    }


def _chat(span_id: str, offset: int, inputs: list[Any], output: Any) -> dict[str, Any]:
    return _span(span_id, "chat m1", offset, {
        "gen_ai.operation.name": "chat", "gen_ai.request.model": "m1",
        "gen_ai.input.messages": json.dumps(inputs), "gen_ai.output.messages": json.dumps([output]),
    })


def _trace() -> dict[str, Any]:
    root = _span("a000000000000001", "invoke_agent weather", 0, {"gen_ai.operation.name": "invoke_agent"})
    root["parentSpanId"] = ""
    return {"resourceSpans": [{"resource": {"attributes": []}, "scopeSpans": [{"spans": [
        root,
        _chat("a000000000000002", 10, [ASK], CALL),
        _span("a000000000000003", "execute_tool get_weather", 20, {
            "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "get_weather",
            "gen_ai.tool.call.arguments": json.dumps({"city": "Paris"}), "gen_ai.tool.call.result": "rainy, 14C",
        }),
        _chat("a000000000000004", 30, [ASK, CALL, RESULT], ANSWER),
    ]}]}]}


def _run(tmp_path: Path, agent: str) -> tuple[Any, dict[str, Any]]:
    (tmp_path / "trace.json").write_text(json.dumps(_trace()))
    assert runner.invoke(app, ["import", str(tmp_path / "trace.json")]).exit_code == 0
    collection = write_collection(tmp_path, [{
        "name": "weather", "agent": agent, "trace": "trace.recording.jsonl",
        "entry": {"city": "Paris"}, "assertions": [{"type": "contains", "needle": "Rainy"}],
    }])
    run = runner.invoke(app, ["run", str(collection), "--json", str(tmp_path / "out.json")])
    return run, json.loads((tmp_path / "out.json").read_text())


def test_model_calls_and_an_op_tool_replay_from_the_trace(tmp_path: Path) -> None:
    run, report = _run(tmp_path, "cli_openai_agent:agent_with_op_tool")
    scenario = report["scenarios"][0]
    assert run.exit_code == 0, run.output
    assert scenario["return_value"] == "Rainy, 14C."
    assert scenario["unrecorded_calls"] == []
    # Both model calls were served (a live one would have raised), and the tool too,
    # matched on its argument by name.
    kinds = [(s["kind"], s["attributes"].get("pytracer.mock_match")) for s in scenario["spans"]]
    assert kinds == [("llm", None), ("tool", "imported"), ("llm", None)]


def test_a_tool_the_framework_runs_itself_makes_the_verdict_abstain(tmp_path: Path) -> None:
    from pytracer_runner import classify_reproduction, explain_reproduction

    run, report = _run(tmp_path, "cli_openai_agent:agent")
    scenario = report["scenarios"][0]
    # The tool ran live and said something else, so the next model call missed.
    assert scenario["unrecorded_calls"][:2] == ["tool 'get_weather'", "llm 'chat m1'"]
    verdicts = classify_reproduction(report, report)
    assert verdicts["weather"].value == "cannot_reproduce"
    reason = explain_reproduction(report, report, verdicts)["weather"]
    assert reason.startswith("The baseline never ran tool 'get_weather' through pyTracer")
    assert "decorate it with @pytracer.op" in reason
    assert "--env-file" not in reason


def test_a_tool_the_run_no_longer_calls_is_not_flagged() -> None:
    """A fix that drops a tool call is judged, not abstained on: only a call one of
    the run's own model answers asked for must go through pyTracer."""
    from pytracer_cli.runner import _tools_outside_pytracer
    from pytracer_replay import ReplayMode, ReplayResult
    from pytracer_sdk import Span, SpanKind, SpanStatus

    def span(span_id: str, kind: SpanKind, output: Any = None) -> Span:
        return Span(trace_id=TRACE, span_id=span_id, name="get_weather" if kind is SpanKind.TOOL else "chat m1",
                    kind=kind, tool_name="get_weather" if kind is SpanKind.TOOL else None, output=output,
                    start_time_ns=1)

    recording = [span("a000000000000002", SpanKind.LLM, {"messages": [CALL]}), span("a000000000000003", SpanKind.TOOL)]
    answered = {"messages": [ANSWER]}
    result = ReplayResult(return_value=None, status=SpanStatus.OK, mode=ReplayMode.FULL,
                          spans=[span("b000000000000001", SpanKind.LLM, answered)])
    _tools_outside_pytracer(recording, result)
    assert result.unrecorded_calls == [] and result.divergences == []

    asked = ReplayResult(return_value=None, status=SpanStatus.OK, mode=ReplayMode.FULL,
                         spans=[span("b000000000000001", SpanKind.LLM, {"messages": [CALL]})])
    _tools_outside_pytracer(recording, asked)
    assert asked.unrecorded_calls == ["tool 'get_weather'"]


def test_import_says_when_it_replaces_a_recording(tmp_path: Path) -> None:
    (tmp_path / "trace.json").write_text(json.dumps(_trace()))
    first = runner.invoke(app, ["import", str(tmp_path / "trace.json")])
    second = runner.invoke(app, ["import", str(tmp_path / "trace.json")])
    assert "Wrote " in first.output and "Replaced " in second.output
