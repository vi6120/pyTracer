"""The hooks on the OpenAI Responses API, ``parse`` and the ``stream`` helpers."""

from __future__ import annotations

import asyncio
import gc
import json
import warnings
from typing import Any

import pytest
from pydantic import BaseModel
from pytracer_otel import instrument_model_clients, model_call_input, model_call_name
from pytracer_otel.hooks import _openai_request, _responses_request
from pytracer_replay import MockSet, ReplayEngine, ReplayMode
from pytracer_sdk import Span, SpanKind

openai = pytest.importorskip("openai")
anthropic = pytest.importorskip("anthropic")

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
SYSTEM = {"role": "system", "parts": [{"type": "text", "content": "Be brief."}]}
ASK = {"role": "user", "parts": [{"type": "text", "content": "Weather in Paris?"}]}
KEY = model_call_input("m1", [SYSTEM, ASK])


def _answer(*parts: dict[str, Any]) -> dict[str, Any]:
    return {"messages": [{"role": "assistant", "parts": list(parts)}], "model": "m1"}


TOOL_CALL = _answer(
    {"type": "text", "content": "Checking."},
    {"type": "tool_call", "id": "call_7", "name": "get_weather", "arguments": {"city": "Paris"}},
)
JSON_ANSWER = _answer({"type": "text", "content": json.dumps({"city": "Paris", "temp": 14})})


class Forecast(BaseModel):
    city: str
    temp: int


