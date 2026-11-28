"""Failure fingerprint: branch-independent, discriminates distinct failures."""

from __future__ import annotations

from pytracer_sdk import SpanKind, SpanStatus
from replay_helpers import failing_result, passing_result, span

from pytracer_replay import failure_fingerprint, fingerprint


def test_no_failure_has_no_fingerprint() -> None:
    assert fingerprint(passing_result(["a", "b"])) is None
    assert failure_fingerprint([span("a"), span("b")]) is None


def test_same_failure_across_branches_matches() -> None:
    # Same call sequence + error type, but different ids/timestamps (i.e. branches).
    a = failing_result(["fetch", "parse"], "KeyError")
    b = failing_result(["fetch", "parse"], "KeyError")
    fp_a = fingerprint(a)
    fp_b = fingerprint(b)
    assert fp_a is not None
    assert fp_a == fp_b  # deduped to one issue


def test_different_error_type_differs() -> None:
    a = fingerprint(failing_result(["fetch", "parse"], "KeyError"))
    b = fingerprint(failing_result(["fetch", "parse"], "ValueError"))
    assert a != b


def test_different_call_sequence_differs() -> None:
    a = fingerprint(failing_result(["fetch", "parse"], "KeyError"))
    b = fingerprint(failing_result(["fetch", "validate", "parse"], "KeyError"))
    assert a != b


def test_agent_level_error_without_span_still_fingerprints() -> None:
    fp = failure_fingerprint([span("a"), span("b")], agent_error_type="TimeoutError")
    assert fp is not None


def test_same_type_but_different_message_differs() -> None:
    # A different bug of the same exception type must not read as "still failing".
    a = fingerprint(failing_result(["fetch", "parse"], "ValueError", "bad field: name"))
    b = fingerprint(failing_result(["fetch", "parse"], "ValueError", "bad field: age"))
    assert a != b


def test_message_volatile_values_are_ignored() -> None:
    # The same failure across runs (volatile numbers/ids differ) still matches.
    a = fingerprint(failing_result(["x"], "ValueError", "timeout after 1234 ms id=0xABCDEF01"))
    b = fingerprint(failing_result(["x"], "ValueError", "timeout after 5678 ms id=0x12345678"))
    assert a == b


def test_innermost_error_decides_the_fingerprint() -> None:
    # Two runs whose deepest failure differs (different op / type) must differ,
    # even though an outer agent span also errors in both.
    a = failure_fingerprint(
        [
            span("agent", kind=SpanKind.AGENT, status=SpanStatus.ERROR, error_type="RuntimeError", t=0),
            span("search", tool="search", status=SpanStatus.ERROR, error_type="KeyError", t=1),
        ]
    )
    b = failure_fingerprint(
        [
            span("agent", kind=SpanKind.AGENT, status=SpanStatus.ERROR, error_type="RuntimeError", t=0),
            span("fetch", tool="fetch", status=SpanStatus.ERROR, error_type="KeyError", t=1),
        ]
    )
    assert a is not None and b is not None
    assert a != b  # keyed on the innermost op (search vs fetch), not the shared outer agent


def _under(parent: object, child: object) -> object:
    return child.model_copy(update={"parent_span_id": parent.span_id})  # type: ignore[attr-defined]


def _run_with_a_handled_error(final_error: str, message: str) -> list[object]:
    """An agent whose first lookup fails upstream and is retried, which then raises."""
    agent = span(
        "support", kind=SpanKind.AGENT, status=SpanStatus.ERROR, error_type=final_error,
        error_message=message, t=0,
    )
    return [
        agent,
        _under(agent, span("model", kind=SpanKind.LLM, t=1)),
        _under(agent, span(
            "lookup", tool="lookup", status=SpanStatus.ERROR, error_type="UpstreamError",
            error_message="upstream order service returned 502 Bad Gateway", t=2,
        )),
        _under(agent, span("lookup", tool="lookup", t=3)),  # the retry worked
        _under(agent, span("model", kind=SpanKind.LLM, t=4)),
    ]


def test_a_handled_error_does_not_decide_the_fingerprint() -> None:
    # The run failed with NameError in one branch and ValueError in another; both
    # recovered from the same upstream error first. They failed differently.
    a = failure_fingerprint(_run_with_a_handled_error("NameError", "name 'made' is not defined"))  # type: ignore[arg-type]
    b = failure_fingerprint(_run_with_a_handled_error("ValueError", "not an order id"))  # type: ignore[arg-type]
    assert a is not None and b is not None
    assert a != b


def test_the_same_failure_after_a_handled_error_still_matches() -> None:
    a = failure_fingerprint(_run_with_a_handled_error("ValueError", "not an order id"))  # type: ignore[arg-type]
    b = failure_fingerprint(_run_with_a_handled_error("ValueError", "not an order id"))  # type: ignore[arg-type]
    assert a == b


def test_an_error_that_propagates_is_still_the_origin() -> None:
    # The tool's error ended the agent (it is the agent's last call), so it decides.
    def run(tool: str) -> list[object]:
        agent = span("support", kind=SpanKind.AGENT, status=SpanStatus.ERROR, error_type="RuntimeError", t=0)
        return [
            agent,
            _under(agent, span("model", kind=SpanKind.LLM, t=1)),
            _under(agent, span(tool, tool=tool, status=SpanStatus.ERROR, error_type="KeyError", t=2)),
        ]

    assert failure_fingerprint(run("search")) != failure_fingerprint(run("fetch"))  # type: ignore[arg-type]


def test_only_handled_errors_and_an_agent_error_outside_spans() -> None:
    # A tool error the agent recovered from, then the agent raised outside any span.
    spans = [
        span("lookup", tool="lookup", status=SpanStatus.ERROR, error_type="UpstreamError", t=0),
        span("lookup", tool="lookup", t=1),
    ]
    a = failure_fingerprint(spans, agent_error_type="NameError")
    b = failure_fingerprint(spans, agent_error_type="ValueError")
    assert a is not None and a != b
