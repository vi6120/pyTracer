"""An imported trace without the offered tools: a branch that changes them cannot be judged."""

from __future__ import annotations

from typing import Any

from pytracer_replay import Outcome
from pytracer_runner import classify_reproduction, explain_reproduction


def _run(tools: list[str], *, passed: bool, unknown: bool = True) -> dict[str, Any]:
    return {
        "collection": "c",
        "scenarios": [
            {
                "name": "s",
                "passed": passed,
                "fingerprint": None if passed else "fp",
                "draft": True,
                "draft_tools_unknown": unknown,
                "offered_tools": [{"tools": tools, "tool_choice": None}],
            }
        ],
    }


def test_a_branch_offering_other_tools_cannot_be_judged() -> None:
    baseline, candidate = _run(["get_weather"], passed=False), _run(["get_forecast", "get_weather"], passed=True)
    verdicts = classify_reproduction(baseline, candidate)
    assert verdicts == {"s": Outcome.CANNOT_JUDGE}
    assert explain_reproduction(baseline, candidate, verdicts)["s"].startswith(
        "The branch offers the model other tools than the baseline (get_weather on the baseline, "
        "get_forecast, get_weather on the branch)"
    )


def test_the_same_tools_are_judged_as_usual() -> None:
    baseline, candidate = _run(["get_weather"], passed=False), _run(["get_weather"], passed=True)
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.FIXED}


def test_a_trace_that_recorded_the_tools_needs_no_comparison() -> None:
    # Its keys hold the tools, so a change already misses the recording.
    baseline = _run(["get_weather"], passed=False, unknown=False)
    candidate = _run(["get_forecast"], passed=True, unknown=False)
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.FIXED}
