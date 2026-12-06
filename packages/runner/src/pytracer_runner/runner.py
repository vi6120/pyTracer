"""Cross-branch runner and reproduction classification.

Ties a :class:`SourceProvider` (checkout a ref) and an :class:`Executor` (run a
command) together: each run happens in its own fresh temp workspace, so refs
never share state. ``reproduce`` runs a collection at a ref with a frozen trace
injected, and ``classify_reproduction`` turns two runs' results into the
fixed / still-failing / diverged verdicts that "try on this branch" reports.
"""

from __future__ import annotations

import json
import shlex
import shutil
import sys
import tempfile
from collections.abc import Mapping
from importlib import metadata as importlib_metadata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pytracer_replay import Outcome

from .executor import ExecResult, Executor
from .source import SourceProvider

_RESULT_ARTIFACT = "pytracer-out.json"


def _cli_install_step(python: str) -> str:
    """Pip step that provisions pytracer-cli, pinned to the running version if known."""
    try:
        version = importlib_metadata.version("pytracer-cli")
    except importlib_metadata.PackageNotFoundError:
        return f"{python} -m pip install -q pytracer-cli"
    return f"{python} -m pip install -q 'pytracer-cli=={version}'"


@dataclass
class ReproduceResult:
    """Result of reproducing a collection at one ref."""

    ref: str
    exit_code: int
    results: dict[str, Any] | None  # parsed `pytracer run --json` output, or None if missing
    stderr: str = ""
    timed_out: bool = False


class CrossBranchRunner:
    """Runs commands against arbitrary refs, each in an isolated workspace."""

    def __init__(self, source: SourceProvider, executor: Executor) -> None:
        self._source = source
        self._executor = executor

    def run_ref(
        self,
        ref: str,
        command: str,
        *,
        artifacts: list[str] | None = None,
        inject: Mapping[str, Path] | None = None,
    ) -> ExecResult:
        """Check out ``ref`` into a fresh workspace, optionally inject files, run.

        ``inject`` maps a repo-relative destination path to a source file copied
        in after checkout - used to freeze the recorded trace/mocks so only the
        agent code varies between refs.
        """
        workdir = Path(tempfile.mkdtemp(prefix="pytracer-xbranch-"))
        try:
            self._source.checkout(ref, workdir)
            for dest_rel, src in (inject or {}).items():
                dest = workdir / dest_rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
            return self._executor.run(workdir, command, artifacts=artifacts or [])
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def reproduce(
        self,
        ref: str,
        collection_path: str,
        *,
        frozen_trace: str | Path | None = None,
        trace_dest: str | None = None,
        env_file: str | Path | None = None,
        env_dest: str = ".env",
        evaluate_changed_prompts: bool = False,
        install: str | bool | None = None,
        provision_cli: bool | None = None,
        cut_point: bool = False,
    ) -> ReproduceResult:
        """Run a collection at ``ref`` with the frozen trace injected.

        The command installs the ref's own dependencies (in its clean workspace),
        then runs the collection emitting JSON results, which are parsed back.
        ``env_file`` carries the run's settings (e.g. a ``.env``) into the clean
        checkout so both refs reach the bug instead of failing on configuration.
        ``provision_cli`` also installs ``pytracer-cli`` into the ref's environment -
        pinned to the running version - so ``python -m pytracer_cli`` works even when
        the project under test does not depend on it. Install output is not silenced,
        so a failure is visible in ``stderr``.

        ``install`` is the install command, ``True`` for ``pip install -e .``, or
        ``False`` to install nothing. By default (``None``) an isolated executor
        (Docker) installs the project and provisions the CLI in its throwaway
        container, while a local one installs nothing and runs with the current
        interpreter: its environment is the caller's own, which already has the
        project's dependencies, and installing there would change it (re-point an
        editable install at a temporary checkout, or downgrade pyTracer to a pin).
        """
        inject: dict[str, Path] = {}
        if frozen_trace is not None and trace_dest is not None:
            inject[trace_dest] = Path(frozen_trace)
        if env_file is not None:
            inject[env_dest] = Path(env_file)
        isolated = getattr(self._executor, "isolated", True)
        # Local runs use this interpreter, not whichever `python` is first on PATH.
        python = "python" if isolated else shlex.quote(sys.executable)
        if install is None:
            install = isolated
        if provision_cli is None:
            provision_cli = isolated
        steps: list[str] = []
        if install is True:
            steps.append(f"{python} -m pip install -e . -q")
        elif install:
            steps.append(install)
        if provision_cli:
            steps.append(_cli_install_step(python))
        # `python -m` works whenever pytracer-cli is importable, even if the
        # project does not put the `pytracer` script on PATH.
        # Quoted: the path is user input and the command runs in a shell, so a space
        # or a ";" in it must stay part of the path.
        run_cmd = (
            f"{python} -m pytracer_cli run {shlex.quote(str(collection_path))} "
            f"--json {_RESULT_ARTIFACT}"
        )
        if evaluate_changed_prompts:
            run_cmd += " --evaluate-changed-prompts"
        if cut_point:
            run_cmd += " --cut-point"
        steps.append(run_cmd)
        command = " && ".join(steps)
        result = self.run_ref(ref, command, artifacts=[_RESULT_ARTIFACT], inject=inject)
        parsed = (
            json.loads(result.artifacts[_RESULT_ARTIFACT])
            if _RESULT_ARTIFACT in result.artifacts
            else None
        )
        return ReproduceResult(
            ref=ref,
            exit_code=result.exit_code,
            results=parsed,
            stderr=result.stderr,
            timed_out=result.timed_out,
        )


