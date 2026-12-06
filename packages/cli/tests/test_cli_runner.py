"""Runner: recorded trace -> replay -> assertions -> scenario pass/fail."""

from __future__ import annotations

import sys
from pathlib import Path

import cli_sample_agent
import pytest
from cli_testkit import record_trace, write_collection

from pytracer_cli import run_path
from pytracer_cli.runner import load_agent


def _make(tmp_path: Path, assertions: list[dict[str, object]]) -> Path:
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    return write_collection(
        tmp_path,
        [
            {
                "name": "happy-path",
                "agent": "cli_sample_agent:agent",
                "entry": {"task": "find cats"},
                "trace": "trace.jsonl",
                "mode": "full",
                "assertions": assertions,
            }
        ],
    )


def test_passing_collection(tmp_path: Path) -> None:
    collection = _make(tmp_path, [{"type": "no_errors"}, {"type": "contains", "needle": "summary"}])
    result = run_path(collection)
    assert result.passed
    assert result.counts == {"total": 1, "passed": 1, "failed": 0}
    assert result.scenarios[0].fingerprint is None  # a passing run has no fingerprint


def test_failing_assertion(tmp_path: Path) -> None:
    collection = _make(tmp_path, [{"type": "contains", "needle": "not-in-output"}])
    result = run_path(collection)
    assert not result.passed
    assert result.counts["failed"] == 1
    assert not result.scenarios[0].assertions[0].passed


def test_bad_agent_path_is_config_error(tmp_path: Path) -> None:
    record_trace(cli_sample_agent.agent, {"task": "x"}, tmp_path / "trace.jsonl")
    collection = write_collection(
        tmp_path,
        [
            {
                "name": "broken",
                "agent": "nope_module:agent",
                "trace": "trace.jsonl",
                "assertions": [],
            }
        ],
    )
    result = run_path(collection)
    assert not result.passed
    assert result.scenarios[0].config_error is not None
    assert "could not import" in result.scenarios[0].config_error


def test_missing_trace_is_config_error(tmp_path: Path) -> None:
    collection = write_collection(
        tmp_path,
        [{"name": "s", "agent": "cli_sample_agent:agent", "trace": "absent.jsonl", "assertions": []}],
    )
    result = run_path(collection)
    assert not result.passed
    assert "trace file not found" in (result.scenarios[0].config_error or "")


