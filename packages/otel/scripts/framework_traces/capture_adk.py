"""Capture a Google ADK run (Gemini) as OTLP/JSON: python capture_adk.py OUT."""

import asyncio
import os
import sys

os.environ.setdefault("GOOGLE_API_KEY", "test")
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "false")
import capture_common
import scripted_gemini
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

scripted_gemini.install()


def get_weather(city: str) -> str:
    """Today's weather in a city."""
    return "rainy, 14C"


agent = Agent(name="weather_agent", model="gemini-3-pro", instruction="Be brief.", tools=[get_weather])


async def main() -> str:
    sessions = InMemorySessionService()
    await sessions.create_session(app_name="weather", user_id="u", session_id="s")
    runner = Runner(agent=agent, app_name="weather", session_service=sessions)
    answer = ""
    message = types.Content(role="user", parts=[types.Part(text="Weather in Paris?")])
    async for event in runner.run_async(user_id="u", session_id="s", new_message=message):
        if event.content and event.content.parts and event.content.parts[0].text:
            answer = event.content.parts[0].text
    return answer


print("answer:", asyncio.run(main()))
capture_common.dump(sys.argv[1])