def classify_reproduction(
    baseline: Mapping[str, Any], candidate: Mapping[str, Any]
) -> dict[str, Outcome]:
    """Per-scenario cross-branch verdicts from two `pytracer run --json` outputs.

    A verdict is only drawn from runs that stayed on their recordings, the same way
    whether the candidate passed or failed:

    - STILL_FAILING: the candidate fails exactly as the baseline did. The same
      error fingerprint (the same error at the same call, after the same calls) is
      the bug showing again, so it holds even if something else drifted. The same
      assertions failing the same way with no error (say, a write that never
      happened) has many causes, a live call among them, so it counts only when
      both runs stayed on their recordings.
    - CANNOT_REPRODUCE: the baseline left its recordings (a frozen call found no
      recording, or ran live), so it never reproduced the captured failure and
      there is nothing to compare. Also when the scenario names the failure it
      captures (``reproduces``) and the baseline does not show exactly that failure:
      its recording is of another failure, so no verdict about this bug follows.
    - CANNOT_JUDGE: the candidate left its recordings, passing or failing: its
      outcome came from calls that were not frozen, so it says nothing reliable
      about the fix. A model call evaluated live on request
      (``--evaluate-changed-prompts``) does not count as leaving them.
    - FIXED: it passes; DIVERGED: it fails differently.

    With cut-point replay (opt-in, ``--cut-point``) a candidate that left its
    recording ran live from that call onward, so it is judged on that live run:
    FIXED if it passed, STILL_FAILING if it failed the way the baseline did, else
    DIVERGED. The baseline must still reproduce from its recording. Such a verdict
    comes from a live run, and ``explain_reproduction`` says so. If a write was
    served from the recording before the cut, it never ran, so the live run started
    from a state the recording does not describe: that is CANNOT_JUDGE.
    """
    base_by_name = {s["name"]: s for s in baseline.get("scenarios", [])}
    verdicts: dict[str, Outcome] = {}
    for scenario in candidate.get("scenarios", []):
        name = scenario["name"]
        base = base_by_name.get(name)
        if base is not None and base.get("shows_failure") is False:
            verdicts[name] = Outcome.CANNOT_REPRODUCE
            continue
        if base is not None and _settings_changed(base, scenario) is not None:
            # An imported trace that did not record some model-call settings (the
            # tools offered, the stop sequences, the output format): its answers were
            # matched without them, so a branch that changes them gets answers
            # recorded for a setup it no longer has.
            verdicts[name] = Outcome.CANNOT_JUDGE
            continue
        if base is not None and base.get("counterfactual"):
            verdicts[name] = _what_if(base, scenario)
            continue
        if (
            base is not None
            and not base.get("passed")
            and not scenario.get("passed")
            and not _missed(base)
            and not _missed(scenario)
            and _same_failure(scenario, base)
            and (
                scenario.get("fingerprint") is not None
                or not (_left_recording(scenario) or _left_recording(base))
            )
        ):
            verdicts[name] = Outcome.STILL_FAILING
        elif base is not None and _left_recording(base):
            verdicts[name] = Outcome.CANNOT_REPRODUCE
        elif _left_recording(scenario) and scenario.get("cut_at"):
            # Cut-point replay: judged on the live run from the cut onward, unless a
            # frozen write before the cut left the live state unlike the recording's.
            if scenario.get("frozen_writes_before_cut") or _could_not_go_live(scenario):
                verdicts[name] = Outcome.CANNOT_JUDGE
            elif scenario.get("passed"):
                verdicts[name] = Outcome.FIXED
            elif base is not None and not base.get("passed") and _same_failure(scenario, base):
                verdicts[name] = Outcome.STILL_FAILING
            else:
                verdicts[name] = Outcome.DIVERGED
        elif _left_recording(scenario):
            verdicts[name] = Outcome.CANNOT_JUDGE
        elif scenario.get("passed"):
            verdicts[name] = Outcome.FIXED
        else:
            verdicts[name] = Outcome.DIVERGED
    return verdicts


