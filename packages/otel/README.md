# pytracer-otel

Reads traces from other tools into pyTracer as **draft recordings**:

- OpenTelemetry traces that follow the GenAI semantic conventions (pinned to
  semantic-conventions-genai **v0.1.0**; older spellings are read too). This
  covers Strands, Pydantic AI, Google ADK and other frameworks that emit them.
- OpenInference traces (Arize Phoenix).
- Langfuse exports (the public API's trace or observations JSON).

```python
from pathlib import Path
from pytracer_otel import import_file

draft = import_file("trace.json")
for gap in draft.gaps:
    print(gap.span_name, "-", gap.reason)
Path("recording.jsonl").write_text(draft.to_jsonl())
```

A trace made for observability rarely carries everything replay needs. Model
content is captured only when
`OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY` is set, tool results are
often left out, and no trace records the clock or random draws. Each gap is
listed on the span it belongs to (`pytracer.draft.missing`), so a verdict that
would depend on it abstains with the reason instead of guessing.

The conventions are still in Development status, so this bridge is pinned to one
version and kept apart from the rest of pyTracer.
