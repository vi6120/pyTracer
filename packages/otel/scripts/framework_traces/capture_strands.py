"""Capture a Strands Agents run (OpenAI chat, streamed) as OTLP/JSON: python capture_strands.py OUT."""

import sys

import capture_common
import scripted_openai
from openai import AsyncOpenAI
from strands import Agent, tool
from strands.models.openai import OpenAIModel


@tool
def get_weather(city: str) -> str:
    """Today's weather in a city."""
    return "rainy, 14C"


# Strands closes a client it builds itself after each request, so it is given one.
client = AsyncOpenAI(api_key="test", http_client=scripted_openai.async_client())
model = OpenAIModel(client=client, model_id="gpt-5.2")
agent = Agent(
    model=model, system_prompt="Be brief.", tools=[get_weather], name="weather_agent", callback_handler=None
)
print("answer:", str(agent("Weather in Paris?")).strip())
capture_common.dump(sys.argv[1])
