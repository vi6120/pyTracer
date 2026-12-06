"""A scripted OpenAI chat endpoint: first a get_weather tool call, then the answer."""

from __future__ import annotations

import json
from typing import Any

import httpx

REQUESTS: list[dict[str, Any]] = []


def _completion(message: dict[str, Any], finish: str) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-{len(REQUESTS)}",
        "object": "chat.completion",
        "created": 1,
        "model": "gpt-5.2",
        "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25},
    }


def _chunks(message: dict[str, Any], finish: str) -> str:
    base = {
        "id": f"chatcmpl-{len(REQUESTS)}",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "gpt-5.2",
    }
    delta: dict[str, Any] = {"role": "assistant", "content": message.get("content")}
    events = [{**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}]
    for i, call in enumerate(message.get("tool_calls") or []):
        events.append(
            {
                **base,
                "choices": [
                    {"index": 0, "delta": {"tool_calls": [{"index": i, **call}]}, "finish_reason": None}
                ],
            }
        )
    events.append(
        {
            **base,
            "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25},
        }
    )
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"


def handler(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    REQUESTS.append(body)
    if any(m.get("role") == "tool" for m in body["messages"]):
        message, finish = {"role": "assistant", "content": "Rainy, 14C in Paris."}, "stop"
    else:
        call = {
            "id": "call_7",
            "type": "function",
            "function": {"name": "get_weather", "arguments": json.dumps({"city": "Paris"})},
        }
        message, finish = {"role": "assistant", "content": None, "tool_calls": [call]}, "tool_calls"
    if body.get("stream"):
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, text=_chunks(message, finish)
        )
    return httpx.Response(200, json=_completion(message, finish))


def async_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))
