"""Each framework replayed from its own imported trace, through the model hooks.

Every model call must be served from the trace (the client's transport refuses
any request), on an exact key. The tool still runs in the framework: the hooks
cover model calls only, so pytracer run marks it and a verdict abstains.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

import pytest
from pytracer_otel import import_file, instrument_model_clients
from pytracer_replay import MockSet, ReplayEngine, ReplayMode

FIXTURES = Path(__file__).parent / "fixtures"


def _replay(fixture: str, run: Any) -> Any:
    draft = import_file(FIXTURES / fixture)
    with instrument_model_clients():
        result = ReplayEngine(ReplayMode.FULL, strict=False, sandbox=False).replay(
            run, MockSet.from_trace(draft.spans)
        )
    assert result.error_message is None, result.error_message
    served = [s.attributes.get("pytracer.mock_match", "exact") for s in result.spans if s.kind.value == "llm"]
    assert served == ["exact", "exact"] and result.unrecorded_calls == []
    return result.return_value


def _refusing_openai() -> Any:
    import httpx
    from openai import AsyncOpenAI

    def refuse(request: Any) -> Any:
        raise RuntimeError("the model was called live")

    return AsyncOpenAI(api_key="test", http_client=httpx.AsyncClient(transport=httpx.MockTransport(refuse)))


def test_pydantic_ai() -> None:
    pytest.importorskip("pydantic_ai")
    from pydantic_ai import Agent
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    model = OpenAIChatModel("gpt-5.2", provider=OpenAIProvider(openai_client=_refusing_openai()))
    agent = Agent(model, instructions="Be brief.", name="weather_agent")

    @agent.tool_plain
    def get_weather(city: str) -> str:
        """Today's weather in a city."""
        return "rainy, 14C"

    assert (
        _replay("pydantic_ai.json", lambda: agent.run_sync("Weather in Paris?").output)
        == "Rainy, 14C in Paris."
    )


def test_strands() -> None:
    pytest.importorskip("strands")
    from strands import Agent, tool
    from strands.models.openai import OpenAIModel

    @tool
    def get_weather(city: str) -> str:
        """Today's weather in a city."""
        return "rainy, 14C"

    model = OpenAIModel(client=_refusing_openai(), model_id="gpt-5.2")
    agent = Agent(
        model=model,
        system_prompt="Be brief.",
        tools=[get_weather],
        name="weather_agent",
        callback_handler=None,
    )
    assert _replay("strands.json", lambda: str(agent("Weather in Paris?")).strip()) == "Rainy, 14C in Paris."


def test_adk(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("google.adk")
    from google.adk.agents import Agent
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import models, types

    async def refuse(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("the model was called live")

    monkeypatch.setenv("GOOGLE_API_KEY", "test")
    monkeypatch.setattr(models.AsyncModels, "_generate_content", refuse)
    monkeypatch.setattr(models.AsyncModels, "_generate_content_stream", refuse)

    def get_weather(city: str) -> str:
        """Today's weather in a city."""
        return "rainy, 14C"

    agent = Agent(name="weather_agent", model="gemini-3-pro", instruction="Be brief.", tools=[get_weather])

    async def run() -> str:
        sessions = InMemorySessionService()
        await sessions.create_session(app_name="weather", user_id="u", session_id="s")
        runner = Runner(agent=agent, app_name="weather", session_service=sessions)
        answer = ""
        message = types.Content(role="user", parts=[types.Part(text="Weather in Paris?")])
        async for event in runner.run_async(user_id="u", session_id="s", new_message=message):
            if event.content and event.content.parts and event.content.parts[0].text:
                answer = event.content.parts[0].text
        return answer

    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "false")
    assert _replay("adk.json", lambda: asyncio.run(run())) == "Rainy, 14C in Paris."