def _imported(output: dict[str, Any]) -> list[Span]:
    return [
        Span(
            trace_id=TRACE,
            span_id="a000000000000001",
            name=model_call_name("m1"),
            kind=SpanKind.LLM,
            input=KEY,
            output=output,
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


def _openai() -> Any:
    return openai.OpenAI(api_key="test")


ASK_CHAT = [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Weather in Paris?"}]
ASK_RESPONSES = dict(model="m1", instructions="Be brief.", input="Weather in Paris?")


# --- OpenAI Responses ---------------------------------------------------------------


def test_responses_create_serves_an_imported_answer() -> None:
    response = _replay(_imported(TOOL_CALL), lambda: _openai().responses.create(**ASK_RESPONSES))
    assert isinstance(response, openai.types.responses.Response)
    assert response.output_text == "Checking."
    call = response.output[1]
    assert (call.type, call.call_id, call.name, json.loads(call.arguments)) == (
        "function_call",
        "call_7",
        "get_weather",
        {"city": "Paris"},
    )


def test_responses_stream_helper_of_an_imported_answer() -> None:
    def run() -> Any:
        with _openai().responses.stream(**ASK_RESPONSES) as stream:
            deltas = [e.delta for e in stream if e.type == "response.output_text.delta"]
            return deltas, stream.get_final_response()

    deltas, final = _replay(_imported(TOOL_CALL), run)
    assert deltas == ["Checking."]
    assert final.output_text == "Checking." and final.output[1].name == "get_weather"


def test_responses_parse_gives_the_structured_output() -> None:
    parsed = _replay(
        _imported(JSON_ANSWER), lambda: _openai().responses.parse(text_format=Forecast, **ASK_RESPONSES)
    )
    assert parsed.output_parsed == Forecast(city="Paris", temp=14)


# --- OpenAI chat completions helpers -------------------------------------------------


def test_chat_parse_gives_the_structured_output() -> None:
    parsed = _replay(
        _imported(JSON_ANSWER),
        lambda: _openai().chat.completions.parse(model="m1", messages=ASK_CHAT, response_format=Forecast),
    )
    assert parsed.choices[0].message.parsed == Forecast(city="Paris", temp=14)


def test_chat_stream_helper_of_an_imported_answer() -> None:
    def run() -> Any:
        with _openai().chat.completions.stream(model="m1", messages=ASK_CHAT) as stream:
            for _ in stream:
                pass
            return stream.get_final_completion()

    final = _replay(_imported(TOOL_CALL), run)
    message = final.choices[0].message
    assert message.content == "Checking." and message.tool_calls[0].function.name == "get_weather"


# --- Anthropic messages.stream ------------------------------------------------------

ANTHROPIC_ASK = dict(
    model="m1",
    max_tokens=100,
    system="Be brief.",
    messages=[{"role": "user", "content": "Weather in Paris?"}],
)


def test_anthropic_stream_helper_of_an_imported_answer() -> None:
    def run() -> Any:
        with anthropic.Anthropic(api_key="test").messages.stream(**ANTHROPIC_ASK) as stream:
            text = "".join(stream.text_stream)
            return text, stream.get_final_message()

    text, final = _replay(_imported(TOOL_CALL), run)
    assert text == "Checking."
    assert final.stop_reason == "tool_use"
    assert (final.content[1].name, final.content[1].input) == ("get_weather", {"city": "Paris"})


def test_anthropic_async_stream_helper_sends_nothing_when_served() -> None:
    async def run() -> Any:
        async with anthropic.AsyncAnthropic(api_key="test").messages.stream(**ANTHROPIC_ASK) as stream:
            return await stream.get_final_message()

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        final = _replay(_imported(TOOL_CALL), lambda: asyncio.run(run()))
        gc.collect()
    assert final.content[0].text == "Checking."
    # The request the helper built up front was closed, not left un-awaited.
    assert not [w for w in caught if "was never awaited" in str(w.message)]


def test_anthropic_stream_helper_records_a_live_stream() -> None:
    httpx2 = pytest.importorskip("httpx2")
    events = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "m1",
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 5, "output_tokens": 0},
            },
        },
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Rainy."}},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 2},
        },
        {"type": "message_stop"},
    ]
    body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)

    def handler(request: Any) -> Any:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=body)

    live = anthropic.Anthropic(
        api_key="test", http_client=httpx2.Client(transport=httpx2.MockTransport(handler))
    )

    def run(client: Any) -> Any:
        with client.messages.stream(**ANTHROPIC_ASK) as stream:
            return stream.get_final_message()

    with instrument_model_clients():
        recorded = ReplayEngine(ReplayMode.LIVE).replay(lambda: run(live), MockSet())
    assert recorded.error_message is None, recorded.error_message
    span = next(s for s in recorded.spans if s.kind is SpanKind.LLM)
    assert (span.name, span.input) == ("chat m1", KEY)
    stored = [Span.from_json(s.to_json()) for s in recorded.spans]

    final = _replay(stored, lambda: run(anthropic.Anthropic(api_key="test")))
    assert final.content[0].text == "Rainy." and final.id == "msg_1"


# --- one key across the two OpenAI APIs ---------------------------------------------


def test_chat_and_responses_requests_key_alike() -> None:
    _, chat = _openai_request(
        {
            "model": "m1",
            "messages": [
                *ASK_CHAT,
                {
                    "role": "assistant",
                    "content": "Checking.",
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'},
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "c1", "content": '{"temp": 14}'},
            ],
        }
    )
    _, responses = _responses_request(
        {
            "model": "m1",
            "instructions": "Be brief.",
            "input": [
                {"role": "user", "content": [{"type": "input_text", "text": "Weather in Paris?"}]},
                {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "opaque"},
                {
                    "type": "message",
                    "role": "assistant",
                    "id": "msg_1",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": "Checking.", "annotations": []}],
                },
                {
                    "type": "function_call",
                    "id": "fc_1",
                    "call_id": "c1",
                    "name": "get_weather",
                    "arguments": '{"city": "Paris"}',
                },
                {
                    "type": "function_call_output",
                    "call_id": "c1",
                    "output": [{"type": "input_text", "text": '{"temp": 14}'}],
                },
            ],
        }
    )
    assert model_call_input("m1", chat) == model_call_input("m1", responses)
