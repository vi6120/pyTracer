"""Replay a framework's tool calls: thin seams where Strands, Pydantic AI and ADK run a tool.

The model hooks (:mod:`pytracer_otel.hooks`) serve a framework's model calls, but
the framework runs its tools itself, so without these a tool ran live at replay and
the verdict abstained. Each seam sits where the framework calls a tool, with the
arguments the model gave it by name (as a trace records them), and sends the call
through pyTracer's op path: recorded live, or served at replay.

- **Pydantic AI**: ``AbstractToolset.call_tool`` (function tools and MCP toolsets
  alike; a toolset that wraps another is recorded once, at the outermost call).
- **Strands**: ``AgentTool.stream``. The recorded value is the tool result's
  ``{"status", "content"}``; an imported trace holds the content list Strands
  records, which is served as a successful result.
- **Google ADK**: ``BaseTool.run_async``. ADK hands the model a non-dict result
  as ``{"result": value}``, which is how its trace records it; a served
  ``{"result": value}`` is given back as ``value``, so ADK wraps it again exactly
  as it did live.

A tool call served from a recorded failure is given back the way the framework
reports a failing tool. ``pytracer run`` installs these with the model hooks while
it replays an imported recording; :func:`instrument_framework_tools` installs them
for a run of your own.
"""

from __future__ import annotations

import importlib
import importlib.util
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

from pytracer_sdk import SpanKind
from pytracer_sdk.seam import ClassSeams, acall_through

Make = Callable[[str, Callable[..., Any]], Callable[..., Any]]


def _arguments(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


# --- Pydantic AI -------------------------------------------------------------------


def _pydantic_ai(_attr: str, original: Callable[..., Any]) -> Callable[..., Any]:
    async def call_tool(self: Any, name: str, tool_args: dict[str, Any], ctx: Any, tool: Any) -> Any:
        return await acall_through(
            lambda: original(self, name, tool_args, ctx, tool),
            kind=SpanKind.TOOL,
            name=name,
            tool_name=name,
            input=_arguments(tool_args),
        )

    return call_tool


# --- Strands -----------------------------------------------------------------------


def _strands_result_event(tool_result: dict[str, Any]) -> Any:
    """A Strands tool result event (its module moved between releases)."""
    for module in ("strands.types.events", "strands.types._events"):
        try:
            return importlib.import_module(module).ToolResultEvent(tool_result)
        except (ImportError, AttributeError):
            continue
    raise RuntimeError("this Strands release has no ToolResultEvent")


def _strands(_attr: str, original: Callable[..., Any]) -> Callable[..., Any]:
    async def stream(self: Any, tool_use: Any, invocation_state: Any, **kwargs: Any) -> AsyncIterator[Any]:
        name = str(tool_use.get("name") or getattr(self, "tool_name", "tool"))
        use_id = tool_use.get("toolUseId", "unknown")
        events: list[Any] = []
        ran_live = False

        async def live() -> Any:
            nonlocal ran_live
            ran_live = True
            async for event in original(self, tool_use, invocation_state, **kwargs):
                events.append(event)
            result = getattr(events[-1], "tool_result", None) if events else None
            if not isinstance(result, dict):
                return None
            return {"status": result.get("status", "success"), "content": result.get("content", [])}

        try:
            served = await acall_through(
                live, kind=SpanKind.TOOL, name=name, tool_name=name, input=_arguments(tool_use.get("input"))
            )
        except Exception as exc:  # noqa: BLE001 - a recorded failure is reported as Strands reports one
            if ran_live:
                raise
            yield _strands_result_event(
                {"toolUseId": use_id, "status": "error", "content": [{"text": f"Error: {exc}"}]}
            )
            return
        if ran_live:
            for event in events:
                yield event
            return
        if isinstance(served, dict) and "content" in served:
            status, content = served.get("status", "success"), served["content"]
        else:  # an imported trace records the content alone
            status, content = "success", served if isinstance(served, list) else [{"text": str(served)}]
        yield _strands_result_event({"toolUseId": use_id, "status": status, "content": content})

    return stream


# --- Google ADK --------------------------------------------------------------------


def _adk(_attr: str, original: Callable[..., Any]) -> Callable[..., Any]:
    async def run_async(self: Any, *, args: dict[str, Any], tool_context: Any) -> Any:
        name = str(getattr(self, "name", "tool"))
        served = await acall_through(
            lambda: original(self, args=args, tool_context=tool_context),
            kind=SpanKind.TOOL,
            name=name,
            tool_name=name,
            input=_arguments(args),
        )
        if isinstance(served, dict) and set(served) == {"result"}:
            return served["result"]  # ADK wraps it again, as it did live
        return served

    return run_async


# --- installing them ---------------------------------------------------------------


@dataclass(frozen=True)
class _Seam:
    package: str
    module: str
    cls: str
    method: str
    make: Make


FRAMEWORKS: dict[str, _Seam] = {
    "pydantic_ai": _Seam(
        "pydantic_ai", "pydantic_ai.toolsets.abstract", "AbstractToolset", "call_tool", _pydantic_ai
    ),
    "strands": _Seam("strands", "strands.types.tools", "AgentTool", "stream", _strands),
    "adk": _Seam("google.adk", "google.adk.tools.base_tool", "BaseTool", "run_async", _adk),
}


class ToolHooks:
    """The installed tool seams; :meth:`uninstall` (or leaving the ``with``) removes them."""

    def __init__(self, frameworks: list[str]) -> None:
        self.frameworks: list[str] = []
        wrappers: dict[type, list[tuple[str, Make]]] = {}
        for name in frameworks:
            seam = FRAMEWORKS[name]
            try:
                cls = getattr(importlib.import_module(seam.module), seam.cls)
            except (ImportError, AttributeError):
                continue  # a version of the framework without this class
            wrappers[cls] = [(seam.method, seam.make)]
            self.frameworks.append(name)
        self._seams = ClassSeams(wrappers)
        self._seams.install()

    def uninstall(self) -> None:
        self._seams.uninstall()

    def __enter__(self) -> ToolHooks:
        return self

    def __exit__(self, *exc: object) -> None:
        self.uninstall()


def _installed(package: str) -> bool:
    try:
        return importlib.util.find_spec(package) is not None
    except ModuleNotFoundError:
        return False


def instrument_framework_tools(frameworks: list[str] | None = None) -> ToolHooks:
    """Seam the tool calls of the frameworks that are installed (all of :data:`FRAMEWORKS`
    by default). A framework that is not installed is skipped, never imported."""
    chosen = list(FRAMEWORKS) if frameworks is None else frameworks
    unknown = sorted(set(chosen) - set(FRAMEWORKS))
    if unknown:
        raise ValueError(
            f"no tool seam for {', '.join(unknown)}; there are seams for {', '.join(FRAMEWORKS)}"
        )
    return ToolHooks([f for f in chosen if _installed(FRAMEWORKS[f].package)])