def explain_reproduction(
    baseline: Mapping[str, Any], candidate: Mapping[str, Any], verdicts: Mapping[str, Any]
) -> dict[str, str]:
    """Why each scenario has no verdict, in words a developer can act on.

    For ``cannot_judge`` it names where the candidate first left its recording and
    what kind of change that was; for ``cannot_reproduce``, where the baseline did.
    When the input that changed holds a redacted value, it says redaction may be
    the cause, since the code read the placeholder and not the original.
    Only a changed model input gets the ``--evaluate-changed-prompts`` advice: a
    changed tool call, or one the recording never made, needs a re-recording.

    A verdict drawn with the model running live (a ``partial`` or ``live`` mode
    scenario) is not a frozen result: the model may answer differently on the next
    run, so it gets a note saying so (see ``live_model_verdicts``).
    """
    base_by_name = {s["name"]: s for s in baseline.get("scenarios", [])}
    cand_by_name = {s["name"]: s for s in candidate.get("scenarios", [])}
    reasons: dict[str, str] = {}
    live = live_model_verdicts(baseline, candidate, verdicts)
    repeats = candidate.get("live_repeats") or {}
    for name, verdict in verdicts.items():
        value = getattr(verdict, "value", verdict)
        runs = repeats.get(name)
        if runs and len(set(runs)) > 1:
            counts = {v: runs.count(v) for v in dict.fromkeys(runs)}
            split = ", ".join(f"{v.replace('_', ' ')} x{n}" for v, n in counts.items())
            reasons[name] = (
                f"This verdict depends on a live run, and {len(runs)} runs disagreed "
                f"({split}): a live model or live tools answered differently from run to "
                "run, so there is no reliable verdict. Re-record the scenario on this "
                "branch and judge it frozen, or raise --live-repeats to see the spread."
            )
            continue
        cut_at = cand_by_name.get(name, {}).get("cut_at")
        frozen_writes = cand_by_name.get(name, {}).get("frozen_writes_before_cut") or []
        what_if = (base_by_name.get(name) or {}).get("counterfactual")
        changed = (
            _settings_changed(base_by_name[name], cand_by_name.get(name, {}))
            if value == "cannot_judge" and name in base_by_name
            else None
        )
        if changed is not None:
            reasons[name] = (
                f"The branch sends the model {changed}, and the imported trace did not record "
                "that setting, so its recorded answers may not apply. Capture the trace with it, "
                "or record the run with pyTracer."
            )
            continue
        if what_if:
            reasons[name] = _what_if_reason(
                what_if, value, base_by_name[name], cand_by_name.get(name, {}), runs
            )
            continue
        if cut_at and value == "cannot_judge" and _could_not_go_live(cand_by_name.get(name, {})):
            reasons[name] = (
                f"Cut-point replay cannot judge this run: it left its recording at {cut_at}, "
                "but this framework cannot switch to live in the middle of a replayed "
                "session (its process was never started), so the branch never ran past the "
                "cut. Re-record the scenario on this branch to judge it."
            )
        elif cut_at and frozen_writes and value == "cannot_judge":
            reasons[name] = (
                f"Cut-point replay cannot judge this run: before it left its recording at "
                f"{cut_at}, {', '.join(frozen_writes)} was served from the recording and "
                "never ran, so the live run after the cut started from a state the "
                "recording does not describe. Re-record the scenario on this branch to "
                "judge it."
            )
        elif cut_at and value in {"fixed", "still_failing", "diverged"}:
            reasons[name] = (
                f"Cut-point replay: the branch left its recording at {cut_at} and ran "
                "live from there, tools included, so this verdict comes from a live run"
                + _agreed(runs)
            )
        elif name in live:
            reasons[name] = (
                f"The model ran live ({live[name]} mode), so this verdict is not a frozen "
                "result" + _agreed(runs) + (" Or judge it in full mode." if not runs else "")
            )
        elif value in {"fixed", "still_failing", "diverged"} and (
            _evaluated_live(cand_by_name.get(name, {})) or _evaluated_live(base_by_name.get(name, {}))
        ):
            first = next(
                c for c in (cand_by_name.get(name, {}).get("live_fallbacks") or [])
                + (base_by_name.get(name, {}).get("live_fallbacks") or [])
                if str(c).startswith("llm ")
            )
            reasons[name] = (
                f"The input to {first} changed, so it ran live (--evaluate-changed-prompts), "
                "and so did every model call whose input changed after it, so this verdict "
                "comes from a live model and is not a frozen result" + _agreed(runs)
            )
        elif value == "cannot_judge":
            scenario = cand_by_name.get(name, {})
            reasons[name] = _why(scenario, "the branch") + _live_model_path(scenario, "the branch")
        elif value == "cannot_reproduce" and base_by_name.get(name, {}).get("shows_failure") is False:
            reasons[name] = _not_the_pinned_failure(base_by_name[name])
        elif value == "cannot_reproduce":
            scenario = base_by_name.get(name, {})
            mode = scenario.get("mode")
            if _draft_gap(scenario) is not None or _not_called(scenario):
                advice = ""
            elif mode in _LIVE_MODEL_MODES:
                # Settings are not the likely cause: a live model answers
                # differently from the recorded one and takes another path.
                advice = (
                    f" The baseline never reproduced the captured failure: in {mode} mode "
                    "the model runs live and took another path than the recording. Judge "
                    "it in full mode, or re-record from the baseline."
                )
            elif _redacted(scenario):
                # Settings are not the likely cause either: the code read a
                # redaction placeholder where the recording saw the original.
                advice = (
                    " The baseline never reproduced the captured failure." + _REDACTED_ADVICE
                )
            else:
                advice = (
                    " The baseline never reproduced the captured failure: pass the run's "
                    "settings with --env-file, or re-record from the baseline."
                )
            reasons[name] = _why(scenario, "the baseline") + advice
    return reasons


