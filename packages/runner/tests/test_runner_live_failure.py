"""Two failed runs whose model ran live are compared by the assertions that failed,
not by their detail, which holds text the live model wrote."""

from __future__ import annotations

from typing import Any

from pytracer_replay import Outcome
from pytracer_runner import classify_reproduction


def _run(detail: str, signature: str | None = None, check: str = "record", **scenario: Any) -> dict[str, Any]:
    return {
        "collection": "c",
        "scenarios": [
            {
                "name": "s",
                "passed": False,
                "fingerprint": None,
                "assertions": [{"name": check, "passed": False, "detail": detail, "signature": signature}],
                **scenario,
            }
        ],
    }


def test_partial_mode_compares_which_assertions_failed() -> None:
    # B6's nofix in the v2.1 benchmark: the same check failed, worded differently by
    # the live model each run, and was read as a different failure.
    baseline = _run("record lists refund for #W1, exchange for #W2", mode="partial")
    candidate = _run("record lists the refund (#W1) and the exchange (#W2)", mode="partial")
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.STILL_FAILING}


CUT = {"cut_at": "tool 'refund'", "unrecorded_calls": ["tool 'refund'"]}


def test_a_live_write_failing_the_same_way_is_the_same_failure() -> None:
    # The same write made with other arguments, the arguments a live model chose.
    baseline = _run("refund(['a', 'b']) called 0 of 1 (1 with other arguments: ['a'])", "refund called 0 of 1 with other arguments", "writes")
    candidate = _run("refund(['a', 'b']) called 0 of 1 (1 with other arguments: ['b'])", "refund called 0 of 1 with other arguments", "writes", **CUT)
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.STILL_FAILING}


def test_a_live_write_failing_another_way_diverged() -> None:
    # Made twice where the baseline never made it: a different failure, live or not.
    baseline = _run("refund called 0 times, expected 1", "refund called 0 of 1", "writes")
    candidate = _run("refund called 2 times, expected 1", "refund called 2 of 1", "writes", **CUT)
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.DIVERGED}


def test_frozen_runs_still_compare_the_detail() -> None:
    # With the model frozen, a different detail is a different failure.
    baseline, candidate = _run("refund made twice"), _run("refund never made")
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.DIVERGED}


def test_a_different_assertion_failing_is_still_a_different_failure() -> None:
    baseline = _run("x", mode="partial")
    candidate = _run("x", mode="partial")
    candidate["scenarios"][0]["assertions"] = [{"name": "writes", "passed": False, "detail": "x", "signature": None}]
    assert classify_reproduction(baseline, candidate) == {"s": Outcome.DIVERGED}
