"""Test collection schema and loader.

A collection is a diffable YAML/JSON bundle of scenarios. Each scenario names an
agent entrypoint, a recorded trace to mock from, a replay mode, and declarative
assertions. Keeping it data (not code) is what lets collections be versioned,
forked, and shared later by the registry.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pytracer_replay import ReplayMode

# Assertion types expressible declaratively in a file (predicate / llm_judge
# need Python callables and are used programmatically, not from a collection).
DECLARATIVE_ASSERTIONS = frozenset(
    {
        "no_errors",
        "exact_match",
        "contains",
        "semantic_similarity",
        # Structural assertions on the span tree (how the agent got there):
        "route",  # ordered agents visited
        "tools_used",  # tools called
        "step_count",  # number of steps (optionally of one kind)
        # Side effects (judged on the write tool calls, frozen or live):
        "writes",  # which write calls happened, how often, with which arguments
        "no_duplicate_writes",  # no write repeated with the same arguments
        "returns",  # fields of the agent's return value
    }
)


class AssertionSpec(BaseModel):
    """A declarative assertion (type plus the fields that type needs)."""

    model_config = ConfigDict(extra="forbid")

    type: str
    expected: Any = None
    needle: str | None = None
    threshold: float = 0.7
    name: str | None = None
    # Structural assertions: `tools_used` uses `exact`; `step_count` uses `kind`
    # (agent / llm / tool / reasoning / handoff) to count one kind of span.
    exact: bool = False
    kind: str | None = None
    # `no_errors` uses `scope`: "root" (default) judges the run; "any" also fails
    # on a handled error in a child span.
    scope: str = "root"
    # `writes`: `expected` is a list of {tool, times?, args?}; with `only`, a
    # declared write tool (the scenario's `writes`) not listed must not be called.
    only: bool = False
    # `no_duplicate_writes`: the write tools to watch (default: the scenario's `writes`).
    tools: list[str] | None = None


class ReproducesSpec(BaseModel):
    """The failure a scenario captures: the assertions it fails, and those it must still
    pass. ``reproduce`` judges a branch only when the baseline shows exactly this.

    ``how`` pins how a failing assertion fails, by its signature as ``pytracer run``
    reports it (``refund called 0 of 1 with other arguments``, not ``refund called 0
    of 1``): a check can fail for the bug or for another reason, such as a run where
    the model never reached the step the bug is in, and only its signature tells them
    apart.
    """

    model_config = ConfigDict(extra="forbid")

    fails: list[str]
    passes: list[str] = Field(default_factory=list)
    how: dict[str, str] = Field(default_factory=dict)


class CounterfactualSpec(BaseModel):
    """A what-if: one recorded answer edited, and the run from there on live.

    ``call`` names a model or tool op (its tool name, else its op name, as ``live`` and
    ``freeze`` do) and ``occurrence`` which of its calls, counting from 1. ``set``
    changes fields of the recorded answer (a model reply's ``content``, say), keeping
    its type; ``output`` replaces a plain answer outright (a tool's result text). The
    edit comes from the scenario's author, never from a model, and ``reason`` says why
    this answer is worth asking about.
    """

    model_config = ConfigDict(extra="forbid")

    call: str
    occurrence: int = Field(default=1, ge=1)
    set: dict[str, Any] | None = None
    output: Any = None
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def _one_edit(self) -> CounterfactualSpec:
        if (self.set is None) == (self.output is None):
            raise ValueError("a counterfactual needs exactly one of 'set' or 'output'")
        return self


def assertion_name(spec: AssertionSpec) -> str:
    """The name an assertion reports under: its ``name``, else its type."""
    return spec.name or spec.type


class ScenarioSpec(BaseModel):
    """One test scenario: which agent to run, against which trace, and how to judge it."""

    model_config = ConfigDict(extra="forbid")

    name: str
    agent: str  # "module:callable"
    entry: dict[str, Any] = Field(default_factory=dict)
    trace: str  # path to a JSONL span recording, relative to the collection file
    mode: ReplayMode = ReplayMode.FULL
    # Fall back to fuzzy mock matching when an exact input misses (for agents
    # whose op inputs drift slightly between capture and replay).
    fuzzy: bool = False
    # Replay safety. ``strict`` fails a scenario on an unrecorded call instead of
    # silently running it live; ``sandbox`` blocks outbound network during replay.
    # ``None`` means use the mode default: both on in ``full`` mode (so a full
    # replay really touches no live services), off in ``partial`` / ``live``.
    strict: bool | None = None
    sandbox: bool | None = None
    # Selective freeze: `live` names ops to run live (freezing the rest of the run),
    # `freeze` names ops to serve from the recording (running the rest per mode).
    # Ops are matched by identifier (tool name, else op/agent name). Use `live` to
    # freeze a whole run except the one step under test.
    live: list[str] = Field(default_factory=list)
    freeze: list[str] = Field(default_factory=list)
    # Tools that mutate external state (by identifier). A live call to one is
    # logged as a write, so a repeat is flagged non-idempotent; other live tool
    # calls are logged as unclassified, so read-only tools are not falsely flagged.
    writes: list[str] = Field(default_factory=list)
    # Nondeterminism controls, for an agent that reads the clock or generates ids
    # or random numbers directly (not only through mocked ops). ``freeze_time``
    # pins ``time.*`` and ``datetime.now`` to that unix instant; ``seed`` seeds
    # ``random`` and ``uuid.uuid4``, so the run reproduces beyond the recording.
    freeze_time: float | None = None
    seed: int | None = None
    # Run a frozen model op live when its input changed (a prompt edit) instead of
    # failing, so the change is actually evaluated. Makes a live model call.
    evaluate_changed_prompts: bool = False
    # Opt-in: cut-point replay. Serve the recording up to the first call that
    # misses it, then run that call and everything after it live (tools too), so a
    # fix that changes the calls can still be judged, from a live run.
    cut_point: bool = False
    assertions: list[AssertionSpec] = Field(default_factory=list)
    # The failure this scenario captures, by assertion name: ``fails`` must fail and
    # ``passes`` must pass on the baseline, or ``reproduce`` gives no verdict, since
    # its recording does not show the bug (say, a run that failed before reaching it).
    reproduces: ReproducesSpec | None = None
    # Opt-in what-if: serve one recorded answer edited, then run every later call
    # live (cut-point replay from that point), so the code under test reacts to an
    # answer the recording never had. A branch is judged on that live run.
    counterfactual: CounterfactualSpec | None = None

    @model_validator(mode="after")
    def _check_reproduces(self) -> ScenarioSpec:
        if self.reproduces is None:
            return self
        names = {assertion_name(a) for a in self.assertions}
        listed = [*self.reproduces.fails, *self.reproduces.passes]
        unknown = sorted(set(listed) - names)
        if not self.reproduces.fails:
            raise ValueError(f"scenario {self.name!r}: 'reproduces.fails' needs at least one assertion")
        if unknown:
            raise ValueError(
                f"scenario {self.name!r}: 'reproduces' names assertions it does not have: {unknown} "
                f"(its assertions: {sorted(names)})"
            )
        both = sorted(set(self.reproduces.fails) & set(self.reproduces.passes))
        if both:
            raise ValueError(f"scenario {self.name!r}: {both} cannot both fail and pass in 'reproduces'")
        loose = sorted(set(self.reproduces.how) - set(self.reproduces.fails))
        if loose:
            raise ValueError(
                f"scenario {self.name!r}: 'reproduces.how' pins {loose}, which 'reproduces.fails' "
                "does not list (only a failing assertion has a way to fail)"
            )
        return self


class Collection(BaseModel):
    """A named bundle of scenarios, the unit the CLI runs and the registry versions."""

    model_config = ConfigDict(extra="forbid")

    name: str
    scenarios: list[ScenarioSpec]


def load_collection(path: str | Path) -> tuple[Collection, Path]:
    """Load and validate a collection file. Returns (collection, base_dir).

    ``base_dir`` is the collection file's directory, used to resolve the
    relative ``trace`` paths inside each scenario. YAML and JSON are both
    accepted (JSON is a subset of YAML).
    """
    file_path = Path(path).resolve()
    raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        # ValueError (not TypeError) so the CLI's config-error handler catches it
        # alongside pydantic's ValidationError.
        raise ValueError(f"collection must be a mapping, got {type(raw).__name__}")  # noqa: TRY004
    return Collection.model_validate(raw), file_path.parent
