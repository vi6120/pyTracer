"""A scripted Gemini model at google-genai's own request method: a get_weather call, then the answer."""

from __future__ import annotations

from typing import Any

from google.genai import models, types


def _answer(contents: Any) -> types.GenerateContentResponse:
    asked = any(
        getattr(p, "function_response", None) is not None
        for c in contents or []
        for p in (getattr(c, "parts", None) or [])
    )
    if asked:
        parts = [{"text": "Rainy, 14C in Paris."}]
    else:
        parts = [{"function_call": {"id": "adk-call-7", "name": "get_weather", "args": {"city": "Paris"}}}]
    return types.GenerateContentResponse.model_validate(
        {
            "candidates": [
                {"index": 0, "content": {"role": "model", "parts": parts}, "finish_reason": "STOP"}
            ],
            "usage_metadata": {
                "prompt_token_count": 20,
                "candidates_token_count": 5,
                "total_token_count": 25,
            },
            "model_version": "gemini-3-pro",
        }
    )


async def _generate_content(self: Any, *, model: str, contents: Any, config: Any = None) -> Any:
    return _answer(contents)


async def _generate_content_stream(self: Any, *, model: str, contents: Any, config: Any = None) -> Any:
    async def one() -> Any:
        yield _answer(contents)

    return one()


def install() -> None:
    models.AsyncModels._generate_content = _generate_content  # type: ignore[method-assign]
    models.AsyncModels._generate_content_stream = _generate_content_stream  # type: ignore[method-assign]
