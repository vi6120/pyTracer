"""Hermetic tests for cross-branch reproduction orchestration."""

from __future__ import annotations

from typing import Any

import pytest
from pytracer_replay import Outcome
from pytracer_runner import classify_reproduction

from pytracer_cli.reproduce import all_fixed, format_verdicts, run_reproduction


class _Result:
    def __init__(self, results: Any, stderr: str = "", timed_out: bool = False) -> None:
        self.results = results
        self.stderr = stderr
        self.timed_out = timed_out


class FakeRunner:
    def __init__(self, by_ref: dict[str, Any]) -> None:
        self._by_ref = by_ref
        self.calls: list[tuple[str, str, Any, Any, Any, Any]] = []
        self.evaluate_flags: list[bool] = []
        self.install_flags: list[bool | None] = []

    def reproduce(
        self,
        ref: str,
        collection_path: str,
        *,
        frozen_trace: Any = None,
        trace_dest: Any = None,
        env_file: Any = None,
        env_dest: Any = ".env",
        evaluate_changed_prompts: bool = False,
        install: bool | None = None,
    ) -> _Result:
        self.calls.append((ref, collection_path, frozen_trace, trace_dest, env_file, env_dest))
        self.evaluate_flags.append(evaluate_changed_prompts)
        self.install_flags.append(install)
        return _Result(self._by_ref[ref])