def _what_if_reason(
    what_if: Mapping[str, Any],
    value: str,
    baseline: Mapping[str, Any],
    candidate: Mapping[str, Any],
    runs: list[str] | None,
) -> str:
    """Why a counterfactual scenario got its verdict, or none."""
    edited = (
        f"Counterfactual replay: call {what_if.get('occurrence', 1)} to "
        f"'{what_if.get('call')}' was served with an edited answer ({what_if.get('reason')}), "
        "and every call after it ran live"
    )
    if value == "cannot_reproduce":
        if baseline.get("passed"):
            why = "the baseline passed, so this answer does not make it fail and there is no failure to compare"
        elif _could_not_go_live(baseline):
            why = "the baseline's framework cannot run live in the middle of a replayed session"
        else:
            why = "a write before the edit was served from the recording, so the baseline's live run started from a state the recording does not describe"
        return f"{edited}; {why}."
    if value == "cannot_judge":
        why = (
            "the branch's framework cannot run live in the middle of a replayed session"
            if _could_not_go_live(candidate)
            else "a write before the edit was served from the recording on the branch, so its live run started from a state the recording does not describe"
        )
        return f"{edited}; {why}. Re-record the scenario on this branch to judge it."
    return f"{edited} on both refs, so this verdict comes from live runs" + _agreed(runs)


def _agreed(runs: list[str] | None) -> str:
    """How far a live verdict was repeated: all its runs agreed, or it ran once."""
    if runs and len(runs) > 1:
        return f"; all {len(runs)} runs gave it (--live-repeats)."
    return " and can change from run to run; repeat it to be sure (--live-repeats)."


