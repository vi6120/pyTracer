"""An agent with no framework and no adapter: a plain loop over the OpenAI client.

Its model calls reach pyTracer only through the model-client hooks; its tool is a
plain function (``agent``) or an ``@op`` (``agent_with_op_tool``).
"""

from __future__ import annotations

import json
from typing import Any

import pytracer_sdk as pytracer
from pytracer_sdk import SpanKind


def get_weather(city: str) -> str:
    return "live answer"  # what the tool says when it runs live


@pytracer.op(kind=SpanKind.TOOL, tool_name="get_weather")
def get_weather_op(city: str) -> str:
    return "live answer"


def _client() -> Any:
    import httpx
    import openai

    def refuse(request: Any) -> Any:
        raise RuntimeError("the model was called live")

    return openai.OpenAI(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(refuse)))


def _loop(city: str, tool: Any) -> str:
    client = _client()
    messages: list[Any] = [{"role": "user", "content": f"Weather in {city}?"}]
    while True:
        reply = client.chat.completions.create(model="m1", messages=messages).choices[0].message
        if not reply.tool_calls:
            return str(reply.content)
        messages.append(reply)
        for call in reply.tool_calls:
            result = tool(**json.loads(call.function.arguments))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})


def agent(city: str) -> str:
    return _loop(city, get_weather)


def agent_with_op_tool(city: str) -> str:
    return _loop(city, get_weather_op)
