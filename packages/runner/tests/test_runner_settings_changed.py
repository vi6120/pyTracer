"""An imported trace that leaves out model-call settings: a branch that changes them cannot be judged."""

from __future__ import annotations

from typing import Any

from pytracer_replay import Outcome
from pytracer_runner import classify_reproduction, explain_reproduction

DEFAULTS = {"tools": None, "tool_choice": None, "stop": None, "output_format": None}


def _run(*, passed: bool, unrecorded: list[str] | None = None, **settings: Any) -> dict[str, Any]:
    return {
        "collection": "c",
        "scenarios": [
            {
                "name": "s",
                "passed": passed,
                "fingerprint": None if passed else "fp",
                "draft": True,
                "draft_unrecorded": ["tools", "tool_choice", "stop", "output_format"] if unrecorded is None else unrecorded,
                "model_settings": [{**DEFAULTS, **settings}],
            }
        ],
    }


def _reason(baseline: dict[str, Any], candidate: dict[str, Any]) -> str:
    verdicts = classify_reproduction(baseline, candidate)
    assert verdicts == {"s": Outcome.CANNOT_JUDGE}
    return explain_reproduction(baseline, candidate, verdicts)["s"]


def test_a_branch_offering_other_tools_cannot_be_judged() -> None:
    reason = _reason(
        _run(passed=False, tools=["get_weather"]), _run(passed=True, tools=["get_forecast", "get_weather"])
    )
    assert reason.startswith(
        "The branch sends the model other tools offered than the baseline (get_weather on the "
        "baseline, get_forecast, get_weather on the branch)"
    )


def test_a_branch_changing_the_stop_sequences_cannot_be_judged() -> None:
    reason = _reason(_run(passed=False), _run(passed=True, stop=["END"]))
    assert "other stop sequences than the baseline (the default on the baseline, END on the branch)" in reason


def test_a_branch_changing_the_output_format_cannot_be_judged() -> None:
    reason = _reason(_run(passed=False, output_format="a1b2"), _run(passed=True, output_format="c3d4"))
    assert reason.startswith("The branch sends the model another output format than the baseline")
    assert "plain text on the baseline, a structured output" in _reason(
        _run(passed=False), _run(passed=True, output_format="c3d4")
    )


def test_the_same_settings_are_judged_as_usual() -> None:
    same = {"tools": ["get_weather"], "stop": ["END"], "output_format": "a1b2"}
    assert classify_reproduction(_run(passed=False, **same), _run(passed=True, **same)) == {"s": Outcome.FIXED}


def test_a_setting_the_trace_recorded_needs_no_comparison() -> None:
    # It is in the keys, so a change already misses the recording.
    baseline = _run(passed=False, unrecorded=["output_format"], tools=["get_weather"])
    candidate = _run(passed=True, unrecorded=["output_format"], tools=["get_forecast"])
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.FIXED}