def _not_the_pinned_failure(scenario: Mapping[str, Any]) -> str:
    """Why a baseline that does not show the scenario's declared failure has no verdict."""
    pinned = scenario.get("reproduces") or {}
    passed = {a.get("name"): a.get("passed") for a in scenario.get("assertions", [])}
    signature = {a.get("name"): a.get("signature") for a in scenario.get("assertions", [])}
    how = pinned.get("how") or {}
    wanted = [
        f"fail {', '.join(f'{n} ({how[n]})' if n in how else n for n in pinned.get('fails', []))}"
    ]
    if pinned.get("passes"):
        wanted.append(f"pass {', '.join(pinned['passes'])}")
    off = [n for n in pinned.get("fails", []) if passed.get(n) is not False]
    off_text = [f"{n} passed" for n in off]
    off_text += [f"{n} failed" for n in pinned.get("passes", []) if passed.get(n) is not True]
    # A pinned check that failed, but not the way the bug makes it fail.
    off_text += [
        f"{n} failed as {signature.get(n) or 'something without a signature'}"
        for n, way in how.items()
        if n not in off and signature.get(n) != way
    ]
    return (
        f"The recording does not show the failure this scenario captures: the baseline "
        f"should {' and '.join(wanted)}, but {', '.join(off_text)}. It recorded a different "
        "failure, so no verdict about this bug follows from it. Re-record a run that shows "
        "the bug, or correct the scenario's 'reproduces'."
    )


def _live_model_path(scenario: Mapping[str, Any], who: str) -> str:
    """For a run whose model was live: leaving the recording may be the model's
    doing, not the code's."""
    mode = scenario.get("mode")
    if mode not in _LIVE_MODEL_MODES:
        return ""
    return (
        f" In {mode} mode the model runs live, so {who} may have left its recording "
        "because the model answered differently, not because of the change; full mode "
        "tells the two apart."
    )


_LIVE_MODEL_MODES = {"partial", "live"}


def live_model_verdicts(
    baseline: Mapping[str, Any], candidate: Mapping[str, Any], verdicts: Mapping[str, Any]
) -> dict[str, str]:
    """Scenarios whose verdict (fixed, still failing or diverged) was drawn with the
    model running live, mapped to that mode. Abstentions are left out: they already
    say why there is no verdict."""
    modes = {
        s["name"]: s.get("mode")
        for run in (baseline, candidate)
        for s in run.get("scenarios", [])
        if s.get("mode") in _LIVE_MODEL_MODES
    }
    return {
        name: modes[name]
        for name, verdict in verdicts.items()
        if name in modes
        and getattr(verdict, "value", verdict) in {"fixed", "still_failing", "diverged"}
    }


_WHAT = {
    ("tool", "changed_input"): "calls tool '{op}' with arguments the recording does not have",
    ("tool", "extra_call"): "calls tool '{op}' more often than the recording does",
    ("tool", "not_recorded"): "calls tool '{op}', which the recording never called",
    # An imported trace's tool that never went through pyTracer (see pytracer-cli).
    ("tool", "not_called"): (
        "never ran tool '{op}' through pyTracer, though the imported trace records it: "
        "the framework runs its own tools (pyTracer hooks only the model clients), so "
        "it ran live, or the run took another path"
    ),
    ("llm", "changed_input"): "sends model '{op}' an input the recording does not have",
    ("llm", "extra_call"): "calls model '{op}' more often than the recording does",
    ("llm", "not_recorded"): "calls model '{op}', which the recording never called",
}


def _why(scenario: Mapping[str, Any], who: str) -> str:
    gap = _draft_gap(scenario)
    if gap is not None:
        first = (scenario.get("divergences") or [{}])[0]
        return (
            f"{who[0].upper()}{who[1:]} reached {first.get('call') or first.get('op')}, which "
            f"the imported trace has no data for ({gap}), so it could not be served. "
            "Capture the trace with that data, or record the run with pyTracer."
        )
    note = (
        " The recording was imported from a trace (pytracer import), and traces do not "
        "record the clock or random draws, so a value the agent read from them may be "
        "the cause."
        if scenario.get("draft")
        else ""
    )
    return _left_where(scenario, who) + note


_SETTING_WORDS = {
    "tools": "tools offered",
    "tool_choice": "tool choice",
    "stop": "stop sequences",
    "output_format": "output format",
}


def _setting_text(name: str, value: Any) -> str:
    if name == "output_format":
        return "a structured output" if value else "plain text"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value) or "none"
    return str(value) if value is not None else "the default"


