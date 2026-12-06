"""Collect a framework's own OpenTelemetry spans and write them as OTLP/JSON."""

from __future__ import annotations

import json
import os

# Ask every instrumentation for message content and the latest GenAI conventions.
os.environ.setdefault("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "true")
os.environ.setdefault("OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT", "SPAN_ONLY")
os.environ.setdefault("OTEL_SEMCONV_STABILITY_OPT_IN", "gen_ai_latest_experimental")

from google.protobuf.json_format import MessageToDict  # noqa: E402
from opentelemetry import trace  # noqa: E402
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans  # noqa: E402
from opentelemetry.sdk.trace import TracerProvider  # noqa: E402
from opentelemetry.sdk.trace.export import SimpleSpanProcessor  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter  # noqa: E402

EXPORTER = InMemorySpanExporter()
PROVIDER = TracerProvider()
PROVIDER.add_span_processor(SimpleSpanProcessor(EXPORTER))
trace.set_tracer_provider(PROVIDER)


def dump(path: str) -> None:
    spans = EXPORTER.get_finished_spans()
    request = MessageToDict(encode_spans(spans))
    with open(path, "w") as fh:
        json.dump(request, fh, indent=1)
    print(f"{len(spans)} spans -> {path}")
    for s in spans:
        keys = sorted(k for k in s.attributes or {} if k.startswith(("gen_ai", "openinference", "llm.")))
        print(" ", s.name, "|", ", ".join(keys)[:260], "| events:", [e.name for e in s.events][:4])