def _run(scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    return {"scenarios": scenarios}


def test_fixed_when_candidate_passes() -> None:
    runner = FakeRunner(
        {
            "main": _run([{"name": "s", "passed": False, "fingerprint": "fp1"}]),
            "feature": _run([{"name": "s", "passed": True, "fingerprint": None}]),
        }
    )
    _, _, verdicts = run_reproduction(
        runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
        classify=classify_reproduction,
    )
    assert verdicts["s"] is Outcome.FIXED
    assert all_fixed(verdicts)


def test_diverged_when_new_failure() -> None:
    runner = FakeRunner(
        {
            "main": _run([{"name": "s", "passed": False, "fingerprint": "fp1"}]),
            "feature": _run([{"name": "s", "passed": False, "fingerprint": "fp2"}]),
        }
    )
    _, _, verdicts = run_reproduction(
        runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
        classify=classify_reproduction,
    )
    assert verdicts["s"] is Outcome.DIVERGED
    assert not all_fixed(verdicts)


def test_frozen_trace_is_passed_through() -> None:
    same = _run([{"name": "s", "passed": True}])
    runner = FakeRunner({"main": same, "feature": same})
    run_reproduction(
        runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
        classify=classify_reproduction, frozen_trace="base.jsonl", trace_dest="tests/t.jsonl",
    )
    assert runner.calls[0][2] == "base.jsonl"
    assert runner.calls[0][3] == "tests/t.jsonl"


def test_missing_results_raises() -> None:
    runner = FakeRunner({"main": None, "feature": _run([{"name": "s", "passed": True}])})
    with pytest.raises(RuntimeError):
        run_reproduction(
            runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
            classify=classify_reproduction,
        )


def test_env_file_is_passed_through() -> None:
    same = _run([{"name": "s", "passed": True}])
    runner = FakeRunner({"main": same, "feature": same})
    run_reproduction(
        runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
        classify=classify_reproduction, env_file="prod.env", env_dest="config/.env",
    )
    assert runner.calls[0][4] == "prod.env"
    assert runner.calls[0][5] == "config/.env"


def test_evaluate_changed_prompts_is_passed_to_both_refs() -> None:
    same = _run([{"name": "s", "passed": True}])
    runner = FakeRunner({"main": same, "feature": same})
    run_reproduction(
        runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
        classify=classify_reproduction, evaluate_changed_prompts=True,
    )
    assert runner.evaluate_flags == [True, True]


def test_install_choice_is_passed_to_both_refs() -> None:
    same = _run([{"name": "s", "passed": True}])
    for choice in (None, True, False):
        runner = FakeRunner({"main": same, "feature": same})
        run_reproduction(
            runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
            classify=classify_reproduction, install=choice,
        )
        assert runner.install_flags == [choice, choice]


def test_missing_results_error_shows_full_stderr() -> None:
    # The real cause (here at the end of a long stderr) must be shown, not cut at 200.
    class _R:
        def __init__(self, results: Any, stderr: str = "") -> None:
            self.results = results
            self.stderr = stderr

    class Runner:
        def reproduce(self, ref: str, collection_path: str, **_: Any) -> Any:
            if ref == "main":
                return _R(None, "pip noise\n" + ("x" * 500) + "\nNo module named pytracer_cli")
            return _R(_run([{"name": "s", "passed": True}]))

    with pytest.raises(RuntimeError) as exc:
        run_reproduction(
            Runner(), collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
            classify=classify_reproduction,
        )
    assert "No module named pytracer_cli" in str(exc.value)


def test_format_verdicts() -> None:
    table = format_verdicts({"a": Outcome.FIXED, "b": Outcome.DIVERGED})
    assert "fixed" in table
    assert "diverged" in table
    assert "SCENARIO" in table


def test_format_verdicts_hints_the_inconclusive_outcomes() -> None:
    table = format_verdicts({"a": Outcome.CANNOT_REPRODUCE, "b": Outcome.CANNOT_JUDGE})
    assert "cannot_reproduce" in table and "--env-file" in table
    assert "cannot_judge" in table and "--evaluate-changed-prompts" in table


def test_format_verdicts_prints_each_reason_instead_of_the_generic_hint() -> None:
    reason = "The branch calls tool 'exchange' with arguments the recording does not have."
    table = format_verdicts({"s": Outcome.CANNOT_JUDGE}, {"s": reason})
    assert f"s: {reason}" in table
    assert "evaluate-changed-prompts" not in table  # the generic prompt hint is not added


class _TimedOutRunner(FakeRunner):
    def reproduce(self, ref: str, collection_path: str, **kwargs: Any) -> _Result:
        if ref == "feature":
            return _Result(None, stderr="agent still talking", timed_out=True)
        return _Result(_run([{"name": "s", "passed": False}]))


def test_a_run_stopped_by_the_time_limit_says_so() -> None:
    runner = _TimedOutRunner({})
    with pytest.raises(RuntimeError) as err:
        run_reproduction(
            runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="feature",
            classify=classify_reproduction,
        )
    message = str(err.value)
    assert "candidate run on 'feature' timed out" in message and "--timeout" in message
    assert "agent still talking" in message


# --- Verdicts that rest on a live run are repeated (--live-repeats) ------------------

class SequenceRunner:
    """Each call for a ref returns that ref's next result, so repeated live runs can
    agree or disagree."""

    def __init__(self, by_ref: dict[str, list[Any]]) -> None:
        self._by_ref = {ref: list(results) for ref, results in by_ref.items()}
        self.calls: list[str] = []

    def reproduce(self, ref: str, collection_path: str, **_: Any) -> _Result:
        self.calls.append(ref)
        queue = self._by_ref[ref]
        return _Result(queue.pop(0) if len(queue) > 1 else queue[0])


FROZEN_BASE = _run([{"name": "s", "passed": False, "fingerprint": "bug", "mode": "full"}])


def _cut(passed: bool, fp: str | None = None) -> dict[str, Any]:
    return _run([{"name": "s", "passed": passed, "fingerprint": fp, "mode": "full",
                  "cut_at": "tool 'lookup'", "unrecorded_calls": ["tool 'lookup'"]}])


def _reproduce(runner: Any, **kwargs: Any) -> tuple[Any, Any, dict[str, Any]]:
    return run_reproduction(
        runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="fix",
        classify=classify_reproduction, cut_point=True, **kwargs,
    )


def test_a_cut_point_verdict_stands_when_every_run_agrees() -> None:
    runner = SequenceRunner({"main": [FROZEN_BASE], "fix": [_cut(True), _cut(True), _cut(True)]})
    _, candidate, verdicts = _reproduce(runner)
    assert verdicts["s"] is Outcome.FIXED
    # The frozen baseline is not rerun; the live candidate runs 3 times in all.
    assert runner.calls == ["main", "fix", "fix", "fix"]
    assert candidate.results["live_repeats"] == {"s": ["fixed", "fixed", "fixed"]}


def test_a_cut_point_verdict_is_withheld_when_runs_disagree() -> None:
    from pytracer_runner import explain_reproduction

    runs = [_cut(True), _cut(False, "other"), _cut(True)]
    base, candidate, verdicts = _reproduce(SequenceRunner({"main": [FROZEN_BASE], "fix": runs}))
    assert verdicts["s"] is Outcome.CANNOT_JUDGE
    reason = explain_reproduction(base.results, candidate.results, verdicts)["s"]
    assert "3 runs disagreed (fixed x2, diverged x1)" in reason


def test_a_live_baseline_is_repeated_with_the_candidate() -> None:
    def partial(passed: bool, fp: str | None) -> dict[str, Any]:
        return _run([{"name": "s", "passed": passed, "fingerprint": fp, "mode": "partial"}])

    runner = SequenceRunner({"main": [partial(False, "bug")], "fix": [partial(False, "bug")]})
    _, _, verdicts = _reproduce(runner)
    assert verdicts["s"] is Outcome.STILL_FAILING
    assert runner.calls.count("main") == 3 and runner.calls.count("fix") == 3


def test_frozen_verdicts_are_never_repeated() -> None:
    frozen_fix = _run([{"name": "s", "passed": True, "fingerprint": None, "mode": "full"}])
    runner = SequenceRunner({"main": [FROZEN_BASE], "fix": [frozen_fix]})
    _, candidate, verdicts = _reproduce(runner)
    assert verdicts["s"] is Outcome.FIXED
    assert runner.calls == ["main", "fix"]
    assert "live_repeats" not in candidate.results


def test_live_repeats_of_one_turns_repeats_off() -> None:
    runner = SequenceRunner({"main": [FROZEN_BASE], "fix": [_cut(True), _cut(False, "other")]})
    _, _, verdicts = _reproduce(runner, live_repeats=1)
    assert verdicts["s"] is Outcome.FIXED
    assert runner.calls == ["main", "fix"]


def test_a_counterfactual_baseline_is_repeated_with_the_candidate() -> None:
    def what_if(passed: bool, fp: str | None) -> dict[str, Any]:
        return _run([{"name": "s", "passed": passed, "fingerprint": fp, "mode": "full",
                      "cut_at": "tool 'search'", "unrecorded_calls": ["llm 'summarize'"],
                      "counterfactual": {"call": "search", "occurrence": 1, "reason": "r"}}])

    runner = SequenceRunner({"main": [what_if(False, "bug")], "fix": [what_if(True, None)]})
    _, _, verdicts = _reproduce(runner)
    assert verdicts["s"] is Outcome.FIXED
    assert runner.calls.count("main") == 3 and runner.calls.count("fix") == 3


def test_a_verdict_from_a_model_call_evaluated_live_is_repeated() -> None:
    # --evaluate-changed-prompts ran the changed model call live: one live run does
    # not decide the verdict, and runs that disagree withhold it.
    def evaluated(passed: bool) -> dict[str, Any]:
        return _run([{"name": "s", "passed": passed, "fingerprint": None, "mode": "full",
                      "evaluated_changed_prompts": True,
                      "unrecorded_calls": ["llm 'agent'"], "live_fallbacks": ["llm 'agent'"]}])

    runner = SequenceRunner({"main": [FROZEN_BASE], "fix": [evaluated(False), evaluated(True), evaluated(True)]})
    _, candidate, verdicts = run_reproduction(
        runner, collection_path="c.yaml", baseline_ref="main", candidate_ref="fix",
        classify=classify_reproduction, evaluate_changed_prompts=True,
    )
    assert runner.calls == ["main", "fix", "fix", "fix"]
    assert verdicts["s"] is Outcome.CANNOT_JUDGE
    assert candidate.results["live_repeats"]["s"][1:] == ["fixed", "fixed"]