def _settings_changed(baseline: Mapping[str, Any], candidate: Mapping[str, Any]) -> str | None:
    """How the branch's model calls differ from the baseline's in a setting the
    imported trace did not record, at the first call where they do; ``None`` when they
    agree there, or the recording has every setting in its keys."""
    unrecorded = sorted(set(baseline.get("draft_unrecorded") or []) | set(candidate.get("draft_unrecorded") or []))
    if not unrecorded:
        return None
    for before, after in zip(baseline.get("model_settings") or [], candidate.get("model_settings") or []):
        for name in unrecorded:
            if before.get(name) != after.get(name):
                if name == "output_format" and before.get(name) and after.get(name):
                    return "another output format than the baseline"
                return (
                    f"other {_SETTING_WORDS.get(name, name)} than the baseline "
                    f"({_setting_text(name, before.get(name))} on the baseline, "
                    f"{_setting_text(name, after.get(name))} on the branch)"
                )
    return None


def _not_called(scenario: Mapping[str, Any]) -> bool:
    """True when the run left its recording at an imported tool it never ran
    through pyTracer: the cause is the missing hook, not the run's settings."""
    divergences = scenario.get("divergences") or []
    return bool(divergences) and divergences[0].get("reason") == "not_called"


def _draft_gap(scenario: Mapping[str, Any]) -> str | None:
    """What an imported trace lacks for the call where the run left its recording.

    A call the trace has no data for (content capture off, a tool result left out)
    is never served, so the run leaves its recording there; that gap, not the
    run's settings or a code change, is the reason there is no verdict.
    """
    divergences = scenario.get("divergences") or []
    if not scenario.get("draft") or not divergences or divergences[0].get("reason") == "not_called":
        return None
    op = divergences[0].get("op")
    for gap in scenario.get("draft_gaps") or []:
        if gap.get("op") == op:
            return str(gap.get("reason"))
    return None


def _left_where(scenario: Mapping[str, Any], who: str) -> str:
    divergences = scenario.get("divergences") or []
    if not divergences:
        # Runs reported before divergences were recorded.
        changed = scenario.get("changed_models") or []
        if changed:
            return (
                f"A model input changed on {who} ({', '.join(changed)}). If it edits a "
                "prompt, re-run with --evaluate-changed-prompts to judge it live."
            )
        return f"{who[0].upper()}{who[1:]} left its recording, so its result is not frozen."
    first = divergences[0]
    kind, reason = str(first.get("kind")), str(first.get("reason"))
    what = _WHAT.get((kind, reason), "makes call {op}, which the recording cannot serve")
    sentence = f"{who[0].upper()}{who[1:]} {what.format(op=first.get('op'))}"
    if first.get("ran_live"):
        sentence += " (it ran live)"
    sentence += "."
    later = len(divergences) - 1
    if later:
        sentence += (
            f" {later} later call(s) left it too, after that one."
        )
    if (kind, reason) == ("tool", "not_called"):
        return sentence + (
            " To judge it frozen, run the tool through pyTracer (decorate it with "
            "@pytracer.op), so the trace's result is served."
        )
    if who == "the branch":
        if (kind, reason) == ("llm", "changed_input"):
            sentence += (
                " If the branch edits that prompt, re-run with --evaluate-changed-prompts "
                "to judge it live" + _CUT_POINT_ADVICE
            )
        else:
            sentence += (
                " A frozen replay cannot judge a change to the calls themselves; "
                "re-record the scenario on this branch to judge it" + _CUT_POINT_ADVICE
            )
    if first.get("redacted") and who == "the branch":
        sentence += _REDACTED_ADVICE
    return sentence


# The opt-in path to a verdict when a branch changed a call, with its one risk named.
_CUT_POINT_ADVICE = (
    ", or re-run with --cut-point to judge it from a live run (from that call on, the "
    "model and the tools run live, so only where the tools are safe to run)."
)

_REDACTED_ADVICE = (
    " Its input holds a redacted value, which may be why: the recording stores a "
    "placeholder ([redacted:...]) in place of the original, and code that slices or "
    "parses that value reads something different on replay. If so, leave the "
    "matching rule out of the Redactor for this scenario and re-record."
)


def _redacted(scenario: Mapping[str, Any]) -> bool:
    """True when the first call to leave the recording had a redacted input."""
    divergences = scenario.get("divergences") or []
    return bool(divergences and divergences[0].get("redacted"))


