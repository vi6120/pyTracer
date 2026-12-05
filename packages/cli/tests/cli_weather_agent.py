"""A small instrumented agent replayed from an imported OpenTelemetry trace."""

from __future__ import annotations

import pytracer_sdk as pytracer
from pytracer_sdk import SpanKind


@pytracer.op(kind=SpanKind.TOOL, tool_name="get_weather")
def get_weather(city: str) -> str:
    # Stands in for a live call; replay serves the trace's result instead.
    return "live answer"


@pytracer.op(kind=SpanKind.AGENT, agent_name="weather_agent")
def agent(city: str) -> str:
    return f"Forecast: {get_weather(city)}"
