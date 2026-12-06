"""Scripted models for the framework tests: get_weather("Paris") first, then the answer."""

from __future__ import annotations

import json
from typing import Any

ANSWER = "Rainy, 14C in Paris."


def _openai_message(body: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if any(m.get("role") == "tool" for m in body["messages"]):
        return {"role": "assistant", "content": ANSWER}, "stop"
    call = {
        "id": "call_7",
        "type": "function",
        "function": {"name": "get_weather", "arguments": json.dumps({"city": "Paris"})},
    }
    return {"role": "assistant", "content": None, "tool_calls": [call]}, "tool_calls"


def openai_client(*, live: bool) -> Any:
    """An AsyncOpenAI client: scripted when ``live``, else refusing every request."""
    import httpx
    from openai import AsyncOpenAI

    def handler(request: Any) -> Any:
        if not live:
            raise RuntimeError("the model was called live")
        body = json.loads(request.content)
        message, finish = _openai_message(body)
        base = {"id": "chatcmpl-1", "created": 1, "model": "gpt-5.2"}
        if not body.get("stream"):
            choice = {"index": 0, "finish_reason": finish, "message": message}
            return httpx.Response(200, json={**base, "object": "chat.completion", "choices": [choice]})
        chunk = {**base, "object": "chat.completion.chunk"}
        events = [
            {
                **chunk,
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": message.get("content")},
                        "finish_reason": None,
                    }
                ],
            }
        ]
        for i, call in enumerate(message.get("tool_calls") or []):
            events.append(
                {
                    **chunk,
                    "choices": [
                        {"index": 0, "delta": {"tool_calls": [{"index": i, **call}]}, "finish_reason": None}
                    ],
                }
            )
        events.append({**chunk, "choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
        text = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=text)

    return AsyncOpenAI(api_key="test", http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def gemini(monkeypatch: Any, *, live: bool) -> None:
    """Script (or refuse) google-genai's own request methods, below the model hooks."""
    from google.genai import models, types

    async def generate(self: Any, *, model: str, contents: Any, config: Any = None) -> Any:
        if not live:
            raise RuntimeError("the model was called live")
        asked = any(
            getattr(p, "function_response", None) is not None for c in contents or [] for p in (c.parts or [])
        )
        parts = (
            [{"text": ANSWER}]
            if asked
            else [{"function_call": {"name": "get_weather", "args": {"city": "Paris"}}}]
        )
        return types.GenerateContentResponse.model_validate(
            {
                "candidates": [
                    {"index": 0, "content": {"role": "model", "parts": parts}, "finish_reason": "STOP"}
                ]
            }
        )

    monkeypatch.setattr(models.AsyncModels, "_generate_content", generate)