def _what_if(baseline: Mapping[str, Any], candidate: Mapping[str, Any]) -> Outcome:
    """A counterfactual scenario: both refs served the edited answer and ran live
    from there, so both are judged on those live runs, with cut-point's safeguards."""
    if (
        baseline.get("passed")
        or baseline.get("frozen_writes_before_cut")
        or _could_not_go_live(baseline)
    ):
        return Outcome.CANNOT_REPRODUCE  # the edit did not make the baseline fail here
    if candidate.get("frozen_writes_before_cut") or _could_not_go_live(candidate):
        return Outcome.CANNOT_JUDGE
    if candidate.get("passed"):
        return Outcome.FIXED
    if _same_failure(candidate, baseline):
        return Outcome.STILL_FAILING
    return Outcome.DIVERGED


# Errors a framework adapter raises when a replay cannot run a call live because the
# session it belongs to was replayed, not started (the Claude Agent SDK's CLI).
_CANNOT_GO_LIVE = {"ReplayedSessionError"}


def _could_not_go_live(scenario: Mapping[str, Any]) -> bool:
    """True when a run failed because its framework cannot run live mid-session."""
    return scenario.get("error_type") in _CANNOT_GO_LIVE


def _missed(scenario: Mapping[str, Any]) -> bool:
    """True when the run failed on a missing recording (not on the agent's bug)."""
    return scenario.get("error_type") == "MissingMockError"


def _left_recording(scenario: Mapping[str, Any]) -> bool:
    """True when a run did not stay on its recordings: a frozen call found no
    recording (and failed, or ran live). A model call evaluated live on request is
    a deliberate exception."""
    unrecorded = scenario.get("unrecorded_calls")
    evaluated = bool(scenario.get("evaluated_changed_prompts"))
    if unrecorded is not None:
        return any(not (evaluated and call.startswith("llm ")) for call in unrecorded)
    # Runs reported before these fields existed.
    changed = bool(scenario.get("changed_models")) and not evaluated
    return changed or _missed(scenario)


def _same_failure(candidate: Mapping[str, Any], baseline: Mapping[str, Any]) -> bool:
    """Whether two failed runs of a scenario failed the same way."""
    fingerprint = candidate.get("fingerprint")
    if fingerprint is not None or baseline.get("fingerprint") is not None:
        return fingerprint == baseline.get("fingerprint")
    # Nothing raised (a fingerprint identifies an error), so the failure is the
    # assertions: the same ones failing with the same detail is the same failure.
    # With the recordings frozen, the same bug produces the same detail. When either
    # run's model ran live, a detail holds values and text the live model chose,
    # which differ from run to run, so each failed assertion is compared by its
    # signature (how it failed, without those values: a write not made, made twice,
    # made with other arguments), or by its name when it has none.
    live = _model_ran_live(candidate) or _model_ran_live(baseline)
    failed = _failed_assertions(candidate, live=live)
    return bool(failed) and failed == _failed_assertions(baseline, live=live)


def _model_ran_live(scenario: Mapping[str, Any]) -> bool:
    """Whether the run's model answered live for at least part of it: partial or live
    mode, cut-point replay past its cut, a what-if after its edited answer, or a changed
    model call evaluated live."""
    return (
        scenario.get("mode") in _LIVE_MODEL_MODES
        or bool(scenario.get("cut_at"))
        or bool(scenario.get("counterfactual"))
        or _evaluated_live(scenario)
    )


def _evaluated_live(scenario: Mapping[str, Any]) -> bool:
    """Whether a model call ran live because its input changed (--evaluate-changed-prompts).

    Such a call does not count as leaving the recording, since evaluating the edit is
    the point; but what the model answers is then live, and so are the model calls
    after it whose input that answer changed, so a verdict drawn from the run is not
    a frozen result.
    """
    return bool(scenario.get("evaluated_changed_prompts")) and any(
        str(call).startswith("llm ") for call in scenario.get("live_fallbacks") or []
    )


def _failed_assertions(scenario: Mapping[str, Any], *, live: bool = False) -> list[tuple[Any, Any]]:
    """Each failed assertion's name and how it failed: its detail, or, for a run whose
    model ran live, its signature (none for an assertion without one). A report from
    before signatures has no such field, and keeps being compared by detail."""
    return sorted(
        (str(a.get("name")), str(a.get("signature") or "") if live and "signature" in a else str(a.get("detail")))
        for a in scenario.get("assertions", [])
        if not a.get("passed")
    )


