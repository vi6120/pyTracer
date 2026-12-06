"""Capture a Pydantic AI run (OpenAI chat) as OTLP/JSON: python capture_pydantic_ai.py OUT."""

import sys
import capture_common
import scripted_openai
from openai import AsyncOpenAI
from pydantic_ai import Agent
from pydantic_ai.models.instrumented import InstrumentationSettings
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

client = AsyncOpenAI(api_key="test", http_client=scripted_openai.async_client())
model = OpenAIChatModel("gpt-5.2", provider=OpenAIProvider(openai_client=client))
Agent.instrument_all(InstrumentationSettings(tracer_provider=capture_common.PROVIDER))
agent = Agent(model, instructions="Be brief.", name="weather_agent")


@agent.tool_plain
def get_weather(city: str) -> str:
    """Today's weather in a city."""
    return "rainy, 14C"


result = agent.run_sync("Weather in Paris?")
print("answer:", result.output)
capture_common.dump(sys.argv[1])
