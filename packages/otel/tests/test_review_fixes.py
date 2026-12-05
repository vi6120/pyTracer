"""Fixes from the S3-11 review: provider-native content, and the offered tools in the key."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pytracer_otel import import_trace, instrument_model_clients, model_call_input, normalize_messages
from pytracer_otel.messages import tool_choice, tool_names
from pytracer_replay import MockSet, ReplayEngine, ReplayMode

openai = pytest.importorskip("openai")

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
START = 1_795_000_000_000_000_000


# --- A2 / S1: a trace that records a provider's own content blocks -------------------


def test_untyped_and_provider_blocks_normalize_without_crashing() -> None:
    bedrock = [
        {"role": "user", "content": [{"text": "Weather in Paris?"}]},
        {
            "role": "assistant",
            "content": [{"toolUse": {"toolUseId": "t", "name": "get_weather", "input": {"city": "Paris"}}}],
        },
        {
            "role": "user",
            "content": [{"toolResult": {"toolUseId": "t", "content": [{"json": {"temp": 14}}]}}],
        },
    ]
    anthropic = [
        {"role": "user", "content": [{"type": "text", "text": "Weather in Paris?"}]},
        {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "u", "name": "get_weather", "input": {"city": "Paris"}}],
        },
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "u", "content": '{"temp": 14}'}]},
    ]
    gemini = [
        {"role": "user", "parts": [{"text": "Weather in Paris?"}]},
        {"role": "model", "parts": [{"function_call": {"name": "get_weather", "args": {"city": "Paris"}}}]},
        {"role": "user", "parts": [{"functionResponse": {"name": "get_weather", "response": {"temp": 14}}}]},
    ]
    keys = [model_call_input("m", normalize_messages(m) or []) for m in (bedrock, anthropic, gemini)]
    assert keys[0] == keys[1] == keys[2]
    assert keys[0]["messages"][2] == {
        "role": "tool",
        "parts": [{"type": "tool_call_response", "response": {"temp": 14}}],
    }


# --- A1: the offered tools in the key -------------------------------------------------


def test_tools_and_choice_read_alike_from_every_provider() -> None:
    names = ["get_weather", "set_alarm"]
    shapes = [
        [{"type": "function", "function": {"name": n}} for n in names],  # OpenAI chat
        [{"type": "function", "name": n} for n in names],  # Responses API, GenAI definitions
        [{"name": n, "input_schema": {}} for n in names],  # Anthropic
        [{"toolSpec": {"name": n}} for n in names],  # Bedrock
        [{"function_declarations": [{"name": n} for n in names]}],  # Gemini
    ]
    assert all(tool_names(list(reversed(shape))) == names for shape in shapes)
    required = ["required", {"type": "any"}, {"any": {}}, {"function_calling_config": {"mode": "ANY"}}]
    assert {tool_choice(c) for c in required} == {"required"}
    named = [
        {"type": "function", "function": {"name": "get_weather"}},
        {"type": "tool", "name": "get_weather"},
        {"tool": {"name": "get_weather"}},
        {"function_calling_config": {"mode": "ANY", "allowed_function_names": ["get_weather"]}},
    ]
    assert {tool_choice(c) for c in named} == {"get_weather"}
    assert {tool_choice(c) for c in ["auto", {"type": "auto"}, {"auto": {}}, None]} == {None}


TOOLS = [{"type": "function", "function": {"name": "get_weather", "parameters": {"type": "object"}}}]
ASK = [{"role": "user", "content": "Weather in Paris?"}]


def _trace(*, definitions: bool) -> dict[str, Any]:
    attrs = {
        "gen_ai.operation.name": "chat",
        "gen_ai.request.model": "m1",
        "gen_ai.input.messages": json.dumps(
            [{"role": "user", "parts": [{"type": "text", "content": "Weather in Paris?"}]}]
        ),
        "gen_ai.output.messages": json.dumps(
            [{"role": "assistant", "parts": [{"type": "text", "content": "Rainy."}]}]
        ),
    }
    if definitions:
        attrs["gen_ai.tool.definitions"] = json.dumps([{"type": "function", "name": "get_weather"}])
    span = {
        "traceId": TRACE,
        "spanId": "a000000000000001",
        "name": "chat m1",
        "startTimeUnixNano": str(START),
        "endTimeUnixNano": str(START + 5),
        "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in attrs.items()],
        "status": {"code": 1},
    }
    return {"resourceSpans": [{"resource": {"attributes": []}, "scopeSpans": [{"spans": [span]}]}]}


def _call(tools: Any) -> Any:
    client = openai.OpenAI(api_key="test")
    kwargs: dict[str, Any] = {"model": "m1", "messages": ASK}
    if tools:
        kwargs["tools"] = tools
    return lambda: client.chat.completions.create(**kwargs)


def _replay(spans: Any, call: Any) -> Any:
    with instrument_model_clients():
        return ReplayEngine(ReplayMode.FULL).replay(call, MockSet.from_trace(spans))


def test_a_branch_offering_other_tools_misses_a_trace_that_recorded_them() -> None:
    spans = import_trace(_trace(definitions=True)).spans
    assert spans[0].input["tools"] == ["get_weather"]
    assert _replay(spans, _call(TOOLS)).return_value.choices[0].message.content == "Rainy."
    other = [{"type": "function", "function": {"name": "get_forecast"}}]
    assert _replay(spans, _call(other)).error_type == "MissingMockError"
    assert _replay(spans, _call(None)).error_type == "MissingMockError"


def test_a_trace_without_tool_definitions_matches_any_tools_and_says_so() -> None:
    draft = import_trace(_trace(definitions=False))
    assert draft.spans[0].attributes["pytracer.draft.tools_unknown"] is True
    assert any("tools offered to the model were not captured" in g.reason for g in draft.gaps)
    result = _replay(draft.spans, _call(TOOLS))
    assert result.return_value.choices[0].message.content == "Rainy."
    # The served call records the tools it offered, for reproduce to compare the refs.
    llm = next(s for s in result.spans if s.kind.value == "llm")
    assert llm.input["tools"] == ["get_weather"] and llm.attributes.get("pytracer.mock_match") == "imported"
