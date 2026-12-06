"""Real traces from Pydantic AI, Strands and Google ADK, imported (see scripts/framework_traces)."""

from __future__ import annotations

from pathlib import Path

from pytracer_otel import import_file

FIXTURES = Path(__file__).parent / "fixtures"
SYSTEM = {"role": "system", "parts": [{"type": "text", "content": "Be brief."}]}
ASK = {"role": "user", "parts": [{"type": "text", "content": "Weather in Paris?"}]}
CALL = {
    "role": "assistant",
    "parts": [{"type": "tool_call", "name": "get_weather", "arguments": {"city": "Paris"}}],
}
NOT_RECORDED = ["tool_choice", "stop", "output_format"]


def _calls(name: str) -> tuple[list, list]:
    spans = import_file(FIXTURES / name).spans
    return [s for s in spans if s.kind.value == "llm"], [s for s in spans if s.kind.value == "tool"]


def test_pydantic_ai() -> None:
    models, tools = _calls("pydantic_ai.json")
    first, second = models
    assert first.input == {"model": "gpt-5.2", "messages": [SYSTEM, ASK], "tools": ["get_weather"]}
    # Pydantic AI names a tool result "result" where the conventions say "response".
    result = {"role": "tool", "parts": [{"type": "tool_call_response", "response": "rainy, 14C"}]}
    assert second.input["messages"] == [SYSTEM, ASK, CALL, result]
    assert second.output["messages"][0]["parts"] == [{"type": "text", "content": "Rainy, 14C in Paris."}]
    assert (tools[0].tool_name, tools[0].input, tools[0].output) == (
        "get_weather",
        {"city": "Paris"},
        "rainy, 14C",
    )
    assert first.attributes["pytracer.draft.unrecorded"] == NOT_RECORDED


def test_strands() -> None:
    models, tools = _calls("strands.json")
    first, second = models
    # Strands puts the content on gen_ai.client.inference.operation.details events, the
    # tools on the agent span (gen_ai.agent.tools), and a tool result as text blocks.
    assert first.input == {"model": "gpt-5.2", "messages": [SYSTEM, ASK], "tools": ["get_weather"]}
    result = {"role": "tool", "parts": [{"type": "tool_call_response", "response": "rainy, 14C"}]}
    assert second.input["messages"] == [SYSTEM, ASK, CALL, result]
    assert tools[0].output == [{"text": "rainy, 14C"}]
    assert first.attributes["pytracer.draft.unrecorded"] == NOT_RECORDED


def test_strands_default_telemetry_imports_the_same() -> None:
    """Without the latest-conventions opt-in, Strands puts content on older-style
    events (gen_ai.user.message, gen_ai.tool.message, gen_ai.choice); it imports to
    exactly the same keys and tool results."""

    def keyed(name: str) -> list:
        return [
            (s.kind.value, s.input, s.output if s.kind.value == "tool" else None)
            for s in import_file(FIXTURES / name).spans
        ]

    assert keyed("strands_events.json") == keyed("strands.json")
    assert [g for g in import_file(FIXTURES / "strands_events.json").gaps if g.span_id] == []


def test_one_conversation_keys_alike_from_both_openai_frameworks() -> None:
    assert _calls("pydantic_ai.json")[0][0].input == _calls("strands.json")[0][0].input


def test_adk() -> None:
    models, tools = _calls("adk.json")
    first, second = models
    system = first.input["messages"][0]
    assert system["role"] == "system" and system["parts"][0]["content"].startswith("Be brief.")
    assert first.input["messages"][1] == ASK and first.input["tools"] == ["get_weather"]
    assert first.name == "chat gemini-3-pro"
    # ADK hands a function's result to the model as {"result": ...}.
    assert second.input["messages"][-1] == {
        "role": "tool",
        "parts": [{"type": "tool_call_response", "response": {"result": "rainy, 14C"}}],
    }
    assert tools[0].input == {"city": "Paris"}


def test_adk_legacy_spans_carry_no_content_and_say_so() -> None:
    draft = import_file(FIXTURES / "adk_legacy.json")
    reasons = {g.reason.split(" (")[0] for g in draft.gaps if g.span_id}
    assert reasons == {
        "model input not captured",
        "model output not captured",
        "arguments of tool 'get_weather' not captured",
        "result of tool 'get_weather' not captured",
    }
    assert draft.replayable == []
