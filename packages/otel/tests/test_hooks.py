"""The model-client hooks: record, replay, and serve an imported trace's answers."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from pytracer_otel import instrument_model_clients, model_call_input, model_call_name
from pytracer_otel.hooks import AsyncReplayedStream, ReplayedStream
from pytracer_replay import MockSet, ReplayEngine, ReplayMode
from pytracer_sdk import Span, SpanKind

httpx = pytest.importorskip("httpx")
openai = pytest.importorskip("openai")
anthropic = pytest.importorskip("anthropic")

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
ASK = [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Weather in Paris?"}]
KEY = model_call_input(
    "m1",
    [
        {"role": "system", "parts": [{"type": "text", "content": "Be brief."}]},
        {"role": "user", "parts": [{"type": "text", "content": "Weather in Paris?"}]},
    ],
)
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
    "model": "m1",
}


def _imported(output: dict[str, Any], key: dict[str, Any] = KEY) -> list[Span]:
    """A recording as ``pytracer import`` writes it: one model call in GenAI form."""
    return [
        Span(
            trace_id=TRACE,
            span_id="a000000000000001",
            name=model_call_name("m1"),
            kind=SpanKind.LLM,
            input=key,
            output=output,
            start_time_ns=1,
            attributes={
                "pytracer.draft": True,
                "pytracer.draft.unrecorded": ["tool_choice", "output_format"],
            },
        )
    ]


def _refuse(request: Any) -> Any:
    raise AssertionError(f"a replay must not reach the network: {request.url}")


def _openai(handler: Any = _refuse) -> Any:
    return openai.OpenAI(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def _anthropic() -> Any:
    # Replay serves every call, so the client never sends a request.
    return anthropic.Anthropic(api_key="test")


def _replay(spans: list[Span], call: Any) -> Any:
    with instrument_model_clients():
        result = ReplayEngine(ReplayMode.FULL).replay(call, MockSet.from_trace(spans))
    assert result.error_message is None, result.error_message
    return result.return_value


def test_openai_serves_an_imported_answer_as_a_chat_completion() -> None:
    client = _openai()
    response = _replay(_imported(TOOL_CALL), lambda: client.chat.completions.create(model="m1", messages=ASK))
    assert isinstance(response, openai.types.chat.ChatCompletion)
    choice = response.choices[0]
    assert choice.finish_reason == "tool_calls"
    assert choice.message.content == "Checking."
    call = choice.message.tool_calls[0]
    assert (call.id, call.function.name, json.loads(call.function.arguments)) == (
        "call_7",
        "get_weather",
        {"city": "Paris"},
    )


def test_openai_stream_of_an_imported_answer() -> None:
    client = _openai()
    stream = _replay(
        _imported(TOOL_CALL), lambda: client.chat.completions.create(model="m1", messages=ASK, stream=True)
    )
    assert isinstance(stream, ReplayedStream)
    with stream:
        chunks = list(stream)
    text = "".join(c.choices[0].delta.content or "" for c in chunks)
    calls = [tc for c in chunks for tc in c.choices[0].delta.tool_calls or []]
    assert text == "Checking."
    assert [(tc.function.name, json.loads(tc.function.arguments)) for tc in calls] == [
        ("get_weather", {"city": "Paris"})
    ]
    assert chunks[-1].choices[0].finish_reason == "tool_calls"


def test_anthropic_serves_an_imported_answer_as_a_message() -> None:
    client = _anthropic()
    response = _replay(
        _imported(TOOL_CALL),
        lambda: client.messages.create(
            model="m1",
            max_tokens=100,
            system="Be brief.",
            messages=[{"role": "user", "content": "Weather in Paris?"}],
        ),
    )
    assert isinstance(response, anthropic.types.Message)
    assert response.stop_reason == "tool_use"
    assert response.content[0].text == "Checking."
    assert (response.content[1].name, response.content[1].input) == ("get_weather", {"city": "Paris"})


def test_anthropic_async_stream_of_an_imported_answer() -> None:
    client = anthropic.AsyncAnthropic(api_key="test")

    async def run() -> list[Any]:
        stream = await client.messages.create(
            model="m1",
            max_tokens=100,
            system="Be brief.",
            stream=True,
            messages=[{"role": "user", "content": [{"type": "text", "text": "Weather in Paris?"}]}],
        )
        assert isinstance(stream, AsyncReplayedStream)
        async with stream:
            return [event async for event in stream]

    with instrument_model_clients():
        result = ReplayEngine(ReplayMode.FULL).replay(
            lambda: asyncio.run(run()), MockSet.from_trace(_imported(TOOL_CALL))
        )
    assert result.error_message is None, result.error_message
    events = result.return_value
    assert [e.type for e in events][0] == "message_start" and events[-1].type == "message_stop"
    deltas = [e.delta for e in events if e.type == "content_block_delta"]
    assert deltas[0].text == "Checking." and json.loads(deltas[1].partial_json) == {"city": "Paris"}
    assert [e.delta.stop_reason for e in events if e.type == "message_delta"] == ["tool_use"]


def test_a_conversation_keys_alike_from_openai_and_anthropic() -> None:
    """The same turns, one provider's request shape each: one key, so a call imported
    from a trace matches whichever client the framework uses."""
    from pytracer_otel.hooks import _anthropic_request, _openai_request

    openai_messages = [
        *ASK,
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_1", "content": '{"temp": 14}'},
    ]
    anthropic_messages = [
        {"role": "user", "content": "Weather in Paris?"},
        {
            "role": "assistant",
            "content": [
                {"type": "tool_use", "id": "toolu_9", "name": "get_weather", "input": {"city": "Paris"}}
            ],
        },
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "toolu_9", "content": '{"temp": 14}'}],
        },
    ]
    _, from_openai = _openai_request({"model": "m1", "messages": openai_messages})
    _, from_anthropic = _anthropic_request(
        {"model": "m1", "system": "Be brief.", "messages": anthropic_messages}
    )
    assert model_call_input("m1", from_openai) == model_call_input("m1", from_anthropic)


def test_a_live_call_is_recorded_and_replays_unchanged() -> None:
    body = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": "m1",
        "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Rainy."}}
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
    }
    live = _openai(lambda request: httpx.Response(200, json=body))
    with instrument_model_clients():
        recorded = ReplayEngine(ReplayMode.LIVE).replay(
            lambda: live.chat.completions.create(model="m1", messages=ASK), MockSet()
        )
    span = next(s for s in recorded.spans if s.kind is SpanKind.LLM)
    assert (span.name, span.input, span.token_count) == ("chat m1", KEY, 12)
    stored = [Span.from_json(s.to_json()) for s in recorded.spans]

    client = _openai()
    response = _replay(stored, lambda: client.chat.completions.create(model="m1", messages=ASK))
    assert response.id == "chatcmpl-1" and response.choices[0].message.content == "Rainy."


def test_a_changed_prompt_misses_and_the_hooks_come_off() -> None:
    client = _openai()
    with instrument_model_clients():
        result = ReplayEngine(ReplayMode.FULL).replay(
            lambda: client.chat.completions.create(
                model="m1", messages=[{"role": "user", "content": "Lyon?"}]
            ),
            MockSet.from_trace(_imported(TOOL_CALL)),
        )
    assert result.error_type == "MissingMockError"
    assert result.unrecorded_calls == ["llm 'chat m1'"]
    from openai.resources.chat.completions import Completions

    assert not getattr(Completions.create, "__pytracer_seam__", False)
    with pytest.raises(ValueError, match="no model hook for mistral"):
        instrument_model_clients(["mistral"])
