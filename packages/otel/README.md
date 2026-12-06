# pytracer-otel

pyTracer's bridge to OpenTelemetry. It turns traces from other tools into
recordings pyTracer can replay, replays the model and tool calls of frameworks
without a pyTracer adapter, and sends pyTracer's verdicts back to your
observability tool.

```bash
pip install "pytracer-cli[otel]"
pytracer import trace.json        # writes trace.recording.jsonl and lists what it lacks
```

## Import

`pytracer import` reads:

- OpenTelemetry traces under the GenAI semantic conventions, pinned to
  semantic-conventions-genai **v0.1.0** (older spellings are read too), as
  OTLP/JSON or JSON lines;
- OpenInference traces (Arize Phoenix);
- Langfuse exports (the public API's trace or observations JSON).

Tested on real traces from Pydantic AI 2.79, Strands Agents 1.69 and Google ADK
2.16 (`scripts/framework_traces`). A trace records message content only when asked:

| Framework | Setting where the trace is captured |
|---|---|
| Pydantic AI | `Agent.instrument_all(...)`; content is on by default |
| Strands Agents | nothing |
| Google ADK | `OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental` and `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=SPAN_ONLY` |
| Other GenAI instrumentations | `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY` |

An imported recording is a **draft**: every call the trace has no data for is
listed and never served, so a verdict that needs it abstains with the reason.

## Replay

`pytracer run` replays an imported recording through:

- **model-client hooks**, for any framework: OpenAI (chat completions and the
  Responses API, `parse` and the `stream` helpers), Anthropic (`create` and
  `messages.stream`), AWS Bedrock Converse and ConverseStream, and Google Gemini
  `generate_content`, sync and async, streamed or not;
- **tool seams** for Strands, Pydantic AI and Google ADK. Elsewhere, decorate a
  tool with `@pytracer.op`.

A model call is matched on its messages, the tools offered, the tool choice, the
stop sequences and the output format. Settings a trace does not record are
matched without, and `pytracer reproduce` abstains if the branch changes them.

```python
from pytracer_otel import instrument_framework_tools, instrument_model_clients

with instrument_model_clients(), instrument_framework_tools():
    ...  # record or replay a run of your own
```

## Export verdicts

```bash
pip install "pytracer-otel[export]"
export OTEL_EXPORTER_OTLP_ENDPOINT="https://your-backend/otlp"
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer%20..."
pytracer reproduce --branch fix/rain --otlp-export     # or --otlp-out verdicts.json
```

Each verdict is a span with `pytracer.verdict`, the reason, and the GenAI
evaluation attributes. A verdict on an imported trace lands in that trace.
Nothing is sent unless an endpoint is set.

## Limits

The full list is in the [docs](https://pytracer.com/docs.html#otel-limits): recorded
streams are read whole; a forced tool choice never matches an import; Gemini's
automatic function calling is one call; `previous_response_id` turns do not match;
async Bedrock through aiobotocore is not hooked.

The GenAI conventions are still in Development status, so this bridge is pinned to
one version and kept apart from the rest of pyTracer.
