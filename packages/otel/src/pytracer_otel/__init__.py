"""pyTracer's bridge to OpenTelemetry: read traces from other tools as draft recordings.

    from pytracer_otel import import_file

    draft = import_file("trace.json")           # OTLP/JSON, JSON lines, or a Langfuse export
    for gap in draft.gaps:                      # what replay needs and the trace lacks
        print(gap.span_name, gap.reason)
    Path("recording.jsonl").write_text(draft.to_jsonl())

Pinned to the OpenTelemetry GenAI semantic conventions v0.1.0; OpenInference and
older GenAI spellings are read too (see :mod:`pytracer_otel.conventions`).
"""

from __future__ import annotations

from .conventions import SEMCONV_VERSION
from .export import VerdictSpan, otlp_json, verdict_spans
from .importer import (
    DRAFT,
    DRAFT_MISSING,
    DRAFT_SOURCE,
    DRAFT_UNRECORDED,
    DraftRecording,
    Gap,
    draft_gaps,
    import_file,
    import_trace,
)
from .hooks import ModelHooks, instrument_model_clients
from .tools import ToolHooks, instrument_framework_tools
from .messages import model_call_input, model_call_name, normalize_messages

__version__ = "0.1.4"

__all__ = [
    "__version__",
    "DRAFT",
    "DRAFT_MISSING",
    "DRAFT_SOURCE",
    "DRAFT_UNRECORDED",
    "SEMCONV_VERSION",
    "VerdictSpan",
    "DraftRecording",
    "Gap",
    "ModelHooks",
    "ToolHooks",
    "draft_gaps",
    "import_file",
    "import_trace",
    "instrument_framework_tools",
    "instrument_model_clients",
    "model_call_input",
    "model_call_name",
    "normalize_messages",
    "otlp_json",
    "verdict_spans",
]
