"""Verdicts exported as OpenTelemetry spans."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from pytracer_otel.export import ExportError, otlp_json, send, verdict_spans
from pytracer_otel.otlp import read_spans

SOURCE = {"trace_id": "4bf92f3577b34da6a3ce929d0e0e4736", "span_id": "a000000000000001"}


def _spans() -> Any:
    baseline = {
        "scenarios": [{"name": "imported", "fingerprint": "fp1"}, {"name": "own", "fingerprint": "fp2"}]
    }
    candidate = {
        "scenarios": [
            {"name": "imported", "fingerprint": None, "source_trace": SOURCE},
            {"name": "own", "fingerprint": "fp2"},
            {"name": "abstained"},
        ],
        "live_repeats": {"own": ["still_failing", "still_failing", "still_failing"]},
    }
    return verdict_spans(
        collection="weather",
        baseline_ref="main",
        candidate_ref="fix/rain",
        verdicts={"imported": "fixed", "own": "still_failing", "abstained": "cannot_judge"},
        reasons={"abstained": "The branch left its recording."},
        baseline=baseline,
        candidate=candidate,
        now_ns=1_795_000_000_000_000_000,
    )


def test_a_verdict_on_an_imported_trace_lands_in_that_trace() -> None:
    run, imported, own, abstained = _spans()
    assert (imported.trace_id, imported.parent_span_id) == (SOURCE["trace_id"], SOURCE["span_id"])
    assert (own.trace_id, own.parent_span_id) == (run.trace_id, run.span_id)
    assert run.attributes["pytracer.verdicts.in_source_traces"] == ["imported"]
    assert run.attributes["pytracer.verdicts.fixed"] == 1


def test_a_verdict_span_carries_the_verdict_and_the_evaluation_conventions() -> None:
    _, imported, own, abstained = _spans()
    assert imported.attributes["gen_ai.evaluation.score.value"] == 1.0 and imported.status == "ok"
    assert own.attributes["pytracer.verdict"] == "still_failing" and own.status == "error"
    assert own.attributes["pytracer.fingerprint.baseline"] == "fp2"
    assert own.attributes["pytracer.live_repeats"] == ["still_failing"] * 3
    # An abstention is not a score, and its reason goes with it.
    assert "gen_ai.evaluation.score.value" not in abstained.attributes and abstained.status == "unset"
    assert abstained.attributes["gen_ai.evaluation.explanation"] == "The branch left its recording."
    assert abstained.events == [
        (
            "gen_ai.evaluation.result",
            {
                "gen_ai.evaluation.name": "pytracer.verdict",
                "gen_ai.evaluation.score.label": "cannot_judge",
                "gen_ai.evaluation.explanation": "The branch left its recording.",
            },
        )
    ]


def test_otlp_json_reads_back() -> None:
    spans = _spans()
    read = read_spans(otlp_json(spans))
    assert {(r.trace_id, r.span_id, r.parent_span_id) for r in read} == {
        (s.trace_id, s.span_id, s.parent_span_id) for s in spans
    }
    own = next(r for r in read if r.name == "pytracer verdict own")
    assert own.attributes["pytracer.live_repeats"] == ["still_failing"] * 3 and own.status == "error"


def test_nothing_is_sent_without_an_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(ExportError, match="set OTEL_EXPORTER_OTLP_ENDPOINT"):
        send(_spans())


def test_send_posts_protobuf_spans_with_the_configured_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("opentelemetry.exporter.otlp.proto.http")
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    received: dict[str, Any] = {}

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - http.server's name
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.update(path=self.path, auth=self.headers.get("authorization"), body=body)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Collector)
    threading.Thread(target=server.handle_request, daemon=True).start()
    monkeypatch.setenv(
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", f"http://127.0.0.1:{server.server_port}/v1/traces"
    )
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_HEADERS", "authorization=Bearer%20test")
    spans = _spans()
    send(spans)
    server.server_close()

    assert received["path"] == "/v1/traces" and received["auth"] == "Bearer test"
    request = ExportTraceServiceRequest.FromString(received["body"])
    sent = [s for rs in request.resource_spans for ss in rs.scope_spans for s in ss.spans]
    assert sorted(s.name for s in sent) == sorted(s.name for s in spans)
    imported = next(s for s in sent if s.name == "pytracer verdict imported")
    assert (
        imported.trace_id.hex() == SOURCE["trace_id"] and imported.parent_span_id.hex() == SOURCE["span_id"]
    )
    assert [e.name for e in imported.events] == ["gen_ai.evaluation.result"]
