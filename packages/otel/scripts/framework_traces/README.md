# Framework traces

Real traces from three frameworks pytracer-otel imports, made with a scripted model
so no model is called: a weather agent asks for `get_weather("Paris")`, gets
`"rainy, 14C"` and answers. The tests in `tests/test_framework_traces.py` read the
traces in `tests/fixtures/`; `tests/test_framework_replay.py` replays each framework
from its trace through the model hooks.

| Fixture | Framework | Made with |
|---|---|---|
| `pydantic_ai.json` | Pydantic AI 2.79.0, OpenAI chat | `capture_pydantic_ai.py` |
| `strands.json` | Strands Agents 1.69.0, OpenAI chat (streamed) | `capture_strands.py` |
| `strands_events.json` | Strands Agents 1.69.0, its default telemetry (content on older-style span events) | `capture_strands.py` with `OTEL_SEMCONV_STABILITY_OPT_IN` empty |
| `adk.json` | Google ADK 2.16.0, Gemini | `capture_adk.py` with `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=SPAN_ONLY` |
| `adk_legacy.json` | Google ADK 2.16.0, Gemini | `capture_adk.py` with `OTEL_SEMCONV_STABILITY_OPT_IN` empty: ADK's legacy spans, which carry no content |

To make one again, install the framework beside pytracer-otel and run its script
with the fixture's path, for example:

```bash
python capture_strands.py ../../tests/fixtures/strands.json
```

`capture_common.py` asks every instrumentation for message content and the latest
GenAI conventions, collects the spans in memory and writes them as OTLP/JSON.
