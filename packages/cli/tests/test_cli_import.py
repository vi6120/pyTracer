"""`pytracer import`: replay a run from another tool's OpenTelemetry trace."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from cli_testkit import write_collection
from typer.testing import CliRunner

from pytracer_cli.main import app

pytest.importorskip("pytracer_otel")

runner = CliRunner()
TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"


def _attr(key: str, value: str) -> dict[str, Any]:
    return {"key": key, "value": {"stringValue": value}}


def _trace(*, result: bool = True) -> dict[str, Any]:
    tool = [
        _attr("gen_ai.operation.name", "execute_tool"),
        _attr("gen_ai.tool.name", "get_weather"),
        _attr("gen_ai.tool.call.arguments", json.dumps({"city": "Paris"})),
    ]
    if result:
        tool.append(_attr("gen_ai.tool.call.result", "rainy, 14C"))
    start = 1_795_000_000_000_000_000
    return {"resourceSpans": [{"resource": {"attributes": []}, "scopeSpans": [{"spans": [
        {"traceId": TRACE, "spanId": "a000000000000001", "name": "invoke_agent weather_agent",
         "startTimeUnixNano": str(start), "endTimeUnixNano": str(start + 100),
         "attributes": [_attr("gen_ai.operation.name", "invoke_agent")], "status": {"code": 1}},
        {"traceId": TRACE, "spanId": "a000000000000002", "parentSpanId": "a000000000000001",
         "name": "execute_tool get_weather", "startTimeUnixNano": str(start + 10),
         "endTimeUnixNano": str(start + 20), "attributes": tool, "status": {"code": 1}},
    ]}]}]}


def _import_and_run(tmp_path: Path, *, result: bool) -> tuple[str, Any, dict[str, Any]]:
    (tmp_path / "trace.json").write_text(json.dumps(_trace(result=result)))
    imported = runner.invoke(app, ["import", str(tmp_path / "trace.json")])
    assert imported.exit_code == 0, imported.output
    collection = write_collection(tmp_path, [{
        "name": "weather",
        "agent": "cli_weather_agent:agent",
        "trace": "trace.recording.jsonl",
        "entry": {"city": "Paris"},
        "assertions": [{"type": "contains", "needle": "rainy"}],
    }])
    run = runner.invoke(app, ["run", str(collection), "--json", str(tmp_path / "out.json")])
    report = json.loads((tmp_path / "out.json").read_text())["scenarios"][0]
    return imported.output, run, report


def test_an_imported_trace_replays_its_tool_call(tmp_path: Path) -> None:
    output, run, report = _import_and_run(tmp_path, result=True)
    assert "Imported 2 spans (1 agent, 1 tool) read as otel-genai/0.1.0." in output
    assert "1 of 1 model and tool calls can be replayed." in output
    assert "clock and random draws" in output
    assert run.exit_code == 0, run.output
    assert "1×imported" in run.output  # matched on its values, and shown as such
    assert report["passed"] and report["draft"] and report["draft_gaps"] == []
    # Where it came from, so its verdict can be exported into that trace.
    assert report["source_trace"] == {"trace_id": TRACE, "span_id": "a000000000000001"}


def test_a_call_the_trace_lacks_is_never_served(tmp_path: Path) -> None:
    output, run, report = _import_and_run(tmp_path, result=False)
    assert "0 of 1 model and tool calls can be replayed." in output
    assert "get_weather: result of tool 'get_weather' not captured" in output
    assert run.exit_code == 1
    assert (
        "replay error: the imported trace has no data for tool 'get_weather' "
        "(result of tool 'get_weather' not captured), so it could not be served"
    ) in run.output
    assert "MissingMockError" not in run.output
    assert report["draft_gaps"] == [
        {"op": "get_weather", "kind": "tool", "reason": "result of tool 'get_weather' not captured"}
    ]
    assert report["return_value"] is None  # the live tool never ran in its place


def test_import_errors_are_plain(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text("{}")
    result = runner.invoke(app, ["import", str(tmp_path / "bad.json")])
    assert result.exit_code == 2
    assert "not a trace pyTracer can read" in result.output


def test_import_writes_where_asked(tmp_path: Path) -> None:
    (tmp_path / "trace.json").write_text(json.dumps(_trace()))
    out = tmp_path / "rec" / "weather.jsonl"
    out.parent.mkdir()
    result = runner.invoke(app, ["import", str(tmp_path / "trace.json"), "-o", str(out), "--trace-id", TRACE])
    assert result.exit_code == 0, result.output
    assert len(out.read_text().splitlines()) == 2


def test_reproduce_verdicts_are_written_as_spans(tmp_path: Path) -> None:
    from pytracer_cli.main import _export_verdicts

    out = tmp_path / "verdicts.json"
    _export_verdicts(
        collection="tests/collection.yaml",
        baseline_ref="main",
        candidate_ref="fix",
        verdicts={"weather": "fixed"},
        reasons={},
        baseline_results={"scenarios": [{"name": "weather"}]},
        candidate_results={"scenarios": [{"name": "weather", "source_trace": {"trace_id": TRACE, "span_id": "a000000000000001"}}]},
        out=out,
        send=False,
    )
    spans = json.loads(out.read_text())["resourceSpans"][0]["scopeSpans"][0]["spans"]
    verdict = next(s for s in spans if s["name"] == "pytracer verdict weather")
    assert (verdict["traceId"], verdict["parentSpanId"]) == (TRACE, "a000000000000001")
