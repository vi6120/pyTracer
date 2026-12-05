"""Why a verdict on an imported recording (`pytracer import`) abstains."""

from __future__ import annotations

from typing import Any

from pytracer_replay import Outcome
from pytracer_runner import classify_reproduction, explain_reproduction

GAP = {"op": "get_weather", "kind": "tool", "reason": "result of tool 'get_weather' not captured"}
LEFT = {"call": "tool 'get_weather'", "kind": "tool", "op": "get_weather", "reason": "not_recorded"}


def _run(**scenario: Any) -> dict[str, Any]:
    return {"collection": "c", "scenarios": [{"name": "s", **scenario}]}


def test_a_gap_in_the_imported_trace_is_the_whole_reason() -> None:
    baseline = _run(passed=False, fingerprint=None, unrecorded_calls=["tool 'get_weather'"],
                    divergences=[LEFT], draft=True, draft_gaps=[GAP])
    candidate = _run(passed=True, fingerprint=None)
    verdicts = classify_reproduction(baseline, candidate)
    assert verdicts == {"s": Outcome.CANNOT_REPRODUCE}
    assert explain_reproduction(baseline, candidate, verdicts)["s"] == (
        "The baseline reached tool 'get_weather', which the imported trace has no data for "
        "(result of tool 'get_weather' not captured), so it could not be served. Capture the "
        "trace with that data, or record the run with pyTracer."
    )


def test_the_branch_reaching_a_gap_cannot_be_judged() -> None:
    baseline = _run(passed=False, fingerprint="fp")
    candidate = _run(passed=False, fingerprint=None, unrecorded_calls=["tool 'get_weather'"],
                     divergences=[LEFT], draft=True, draft_gaps=[GAP])
    verdicts = classify_reproduction(baseline, candidate)
    assert verdicts == {"s": Outcome.CANNOT_JUDGE}
    assert explain_reproduction(baseline, candidate, verdicts)["s"].startswith(
        "The branch reached tool 'get_weather', which the imported trace has no data for"
    )


def test_an_imported_recording_left_elsewhere_names_the_clock() -> None:
    other = {**LEFT, "op": "lookup", "call": "tool 'lookup'"}
    baseline = _run(passed=False, fingerprint="fp")
    candidate = _run(passed=False, fingerprint=None, unrecorded_calls=["tool 'lookup'"],
                     divergences=[other], draft=True, draft_gaps=[GAP])
    reason = explain_reproduction(baseline, candidate, classify_reproduction(baseline, candidate))["s"]
    assert "traces do not record the clock or random draws" in reason
    assert "has no data for" not in reason


def test_a_recording_made_by_pytracer_gets_no_draft_note() -> None:
    baseline = _run(passed=False, fingerprint="fp")
    candidate = _run(passed=False, fingerprint=None, unrecorded_calls=["tool 'get_weather'"],
                     divergences=[LEFT])
    reason = explain_reproduction(baseline, candidate, classify_reproduction(baseline, candidate))["s"]
    assert "imported" not in reason
