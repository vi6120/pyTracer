"""Each framework replayed through the model hooks and the tool seams.

From its own imported trace, and from a run pyTracer recorded itself: every model
call and every tool call must be served (the model client refuses requests, and the
tool counts its live runs), so the run stays on its recording.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from framework_models import ANSWER, gemini, openai_client
from pytracer_otel import import_file, instrument_framework_tools, instrument_model_clients
from pytracer_replay import MockSet, ReplayEngine, ReplayMode
from pytracer_sdk import Span

FIXTURES = Path(__file__).parent / "fixtures"


def _run(mode: ReplayMode, spans: list[Span], run: Any) -> Any:
    with instrument_model_clients(), instrument_framework_tools():
        result = ReplayEngine(mode, sandbox=False).replay(run, MockSet.from_trace(spans))
    assert result.error_message is None, result.error_message
    return result


def _check(fixture: str, build: Any) -> None:
    """Replay ``build(live=False)`` from the imported trace, then record ``build(live=True)``
    and replay that recording; neither replay may run the model or the tool."""
    runs: list[str] = []
    imported = _run(ReplayMode.FULL, import_file(FIXTURES / fixture).spans, build(live=False, ran=runs))
    assert imported.return_value == ANSWER
    assert [s.kind.value for s in imported.spans if s.kind.value in ("llm", "tool")] == ["llm", "tool", "llm"]
    assert imported.unrecorded_calls == [] and runs == []

    recorded = _run(ReplayMode.LIVE, [], build(live=True, ran=runs))
    assert recorded.return_value == ANSWER and runs == ["Paris"]
    stored = [Span.from_json(s.to_json()) for s in recorded.spans]
    replayed = _run(ReplayMode.FULL, stored, build(live=False, ran=runs))
    assert replayed.return_value == ANSWER and replayed.unrecorded_calls == [] and runs == ["Paris"]


def test_pydantic_ai() -> None:
    pytest.importorskip("pydantic_ai")
    from pydantic_ai import Agent
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    def build(*, live: bool, ran: list[str]) -> Any:
        model = OpenAIChatModel("gpt-5.2", provider=OpenAIProvider(openai_client=openai_client(live=live)))
        agent = Agent(model, instructions="Be brief.", name="weather_agent")

        @agent.tool_plain
        def get_weather(city: str) -> str:
            """Today's weather in a city."""
            ran.append(city)
            return "rainy, 14C"

        return lambda: agent.run_sync("Weather in Paris?").output

    _check("pydantic_ai.json", build)


@pytest.mark.parametrize("fixture", ["strands.json", "strands_events.json"])
def test_strands(fixture: str) -> None:
    pytest.importorskip("strands")
    from strands import Agent, tool
    from strands.models.openai import OpenAIModel

    def build(*, live: bool, ran: list[str]) -> Any:
        @tool
        def get_weather(city: str) -> str:
            """Today's weather in a city."""
            ran.append(city)
            return "rainy, 14C"

        model = OpenAIModel(client=openai_client(live=live), model_id="gpt-5.2")
        agent = Agent(
            model=model,
            system_prompt="Be brief.",
            tools=[get_weather],
            name="weather_agent",
            callback_handler=None,
        )
        return lambda: str(agent("Weather in Paris?")).strip()

    _check(fixture, build)


def test_adk(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("google.adk")
    from google.adk.agents import Agent
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    monkeypatch.setenv("GOOGLE_API_KEY", "test")
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")

    def build(*, live: bool, ran: list[str]) -> Any:
        gemini(monkeypatch, live=live)

        def get_weather(city: str) -> str:
            """Today's weather in a city."""
            ran.append(city)
            return "rainy, 14C"

        agent = Agent(
            name="weather_agent", model="gemini-3-pro", instruction="Be brief.", tools=[get_weather]
        )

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

        return lambda: asyncio.run(run())

    _check("adk.json", build)


AGENT_MODULE = '''
import httpx
from openai import AsyncOpenAI
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

RAN = []


def _refuse(request):
    raise RuntimeError("the model was called live")


def run(question):
    client = AsyncOpenAI(api_key="test", http_client=httpx.AsyncClient(transport=httpx.MockTransport(_refuse)))
    agent = Agent(OpenAIChatModel("gpt-5.2", provider=OpenAIProvider(openai_client=client)),
                  instructions="Be brief.", name="weather_agent")

    @agent.tool_plain
    def get_weather(city: str) -> str:
        """Today's weather in a city."""
        RAN.append(city)
        return "rainy, 14C"

    return agent.run_sync(question).output
'''


def test_pydantic_ai_through_pytracer_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``pytracer import`` then ``pytracer run``, at its defaults (strict, sandboxed):
    the run stays on the imported recording, tools included."""
    pytest.importorskip("pydantic_ai")
    pytest.importorskip("pytracer_cli")
    import importlib
    import json
    import shutil

    import yaml
    from pytracer_cli.report import to_json
    from pytracer_cli.runner import run_path
    from typer.testing import CliRunner

    from pytracer_cli.main import app

    shutil.copy(FIXTURES / "pydantic_ai.json", tmp_path / "trace.json")
    assert CliRunner().invoke(app, ["import", str(tmp_path / "trace.json")]).exit_code == 0
    (tmp_path / "weather_pydantic_agent.py").write_text(AGENT_MODULE)
    collection = tmp_path / "collection.yaml"
    collection.write_text(
        yaml.safe_dump(
            {
                "name": "weather",
                "scenarios": [
                    {
                        "name": "weather",
                        "agent": "weather_pydantic_agent:run",
                        "trace": "trace.recording.jsonl",
                        "entry": {"question": "Weather in Paris?"},
                        "assertions": [{"type": "contains", "needle": "Rainy"}],
                    }
                ],
            }
        )
    )
    monkeypatch.chdir(tmp_path)
    result = run_path(collection)
    scenario = json.loads(json.dumps(to_json(result)))["scenarios"][0]
    assert scenario["passed"], scenario
    assert scenario["unrecorded_calls"] == [] and scenario["divergences"] == []
    assert importlib.import_module("weather_pydantic_agent").RAN == []  # the tool was served, not run


def test_an_unknown_framework_is_named() -> None:
    with pytest.raises(
        ValueError, match="no tool seam for crewai; there are seams for pydantic_ai, strands, adk"
    ):
        instrument_framework_tools(["crewai"])
