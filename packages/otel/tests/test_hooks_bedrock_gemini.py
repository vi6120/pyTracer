"""The model-client hooks on AWS Bedrock Converse and Google Gemini."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from pytracer_otel import instrument_model_clients, model_call_input, model_call_name
from pytracer_otel.hooks import _bedrock_request, _gemini_request, _openai_request
from pytracer_replay import MockSet, ReplayEngine, ReplayMode
from pytracer_sdk import Span, SpanKind

boto3 = pytest.importorskip("boto3")
genai = pytest.importorskip("google.genai")
from google.genai import types  # noqa: E402

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
SYSTEM = {"role": "system", "parts": [{"type": "text", "content": "Be brief."}]}
ASK = {"role": "user", "parts": [{"type": "text", "content": "Weather in Paris?"}]}
TOOL_CALL = {
    "messages": [
        {
            "role": "assistant",
            "parts": [
                {"type": "text", "content": "Checking."},
                {"type": "tool_call", "id": "call_7", "name": "get_weather", "arguments": {"city": "Paris"}},
            ],
        }
    ],
    "finish_reasons": ["tool_call"],
}


def _imported(model: str) -> list[Span]:
    return [
        Span(
            trace_id=TRACE,
            span_id="a000000000000001",
            name=model_call_name(model),
            kind=SpanKind.LLM,
            input=model_call_input(model, [SYSTEM, ASK]),
            output={**TOOL_CALL, "model": model},
            start_time_ns=1,
            attributes={
                "pytracer.draft": True,
                "pytracer.draft.unrecorded": ["tool_choice", "output_format"],
            },
        )
    ]


def _replay(spans: list[Span], call: Any) -> Any:
    with instrument_model_clients():
        result = ReplayEngine(ReplayMode.FULL).replay(call, MockSet.from_trace(spans))
    assert result.error_message is None, result.error_message
    return result.return_value


# --- Bedrock ----------------------------------------------------------------------

MODEL_ID = "anthropic.claude-opus-5-5"
CONVERSE = {
    "modelId": MODEL_ID,
    "system": [{"text": "Be brief."}],
    "messages": [{"role": "user", "content": [{"text": "Weather in Paris?"}]}],
}


def _bedrock() -> Any:
    return boto3.client(
        "bedrock-runtime", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test"
    )


def test_bedrock_converse_serves_an_imported_answer() -> None:
    client = _bedrock()
    response = _replay(_imported(MODEL_ID), lambda: client.converse(**CONVERSE))
    assert response["stopReason"] == "tool_use"
    text, use = response["output"]["message"]["content"]
    assert text == {"text": "Checking."}
    assert use["toolUse"] == {"toolUseId": "call_7", "name": "get_weather", "input": {"city": "Paris"}}


def test_bedrock_converse_stream_of_an_imported_answer() -> None:
    client = _bedrock()
    response = _replay(_imported(MODEL_ID), lambda: client.converse_stream(**CONVERSE))
    events = list(response["stream"])
    assert next(iter(events[0])) == "messageStart"
    text = "".join(
        e["contentBlockDelta"]["delta"].get("text", "") for e in events if "contentBlockDelta" in e
    )
    tool_input = [
        json.loads(e["contentBlockDelta"]["delta"]["toolUse"]["input"])
        for e in events
        if "toolUse" in e.get("contentBlockDelta", {}).get("delta", {})
    ]
    assert (text, tool_input) == ("Checking.", [{"city": "Paris"}])
    assert [e["messageStop"]["stopReason"] for e in events if "messageStop" in e] == ["tool_use"]


def test_other_aws_calls_pass_through() -> None:
    assert _bedrock_request("_make_api_call", ("ListFoundationModels", {}), {}) is None


# --- Gemini -----------------------------------------------------------------------

CONFIG = types.GenerateContentConfig(system_instruction="Be brief.")


def _gemini() -> Any:
    return genai.Client(api_key="test")


def test_gemini_serves_an_imported_answer() -> None:
    client = _gemini()
    response = _replay(
        _imported("gemini-3-pro"),
        lambda: client.models.generate_content(
            model="gemini-3-pro", contents="Weather in Paris?", config=CONFIG
        ),
    )
    assert isinstance(response, types.GenerateContentResponse)
    assert response.text == "Checking."
    call = response.function_calls[0]
    assert (call.name, call.args) == ("get_weather", {"city": "Paris"})


def test_gemini_async_stream_of_an_imported_answer() -> None:
    client = _gemini()

    async def run() -> list[Any]:
        stream = await client.aio.models.generate_content_stream(
            model="gemini-3-pro", contents=["Weather in Paris?"], config=CONFIG
        )
        return [chunk async for chunk in stream]

    chunks = _replay(_imported("gemini-3-pro"), lambda: asyncio.run(run()))
    assert [c.text for c in chunks] == ["Checking."]
    assert chunks[0].function_calls[0].name == "get_weather"


# --- one key across providers -----------------------------------------------------


def test_a_tool_round_trip_keys_alike_on_every_provider() -> None:
    """The same turns in each provider's request shape give one key, so a model call
    imported from a trace matches whichever client the framework uses."""
    _, from_openai = _openai_request(
        {
            "model": "m",
            "messages": [
                {"role": "system", "content": "Be brief."},
                {"role": "user", "content": "Weather in Paris?"},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "get_weather", "arguments": json.dumps({"city": "Paris"})},
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "call_1", "content": json.dumps({"temp": 14})},
            ],
        }
    )
    _, from_bedrock = _bedrock_request(
        "_make_api_call",
        (
            "Converse",
            {
                "modelId": "m",
                "system": [{"text": "Be brief."}],
                "messages": [
                    {"role": "user", "content": [{"text": "Weather in Paris?"}]},
                    {
                        "role": "assistant",
                        "content": [
                            {
                                "toolUse": {
                                    "toolUseId": "t1",
                                    "name": "get_weather",
                                    "input": {"city": "Paris"},
                                }
                            }
                        ],
                    },
                    {
                        "role": "user",
                        "content": [{"toolResult": {"toolUseId": "t1", "content": [{"json": {"temp": 14}}]}}],
                    },
                ],
            },
        ),
        {},
    ) or (None, [])
    _, from_gemini = _gemini_request(
        "generate_content",
        (),
        {
            "model": "m",
            "config": {"system_instruction": "Be brief."},
            "contents": [
                {"role": "user", "parts": [{"text": "Weather in Paris?"}]},
                {
                    "role": "model",
                    "parts": [{"function_call": {"name": "get_weather", "args": {"city": "Paris"}}}],
                },
                {
                    "role": "user",
                    "parts": [{"function_response": {"name": "get_weather", "response": {"temp": 14}}}],
                },
            ],
        },
    )
    keys = [model_call_input("m", m) for m in (from_openai, from_bedrock, from_gemini)]
    assert keys[0] == keys[1] == keys[2]


# --- recording a live call, then replaying it -------------------------------------


def _record_and_replay(call: Any) -> tuple[Span, Any]:
    with instrument_model_clients():
        live = ReplayEngine(ReplayMode.LIVE).replay(call, MockSet())
    assert live.error_message is None, live.error_message
    stored = [Span.from_json(s.to_json()) for s in live.spans]
    return next(s for s in stored if s.kind is SpanKind.LLM), stored


def test_bedrock_live_call_is_recorded_and_replays() -> None:
    from botocore.stub import Stubber

    answer = {
        "output": {"message": {"role": "assistant", "content": [{"text": "Rainy."}]}},
        "stopReason": "end_turn",
        "usage": {"inputTokens": 10, "outputTokens": 2, "totalTokens": 12},
        "metrics": {"latencyMs": 5},
    }
    client = _bedrock()
    with Stubber(client) as stub:
        stub.add_response("converse", answer, CONVERSE)
        span, stored = _record_and_replay(lambda: client.converse(**CONVERSE))
    assert (span.name, span.input, span.token_count) == (
        f"chat {MODEL_ID}",
        model_call_input(MODEL_ID, [SYSTEM, ASK]),
        12,
    )
    replayed = _replay(stored, lambda: _bedrock().converse(**CONVERSE))
    assert replayed["output"]["message"]["content"] == [{"text": "Rainy."}]


def test_gemini_live_call_is_recorded_and_replays(monkeypatch: pytest.MonkeyPatch) -> None:
    from google.genai import models

    answer = types.GenerateContentResponse.model_validate(
        {
            "candidates": [
                {
                    "index": 0,
                    "content": {"role": "model", "parts": [{"text": "Rainy."}]},
                    "finish_reason": "STOP",
                }
            ],
            "usage_metadata": {"total_token_count": 12},
        }
    )
    # The client's own request method stands in for the network.
    monkeypatch.setattr(models.Models, "_generate_content", lambda self, **kwargs: answer)
    client = _gemini()
    span, stored = _record_and_replay(
        lambda: client.models.generate_content(
            model="gemini-3-pro", contents="Weather in Paris?", config=CONFIG
        )
    )
    assert (span.name, span.token_count) == ("chat gemini-3-pro", 12)
    monkeypatch.undo()
    replayed = _replay(
        stored,
        lambda: _gemini().models.generate_content(
            model="gemini-3-pro", contents="Weather in Paris?", config=CONFIG
        ),
    )
    assert replayed.text == "Rainy."
