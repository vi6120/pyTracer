"""Send three sample pyTracer verdicts to an OpenTelemetry backend, to check it shows them.

Set the backend in your own shell first (the key never goes on the command line or
into a file), for example for Langfuse Cloud (EU; US is us.cloud.langfuse.com):

    export OTEL_EXPORTER_OTLP_ENDPOINT="https://cloud.langfuse.com/api/public/otel"
    export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Basic%20$(printf '%s' "$LANGFUSE_PUBLIC_KEY:$LANGFUSE_SECRET_KEY" | base64)"
    python send_sample_verdicts.py

It prints the trace id to look up: one "pytracer reproduce" span with a fixed, a
still failing and an abstained verdict under it.
"""

from __future__ import annotations

from pytracer_otel.export import send, verdict_spans

spans = verdict_spans(
    collection="weather (sample)",
    baseline_ref="main",
    candidate_ref="fix/rain",
    verdicts={"rainy_paris": "fixed", "sunny_lyon": "still_failing", "storm_nice": "cannot_judge"},
    reasons={
        "storm_nice": "Sample abstention: the branch left its recording at tool 'get_weather', "
        "so its result is not frozen."
    },
    baseline={"scenarios": [{"name": "sunny_lyon", "fingerprint": "sample-fp"}]},
    candidate={"scenarios": [{"name": "sunny_lyon", "fingerprint": "sample-fp"}]},
)
send(spans)
print(f"sent {len(spans)} spans in trace {spans[0].trace_id}")
for span in spans:
    print(f"  {span.name}: {span.attributes.get('pytracer.verdict', '')}")