def test_load_agent_imports_from_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # An agent module living in the project dir is importable when run from there.
    (tmp_path / "myagent.py").write_text("def run():\n    return 'ok'\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "myagent", raising=False)
    agent = load_agent("myagent:run")
    assert agent() == "ok"


def test_deterministic_replay_does_not_call_live_tools(tmp_path: Path) -> None:
    # Recording captures real outputs; replay must reproduce them without new live effects.
    collection = _make(tmp_path, [{"type": "contains", "needle": "result for find cats"}])
    result = run_path(collection)
    assert result.passed
    assert result.scenarios[0].replay.return_value == "summary: {'results': ['result for find cats']}"


def test_full_mode_fails_on_unrecorded_call_instead_of_going_live(tmp_path: Path) -> None:
    # Record with one input, replay with a drifted input so the recorded call no
    # longer matches. In full mode this must FAIL with a clear reason, not silently
    # run the tool/model live (which would make the result depend on the machine).
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    collection = write_collection(
        tmp_path,
        [
            {
                "name": "prompt-drift",
                "agent": "cli_sample_agent:agent",
                "entry": {"task": "find dogs"},
                "trace": "trace.jsonl",
                "mode": "full",
                "assertions": [{"type": "no_errors"}],
            }
        ],
    )
    result = run_path(collection)
    assert not result.passed
    assert result.scenarios[0].replay.error_type == "MissingMockError"
    assert "no recording" in (result.scenarios[0].replay.error_message or "")


def test_scenario_strict_false_allows_live_fallback(tmp_path: Path) -> None:
    # With strict and sandbox turned off in the scenario, an unrecorded tool call
    # runs live instead of failing (the sample tool is pure Python, so it just
    # runs). The new task also changes the model's input, and a changed model call
    # runs live only when asked (evaluate_changed_prompts), never as a fallback.
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    collection = write_collection(
        tmp_path,
        [
            {
                "name": "prompt-drift-live",
                "agent": "cli_sample_agent:agent",
                "entry": {"task": "find dogs"},
                "trace": "trace.jsonl",
                "mode": "full",
                "strict": False,
                "sandbox": False,
                "assertions": [{"type": "no_errors"}],
            }
        ],
    )
    (fallback,) = run_path(collection).scenarios
    assert not fallback.passed
    assert fallback.replay.live_fallbacks == ["tool 'search'"]
    assert "llm 'summarize'" in (fallback.replay.error_message or "")
    (evaluated,) = run_path(collection, evaluate_changed_prompts=True).scenarios
    assert evaluated.passed
    assert evaluated.replay.live_fallbacks == ["tool 'search'", "llm 'summarize'"]


def test_run_path_strict_override_beats_full_mode_default(tmp_path: Path) -> None:
    # The CLI override (--no-strict/--no-sandbox) wins over the full-mode default.
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    collection = write_collection(
        tmp_path,
        [
            {
                "name": "drift",
                "agent": "cli_sample_agent:agent",
                "entry": {"task": "find dogs"},
                "trace": "trace.jsonl",
                "mode": "full",
                "assertions": [{"type": "no_errors"}],
            }
        ],
    )
    assert not run_path(collection).passed  # full-mode default is strict
    # The override lets the tool run live (the changed model call needs its own flag).
    assert run_path(
        collection, strict=False, sandbox=False, evaluate_changed_prompts=True
    ).passed


def test_structural_assertions_pass_from_a_collection(tmp_path: Path) -> None:
    # route / tools_used / step_count wired through the collection schema.
    collection = _make(
        tmp_path,
        [
            {"type": "route", "expected": ["researcher"]},
            {"type": "tools_used", "expected": ["search"]},
            {"type": "step_count", "kind": "tool", "expected": 1},
        ],
    )
    assert run_path(collection).passed


def test_route_assertion_catches_an_unexpected_route(tmp_path: Path) -> None:
    # A route expectation that does not match the run fails, catching a path
    # regression that an output-only assertion would miss.
    collection = _make(tmp_path, [{"type": "route", "expected": ["researcher", "verifier"]}])
    result = run_path(collection)
    assert not result.passed
    assert not result.scenarios[0].assertions[0].passed


def test_selective_live_runs_from_a_collection(tmp_path: Path) -> None:
    # `live` names ops to run live while the rest stay frozen; the scenario still
    # passes (search is served from the recording, summarize runs live).
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    collection = write_collection(
        tmp_path,
        [
            {
                "name": "selective",
                "agent": "cli_sample_agent:agent",
                "entry": {"task": "find cats"},
                "trace": "trace.jsonl",
                "mode": "full",
                "live": ["summarize"],
                "assertions": [{"type": "no_errors"}, {"type": "contains", "needle": "summary"}],
            }
        ],
    )
    assert run_path(collection).passed


def test_uninstrumented_agent_fails_with_guidance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A non-empty trace, but the scenario's agent makes no @op calls (as an
    # adapter-captured run would): fail loudly with guidance, not a false green.
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    (tmp_path / "noop_agent.py").write_text("def run(**kw):\n    return 'ran live'\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "noop_agent", raising=False)
    collection = write_collection(
        tmp_path,
        [
            {
                "name": "adapter-like",
                "agent": "noop_agent:run",
                "trace": "trace.jsonl",
                "mode": "full",
                "assertions": [{"type": "no_errors"}],
            }
        ],
    )
    result = run_path(collection)
    assert not result.passed
    assert "@op" in (result.scenarios[0].config_error or "")


def test_live_and_freeze_overlap_is_config_error(tmp_path: Path) -> None:
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    collection = write_collection(
        tmp_path,
        [
            {
                "name": "bad",
                "agent": "cli_sample_agent:agent",
                "entry": {"task": "find cats"},
                "trace": "trace.jsonl",
                "mode": "full",
                "live": ["search"],
                "freeze": ["search"],
                "assertions": [{"type": "no_errors"}],
            }
        ],
    )
    result = run_path(collection)
    assert not result.passed
    assert "both live and frozen" in (result.scenarios[0].config_error or "")


def _pinned(tmp_path: Path, reproduces: dict[str, list[str]]) -> Path:
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    return write_collection(tmp_path, [{
        "name": "pinned", "agent": "cli_sample_agent:agent", "entry": {"task": "find cats"},
        "trace": "trace.jsonl", "mode": "full",
        "assertions": [{"type": "no_errors"}, {"type": "contains", "needle": "not-in-output"}],
        "reproduces": reproduces,
    }])


def test_a_run_says_whether_it_shows_the_captured_failure(tmp_path: Path) -> None:
    # The run fails `contains` and passes `no_errors`: exactly the declared failure.
    shown = run_path(_pinned(tmp_path, {"fails": ["contains"], "passes": ["no_errors"]})).scenarios[0]
    assert shown.shows_failure is True
    assert shown.reproduces == {"fails": ["contains"], "passes": ["no_errors"]}


def test_a_run_with_another_failure_does_not_show_it(tmp_path: Path) -> None:
    # Declared: `no_errors` fails. It passes here, so this run shows another failure.
    other = run_path(_pinned(tmp_path, {"fails": ["no_errors"]})).scenarios[0]
    assert other.shows_failure is False


def test_a_scenario_without_reproduces_reports_none(tmp_path: Path) -> None:
    result = run_path(_make(tmp_path, [{"type": "no_errors"}])).scenarios[0]
    assert result.reproduces is None and result.shows_failure is None


def _what_if(tmp_path: Path, counterfactual: dict[str, object], needle: str) -> Path:
    record_trace(cli_sample_agent.agent, {"task": "find cats"}, tmp_path / "trace.jsonl")
    return write_collection(tmp_path, [{
        "name": "what-if", "agent": "cli_sample_agent:agent", "entry": {"task": "find cats"},
        "trace": "trace.jsonl", "mode": "full",
        "assertions": [{"type": "contains", "needle": needle}],
        "counterfactual": counterfactual,
    }])


def test_a_counterfactual_serves_the_edited_answer_and_runs_the_rest_live(tmp_path: Path) -> None:
    # What if the search had found something else? The model call after it runs live
    # on the edited result, so its output reflects the edit.
    collection = _what_if(
        tmp_path,
        {"call": "search", "output": {"results": ["a dog"]}, "reason": "the search finds a dog"},
        "a dog",
    )
    scenario = run_path(collection).scenarios[0]
    assert scenario.passed, scenario.replay.error_message
    # The edited search was served; the model call after it is where the run went live.
    assert scenario.replay.cut_at == "llm 'summarize'"
    assert scenario.replay.return_value == "summary: {'results': ['a dog']}"
    assert scenario.counterfactual == {"call": "search", "occurrence": 1, "reason": "the search finds a dog"}


def test_set_changes_fields_of_a_recorded_answer(tmp_path: Path) -> None:
    collection = _what_if(
        tmp_path, {"call": "search", "set": {"results": ["a bird"]}, "reason": "a bird"}, "a bird"
    )
    assert run_path(collection).scenarios[0].passed


def test_a_counterfactual_for_a_call_the_recording_lacks_is_a_config_error(tmp_path: Path) -> None:
    collection = _what_if(tmp_path, {"call": "search", "occurrence": 2, "output": "x", "reason": "r"}, "x")
    scenario = run_path(collection).scenarios[0]
    assert not scenario.passed
    assert "no call number 2" in (scenario.config_error or "")


def test_set_on_a_plain_answer_asks_for_output(tmp_path: Path) -> None:
    collection = _what_if(tmp_path, {"call": "summarize", "set": {"x": 1}, "reason": "r"}, "x")
    assert "replace it with 'output'" in (run_path(collection).scenarios[0].config_error or "")


def test_set_builds_nested_values_with_the_answers_own_types() -> None:
    # A counterfactual that changes a reply's tool calls gives them as plain data; the
    # replay must hand the agent the framework's types, not dicts.
    from pydantic import BaseModel

    from pytracer_cli.collection import CounterfactualSpec
    from pytracer_cli.runner import _with_fields

    class Call(BaseModel):
        name: str
        arguments: dict[str, object]

    class Reply(BaseModel):
        content: str | None = None
        tool_calls: list[Call] = []

    edited = _with_fields(Reply(tool_calls=[Call(name="a", arguments={})]),
                          {"tool_calls": [{"name": "b", "arguments": {"x": 1}}]})
    assert isinstance(edited.tool_calls[0], Call) and edited.tool_calls[0].name == "b"
    with pytest.raises(Exception, match="does not fit"):
        _with_fields(Reply(), {"tool_calls": "not a list"})
    assert CounterfactualSpec  # imported for the schema the field comes from


def test_reproduces_can_pin_how_a_check_fails() -> None:
    # B5 of the v2.1 benchmark: the bug sends the return with 2 of 3 items, so
    # `writes` fails "with other arguments". A recording where the model never made
    # the return fails `writes` too, but never reaches the bug: pinned by how it
    # fails, that recording does not show the captured failure.
    from pytracer_replay import AssertionResult

    from pytracer_cli.collection import ReproducesSpec
    from pytracer_cli.runner import shows_failure

    pinned = ReproducesSpec(fails=["writes"], how={"writes": "return called 0 of 1 with other arguments"})
    truncated = [AssertionResult("writes", False, "...", "return called 0 of 1 with other arguments")]
    never_made = [AssertionResult("writes", False, "...", "return called 0 of 1")]
    assert shows_failure(pinned, truncated) is True
    assert shows_failure(pinned, never_made) is False
    # Without `how`, both show it, as before.
    assert shows_failure(ReproducesSpec(fails=["writes"]), never_made) is True


def test_a_report_lists_how_only_when_it_is_pinned(tmp_path: Path) -> None:
    plain = run_path(_pinned(tmp_path, {"fails": ["contains"]})).scenarios[0]
    assert plain.reproduces == {"fails": ["contains"], "passes": []}
