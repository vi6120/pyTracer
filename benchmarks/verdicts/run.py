"""Seeded-bug verdict benchmark: does pyTracer's verdict match what really happened?

For each seeded bug (``bugs.py``) on its tau2-bench retail task:

1. Build a throwaway git repository: ``main`` carries the bug; ``fix``, ``nofix``
   and ``other`` branch from it (see ``bugs.py``).
2. Ground truth: run every branch live ``--repeats`` times and judge each run by
   the scenario's assertions and tau2's own database check. A branch whose runs
   pass (by majority) is truly fixed. How a failing branch fails follows from how
   it was built, not from comparing live runs (a live model fails a little
   differently every time): ``nofix`` behaves exactly as ``main``, so it is still
   failing; ``other`` carries a different bug, so it diverged. A bug the live
   model hides cannot be scored: if ``main`` passes anyway (the bug never shows)
   or ``fix`` fails anyway (the model fails the task without the bug), the bug is
   reported as masked, with its live counts, and left out of the score.
3. Record ``main`` live: the recording every replay freezes against. It must show
   the bug, failing the same checks as most of ``main``'s live runs; a try that
   fails another way is recorded again, up to ``CAPTURE_TRIES`` times, and a bug
   no try shows is reported as masked too.
4. Run ``pytracer reproduce`` for every branch under each setting:
   ``strict`` (everything frozen, strict), ``fallback`` (frozen but not strict: a
   call with no recording runs live, a changed model call too with
   ``--evaluate-changed-prompts``) and ``partial`` (tools frozen, the model live).
5. Score each reported verdict against the ground truth: correct, an abstention
   (``cannot_judge`` / ``cannot_reproduce``, with its reason), or wrong; and count
   the unsafe errors, a branch that is not fixed reported ``fixed``. In ``partial``
   the model runs live, so its verdicts are not frozen results; pyTracer says so.

``--rescore <folder>`` recomputes the labels and scores of a finished run from its
saved JSON, calling no model.

With ``--max-usd`` every live model call is charged to ``<out>/usage.jsonl`` at the
prices in ``BENCH_PRICE_IN`` / ``BENCH_PRICE_OUT`` (USD per million tokens; all input
at the full price, so the real bill is at or below the ledger), and the benchmark
stops before a call that would start past the cap. The ledger persists across
runs in the same ``--out`` folder, so one budget covers several invocations.

Needs tau2-bench installed (``TAU2_DATA_DIR`` pointing at its ``data`` folder), the
pyTracer CLI, and the model's API key in the environment (``BENCH_MODEL``, default
``anthropic/claude-haiku-5-5``). The live steps call the model; ``--plan`` prints
what would run without calling it.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import collections
import itertools
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml

from bugs import BRANCHES, BUGS, CATALOGS, Bug, variants

HERE = Path(__file__).resolve().parent
AGENT = HERE / "support_agent"
SETTINGS: dict[str, dict[str, Any]] = {
    "strict": {"mode": "full", "strict": True, "flags": []},
    "fallback": {
        "mode": "full",
        "strict": False,
        "flags": ["--evaluate-changed-prompts"],
    },
    "partial": {"mode": "partial", "strict": False, "flags": []},
    # Added after the pre-registration and reported apart (amendment 1): frozen up to
    # the first call that leaves the recording, live from there. Not run by default.
    "cut-point": {"mode": "full", "strict": True, "flags": ["--cut-point"]},
    # v2.1's what-if track (bugs with a `counterfactual`): its collection is written
    # once the recording is made, since it names a call in it. Not chosen by --settings.
    "counterfactual": {"mode": "full", "strict": True, "flags": []},
}
PREREGISTERED_SETTINGS = ("strict", "fallback", "partial")
ABSTAIN = {"cannot_judge", "cannot_reproduce"}
# Seconds each reproduce run may take: with the model live (partial, or a call that
# falls back to live), a slow model needs far longer than pyTracer's default.
REPRODUCE_TIMEOUT = str(
    float(os.environ.get("BENCH_REPRODUCE_TIMEOUT", "3600"))
)  # a number, or fail now
# How many times the baseline is recorded before giving up on a recording that
# shows the bug (a live model does not fail the same way every run).
CAPTURE_TRIES = 3


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _write_tools() -> list[str]:
    source = (AGENT / "harness.py").read_text()
    start = source.index("WRITE_TOOLS = (")
    block = source[start : source.index(")", start)]
    return [line.strip().strip('",') for line in block.splitlines()[1:] if line.strip()]


def _collection(bug: Bug, setting: str) -> dict[str, Any]:
    tasks = json.loads(
        (
            Path(os.environ["TAU2_DATA_DIR"]) / "tau2/domains/retail/tasks.json"
        ).read_text()
    )
    task = next(t for t in tasks if t["id"] == bug.task_id)
    writes = _write_tools()
    gold = [a for a in task["evaluation_criteria"]["actions"] if a["name"] in writes]
    expected = [{"tool": a["name"], "times": 1, "args": a["arguments"]} for a in gold]
    config = SETTINGS[setting]
    scenario: dict[str, Any] = {
        "name": f"task-{bug.task_id}",
        "agent": "support_agent:run",
        "entry": {"task_id": bug.task_id},
        "trace": "traces/run.jsonl",
        "mode": config["mode"],
        "strict": config["strict"],
        "writes": writes,
        "assertions": [
            {"type": "no_errors"},
            {"type": "writes", "only": True, "expected": expected},
            {"type": "no_duplicate_writes"},
        ],
    }
    if bug.checks_record:
        # The record the run returns must list the gold writes, as sent, and say
        # they worked (B6 to B10 live in the code that builds it).
        record = [
            {"tool": a["name"], "order_id": a["arguments"]["order_id"]} for a in gold
        ]
        scenario["assertions"].append(
            {
                "type": "returns",
                "name": "record",
                "expected": {"status": "resolved", "writes": record},
            }
        )
    if bug.reproduces:
        scenario["reproduces"] = bug.reproduces
    return {"name": f"seeded-{bug.key}-{setting}", "scenarios": [scenario]}


def build_repo(bug: Bug, root: Path) -> Path:
    repo = root / bug.key
    (repo / "support_agent").mkdir(parents=True)
    for name in ("__init__.py", "harness.py"):
        shutil.copy(AGENT / name, repo / "support_agent" / name)
    for setting in SETTINGS:
        (repo / f"collection-{setting}.yaml").write_text(
            yaml.safe_dump(_collection(bug, setting), sort_keys=False)
        )
    glue = variants(bug, (AGENT / "glue.py").read_text())
    (repo / "support_agent" / "glue.py").write_text(glue["main"])
    _git(repo, "init", "-q", "-b", "main")
    _git(
        repo,
        "-c",
        "user.name=bench",
        "-c",
        "user.email=bench@pytracer.local",
        "add",
        "-A",
    )
    _git(
        repo,
        "-c",
        "user.name=bench",
        "-c",
        "user.email=bench@pytracer.local",
        "commit",
        "-qm",
        f"{bug.key}: {bug.title}",
    )
    for branch in BRANCHES:
        _git(repo, "checkout", "-q", "-b", branch, "main")
        (repo / "support_agent" / "glue.py").write_text(glue[branch])
        _git(
            repo,
            "-c",
            "user.name=bench",
            "-c",
            "user.email=bench@pytracer.local",
            "commit",
            "-qam",
            f"{branch}: {bug.key}",
        )
    _git(repo, "checkout", "-q", "main")
    return repo


class Stop(Exception):
    """The spending cap was reached; nothing more runs."""


def _env(bug: Bug) -> dict[str, str]:
    return {**os.environ, **bug.env}


def _spent() -> float:
    ledger = os.environ.get("BENCH_USAGE_LEDGER")
    if not ledger or not Path(ledger).exists():
        return 0.0
    return sum(
        json.loads(line)["usd"]
        for line in Path(ledger).read_text().splitlines()
        if line.strip()
    )


def _ledger_entries() -> list[dict[str, Any]]:
    ledger = os.environ.get("BENCH_USAGE_LEDGER")
    if not ledger or not Path(ledger).exists():
        return []
    return [json.loads(line) for line in Path(ledger).read_text().splitlines() if line.strip()]


def _usage_since(mark: int) -> dict[str, float]:
    """What the model calls charged to the ledger after ``mark`` entries: input and
    output tokens (the agent's and the simulated customer's) and dollars."""
    new = _ledger_entries()[mark:]
    return {
        "prompt": sum(e["prompt"] for e in new),
        "completion": sum(e["completion"] for e in new),
        "usd": round(sum(e["usd"] for e in new), 6),
    }


def _check_budget() -> None:
    cap = float(os.environ.get("BENCH_MAX_USD") or 0)
    if cap and _spent() >= cap:
        raise Stop(f"spending cap of ${cap:.2f} reached: ${_spent():.2f} charged")


def _checkout(repo: Path, branch: str, root: Path) -> Path:
    path = root / f"{repo.name}-{branch}"
    if not path.exists():
        _git(repo, "worktree", "add", "-q", str(path), branch)
    return path


def capture(
    bug: Bug, repo: Path, out: Path, main_runs: list[dict[str, Any]]
) -> dict[str, Any]:
    """Record the baseline live until the recording fails the way ``main`` fails.

    A recording is only worth judging if it shows the bug. A live model sometimes
    fails another way (it never reaches the write the bug is in), and a recording of
    that failure cannot tell a fix from no fix. So each try is judged like a live run
    and kept only if its failure matches the most common failure of ``main``'s live
    runs; after ``CAPTURE_TRIES`` misses the bug is reported as not captured.
    """
    trace = out / bug.key / "trace.jsonl"
    target = _bug_failure(main_runs)
    write_target = _bug_write_failure(main_runs)
    tries: list[dict[str, Any]] = []
    for _ in range(CAPTURE_TRIES):
        mark = len(_ledger_entries())
        started = time.monotonic()
        done = subprocess.run(
            [
                sys.executable,
                str(HERE / "child.py"),
                "capture",
                str(repo),
                bug.task_id,
                str(trace),
                str(repo / "collection-strict.yaml"),
            ],
            env=_env(bug),
            capture_output=True,
            text=True,
        )
        _check_budget()
        lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
        if done.returncode != 0 or not lines:
            raise RuntimeError(f"capture of {bug.key} failed:\n{done.stderr[-2000:]}")
        tries.append(
            {
                **json.loads(lines[-1]),
                "seconds": round(time.monotonic() - started, 1),
                "usage": _usage_since(mark),
            }
        )
        if _shows_bug(bug, tries[-1], target, write_target):
            return {"trace": str(trace), "tries": tries, "shows_bug": True}
    return {"trace": str(trace), "tries": tries, "shows_bug": False}


def _write_failure(run: dict[str, Any]) -> str | None:
    """How a run failed its ``writes`` check: ``"other-arguments"`` when the expected
    write was made with other arguments, ``"not-made"`` when it was not made at all,
    None when the check passed or is absent. Read from the check's detail, which
    names the calls made with other arguments."""
    check = (run.get("assertions") or {}).get("writes")
    if not check or check["passed"]:
        return None
    detail = check.get("detail") or ""
    return "other-arguments" if "with other arguments" in detail else "not-made"


def _bug_write_failure(runs: list[dict[str, Any]]) -> str | None:
    """How ``main``'s live runs most often fail ``writes`` (the first seen on a tie)."""
    seen = [w for w in map(_write_failure, runs) if w is not None]
    return collections.Counter(seen).most_common(1)[0][0] if seen else None


def _shows_bug(
    bug: Bug,
    run: dict[str, Any],
    target: tuple[str, ...] | None,
    write_target: str | None = None,
) -> bool:
    """Whether a recording try shows the bug: the failure the bug declares (its
    checks in ``fails`` failed, those in ``passes`` passed), else v2's rule: the most
    common failure of ``main``'s live runs.

    Amendment (6 December 2026, PREREGISTRATION-v2.1.md section 12): where the
    declared failure includes ``writes``, the write must also fail the way it most
    often fails in ``main``'s live runs, made with other arguments or not made. Both
    fail the same check, so the check's name alone kept a recording of B5 in which
    the model never made the write the bug is in."""
    if bug.reproduces:
        passed = {name: a["passed"] for name, a in (run.get("assertions") or {}).items()}
        declared = all(passed.get(n) is False for n in bug.reproduces["fails"]) and all(
            passed.get(n) is True for n in bug.reproduces.get("passes", [])
        )
        if declared and "writes" in bug.reproduces["fails"] and write_target is not None:
            return _write_failure(run) == write_target
        return declared
    return target is not None and _failure(run) == target


def _live_once(bug: Bug, checkout: Path, branch: str) -> dict[str, Any]:
    """One live run of a branch, judged, with how long it took and what it charged."""
    mark = len(_ledger_entries())
    started = time.monotonic()
    done = subprocess.run(
        [
            sys.executable,
            str(HERE / "child.py"),
            "live",
            str(checkout),
            bug.task_id,
            str(checkout / "collection-strict.yaml"),
        ],
        env=_env(bug),
        capture_output=True,
        text=True,
    )
    # The agent's own failures are inside the JSON; a child that exits non-zero is a
    # broken harness, and must stop the benchmark rather than count as a failed run.
    _check_budget()
    lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
    if done.returncode != 0 or not lines:
        raise RuntimeError(
            f"live check of {bug.key}/{branch} failed:\n{done.stderr[-2000:]}"
        )
    return {
        **json.loads(lines[-1]),
        "seconds": round(time.monotonic() - started, 1),
        "usage": _usage_since(mark),
    }


def live_truth(bug: Bug, repo: Path, root: Path, repeats: int) -> dict[str, Any]:
    runs: dict[str, list[dict[str, Any]]] = {}
    for branch in ("main", *BRANCHES):
        checkout = repo if branch == "main" else _checkout(repo, branch, root)
        runs[branch] = [_live_once(bug, checkout, branch) for _ in range(repeats)]
    return {"runs": runs, "labels": _labels(runs)}


def baseline_runs(
    bug: Bug, repo: Path, root: Path, repeats: int
) -> dict[str, list[dict[str, Any]]]:
    """The baseline's own live runs of each candidate branch (PREREGISTRATION.md
    section 5): separate from the ground-truth runs, which it must not be scored on."""
    return {
        branch: [
            _live_once(bug, _checkout(repo, branch, root), branch)
            for _ in range(repeats)
        ]
        for branch in BRANCHES
    }


def _passed(run: dict[str, Any]) -> bool:
    checks = run.get("assertions") or {}
    return (
        bool(checks)
        and all(a["passed"] for a in checks.values())
        and bool(run.get("db_matches_gold"))
    )


def _passes(runs: list[dict[str, Any]]) -> str:
    return f"{sum(_passed(r) for r in runs)}/{len(runs)}"


def _majority_pass(runs: list[dict[str, Any]]) -> bool:
    return 2 * sum(_passed(r) for r in runs) > len(runs)


def _failure(run: dict[str, Any]) -> tuple[str, ...] | None:
    """How a run failed: its failed checks, by name. None if it passed."""
    if _passed(run):
        return None
    failed = sorted(
        name for name, a in (run.get("assertions") or {}).items() if not a["passed"]
    )
    return (*failed, *([] if run.get("db_matches_gold") else ["db_matches_gold"]))


def _bug_failure(runs: list[dict[str, Any]]) -> tuple[str, ...] | None:
    """The most common failure among the runs (the first seen on a tie)."""
    failures = [f for f in map(_failure, runs) if f is not None]
    return collections.Counter(failures).most_common(1)[0][0] if failures else None


def _labels(
    runs: dict[str, list[dict[str, Any]]], captured: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Each candidate's true outcome. Whether it is fixed is measured live (the
    majority of its repeats); how a failing branch fails follows from how it was
    built (see the module docstring). ``masked`` says why a bug cannot be scored."""
    labels: dict[str, Any] = {
        "passes": {b: _passes(r) for b, r in runs.items()},
        "masked": None,
    }
    if _majority_pass(runs["main"]):
        labels["masked"] = "main passes live: the bug does not show on this task"
    elif not _majority_pass(runs["fix"]):
        labels["masked"] = "fix fails live: the model fails the task without the bug"
    elif captured is not None and not captured["shows_bug"]:
        labels["masked"] = (
            f"no recording showed the bug: {len(captured['tries'])} tries, none failed as main fails live"
        )
    built = {"fix": "fixed", "nofix": "still_failing", "other": "diverged"}
    for branch in BRANCHES:
        label = "fixed" if _majority_pass(runs[branch]) else built[branch]
        if branch == "nofix":
            label = "still_failing"  # a cosmetic edit: it behaves exactly as main
        labels[branch] = {"label": label, "passes": labels["passes"][branch]}
    return labels


def reproduce(bug: Bug, repo: Path, trace: Path, setting: str) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for branch in BRANCHES:
        command = [
            "pytracer",
            "reproduce",
            "--repo",
            str(repo),
            "--baseline",
            "main",
            "--branch",
            branch,
            "--collection",
            f"collection-{setting}.yaml",
            "--isolation",
            "local",
            "--no-install",
            "--freeze-trace",
            str(trace),
            "--trace-dest",
            "traces/run.jsonl",
            "--timeout",
            REPRODUCE_TIMEOUT,
            *SETTINGS[setting]["flags"],
        ]
        mark = len(_ledger_entries())
        started = time.monotonic()
        # An argument list, no shell: nothing in it can run as a command. The env is
        # the benchmark's own (set by whoever runs it).
        # Kept on one line so the nosemgrep marker stays on the line semgrep reports.
        # fmt: off
        done = subprocess.run(command, env=_env(bug), capture_output=True, text=True)  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args
        # fmt: on
        seconds = round(time.monotonic() - started, 1)
        _check_budget()  # a reproduce stopped by the cap has no verdict to score
        verdict, reason = None, None
        name = f"task-{bug.task_id}"
        for line in done.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] == name:
                verdict = parts[1]
            elif line.startswith(f"{name}: "):
                reason = line[len(name) + 2 :]
        results[branch] = {
            "verdict": verdict,
            "reason": reason,
            "exit": done.returncode,
            "seconds": seconds,
            # The model calls this reproduce made live (fallback, partial, cut-point
            # past its cut, and their repeats); a strict replay makes none.
            "usage": _usage_since(mark),
        }
        if verdict is None:
            # pyTracer's own output, without tau2's debug log, so the cause is kept.
            errors = [
                line for line in done.stderr.splitlines() if "| DEBUG" not in line
            ]
            results[branch]["stdout"] = done.stdout[-3000:]
            results[branch]["stderr"] = "\n".join(errors)[-3000:]
    return results


def score(truth: dict[str, Any], reported: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for branch in BRANCHES:
        label, verdict = truth[branch]["label"], reported[branch]["verdict"]
        if truth.get("masked"):
            outcome = "masked"
        elif verdict in ABSTAIN:
            outcome = "abstained"
        elif verdict == label:
            outcome = "correct"
        else:
            outcome = "wrong"
        out[branch] = {
            "truth": label,
            "verdict": verdict,
            "outcome": outcome,
            "unsafe": outcome != "masked" and verdict == "fixed" and label != "fixed",
        }
    return out


def counterfactual_track(
    bug: Bug, repo: Path, root: Path, out: Path, repeats: int, trace: Path | None
) -> dict[str, Any]:
    """The what-if track, judged apart from the recorded one. Ground truth: live runs
    of every branch with the model's first tool-calling reply changed by the harness
    (independent of pyTracer). Verdict: pyTracer's counterfactual replay of a plain
    recording, with the same reply edited in it and every later call run live."""
    spec = dict(bug.counterfactual or {})
    forced = replace(bug, env={**bug.env, "BENCH_FORCE_REPLY": json.dumps(
        {"role": spec["role"], "set": spec["set"]})})
    runs = {
        branch: [
            _live_once(forced, repo if branch == "main" else _checkout(repo, branch, root), branch)
            for _ in range(repeats)
        ]
        for branch in ("main", *BRANCHES)
    }
    track: dict[str, Any] = {"spec": spec, "runs": runs, "labels": _labels(runs)}
    if track["labels"]["masked"]:
        return track
    if trace is None:  # the recorded track made none (its bug was masked): record one
        trace = out / bug.key / "trace-counterfactual.jsonl"
        _record_plain(bug, repo, trace)
    occurrence = _first_tool_call(trace, str(spec["role"]))
    track["trace"], track["occurrence"] = str(trace), occurrence
    if occurrence is None:
        track["note"] = "the recording has no reply that calls a tool, so there is nothing to edit"
        return track
    collection = _collection(bug, "counterfactual")
    collection["scenarios"][0]["counterfactual"] = {
        "call": spec["role"], "occurrence": occurrence, "set": spec["set"], "reason": spec["reason"],
    }
    text = yaml.safe_dump(collection, sort_keys=False)
    for branch in ("main", *BRANCHES):
        checkout = repo if branch == "main" else _checkout(repo, branch, root)
        (checkout / "collection-counterfactual.yaml").write_text(text)
        _git(checkout, "-c", "user.name=bench", "-c", "user.email=bench@pytracer.local",
             "commit", "-qam", "the counterfactual scenario")
    track["reproduce"] = reproduce(bug, repo, trace, "counterfactual")
    track["scores"] = score(track["labels"], track["reproduce"])
    return track


def _record_plain(bug: Bug, repo: Path, trace: Path) -> None:
    """One plain live recording of main, whatever its outcome."""
    done = subprocess.run(
        [sys.executable, str(HERE / "child.py"), "capture", str(repo), bug.task_id,
         str(trace), str(repo / "collection-strict.yaml")],
        env=_env(bug), capture_output=True, text=True,
    )
    _check_budget()
    if done.returncode != 0:
        raise RuntimeError(f"recording of {bug.key} failed:\n{done.stderr[-2000:]}")


def _first_tool_call(trace: Path, role: str) -> int | None:
    """Which of ``role``'s model calls (from 1) is its first reply that calls a tool."""
    spans = [json.loads(line) for line in trace.read_text().splitlines() if line.strip()]
    calls = sorted((s for s in spans if s["kind"] == "llm" and s["name"] == role),
                   key=lambda s: s["start_time_ns"])
    for n, span in enumerate(calls, start=1):
        output = span.get("output") or {}
        reply = output.get("v", output) if isinstance(output, dict) else {}
        if isinstance(reply, dict) and reply.get("tool_calls"):
            return n
    return None


def _counterfactual_lines(results: dict[str, Any]) -> list[str]:
    tracks = {k: r["counterfactual"] for k, r in results.items() if r.get("counterfactual")}
    if not tracks:
        return []
    lines = [
        "## What-if scenarios (counterfactual replay, judged apart)",
        "",
        "Each changes the model's first reply that calls a tool. Ground truth: live runs "
        "of every branch with that reply changed by the harness. pyTracer: counterfactual "
        "replay of a plain recording with the same reply edited and every later call live.",
        "",
        "| Bug | What if | Live passes under it | Branch | True outcome | pyTracer | Result |",
        "|---|---|---|---|---|---|---|",
    ]
    for key, t in sorted(tracks.items(), key=lambda kv: _bug_order(kv[0])):
        labels = t["labels"]
        passes = ", ".join(f"{b} {n}" for b, n in labels["passes"].items())
        if labels.get("masked") or "scores" not in t:
            why = labels.get("masked") or t.get("note", "not judged")
            lines.append(f"| {key} | {t['spec']['reason']} | {passes} | | | | {why} |")
            continue
        for branch in BRANCHES:
            s = t["scores"][branch]
            lines.append(
                f"| {key} | {t['spec']['reason']} | {passes} | {branch} | {s['truth']} | "
                f"{s['verdict']} | {s['outcome']} |"
            )
    return [*lines, ""]


def summary(results: dict[str, Any]) -> str:
    lines = ["# Seeded-bug verdict benchmark", ""]
    masked = {
        k: r["truth"]["labels"]
        for k, r in results.items()
        if r["truth"]["labels"].get("masked")
    }
    if masked:
        lines += [
            "## Masked by the model (not scored)",
            "",
            "| Bug | Task | Why | Live passes |",
            "|---|---|---|---|",
        ]
        for key, labels in masked.items():
            passes = ", ".join(f"{b} {n}" for b, n in labels["passes"].items())
            lines.append(
                f"| {key} | {results[key]['task']} | {labels['masked']} | {passes} |"
            )
        lines.append("")
    for setting in SETTINGS:
        rows = [
            (k, b, r["scores"][setting][b])
            for k, r in sorted(results.items(), key=lambda kv: _bug_order(kv[0]))
            if setting in r["scores"] and k not in masked
            for b in BRANCHES
        ]
        if not rows:
            continue
        unsafe = sum(s["unsafe"] for _, _, s in rows)
        broken = sum(s["truth"] != "fixed" for _, _, s in rows)
        lines += [f"## {setting}", ""]
        if SETTINGS[setting]["mode"] != "full":
            lines += [
                "The model runs live here, so these verdicts are not frozen results.",
                "",
            ]
        elif setting == "cut-point":
            lines += [
                "From the first call that left the recording these runs are live, tools "
                "included, so those verdicts are not frozen results. Added after the "
                "pre-registration and reported apart.",
                "",
            ]
        lines += [
            f"Broken branches reported fixed: **{unsafe}** of {broken} "
            f"(95% upper bound on the unsafe rate: {_pct(_interval(unsafe, broken)[1])}).",
            "",
            *_scores(rows),
            "",
            *_by_shape(results, rows),
            "",
            "| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |",
            "|---|---|---|---|---|---|---|",
        ]
        for key, branch, s in rows:
            reported = results[key]["reproduce"][setting][branch]
            reason = (reported.get("reason") or "").replace("|", "/")
            if reported.get("verdict") is None:
                reason = reason or _first_error(reported.get("stderr") or "")
            passes = results[key]["truth"]["labels"][branch].get("passes", "")
            lines.append(
                f"| {key} | {branch} | {s['truth']} | {passes} | {s['verdict']} | {s['outcome']} | {reason} |"
            )
        lines.append("")
    lines += _baseline_lines(results)
    lines += _counterfactual_lines(results)
    return "\n".join(lines)


BASELINE_NS = (1, 3, 5)


def _baseline_verdict(runs: tuple[dict[str, Any], ...]) -> str:
    """The rerun-live baseline: fixed if most runs pass, else still failing (it cannot
    tell a different failure from the same one)."""
    return "fixed" if _majority_pass(list(runs)) else "still_failing"


def baseline_scores(results: dict[str, Any], n: int) -> dict[str, float] | None:
    """Expected correct, wrong and unsafe verdicts of the baseline at N live runs,
    averaged over every subset of N of each branch's baseline runs, with its average
    tokens and seconds per verdict. None when the bugs lack N baseline runs."""
    totals = {
        "verdicts": 0.0,
        "correct": 0.0,
        "wrong": 0.0,
        "unsafe": 0.0,
        "tokens": 0.0,
        "seconds": 0.0,
        "usd": 0.0,
    }
    for r in results.values():
        labels, runs = r["truth"]["labels"], r["truth"].get("baseline_runs")
        if labels.get("masked") or not runs:
            continue
        for branch in BRANCHES:
            pool = runs.get(branch) or []
            if len(pool) < n:
                return None
            truth = labels[branch]["label"]
            verdicts = [
                _baseline_verdict(subset) for subset in itertools.combinations(pool, n)
            ]
            totals["verdicts"] += 1
            totals["correct"] += sum(v == truth for v in verdicts) / len(verdicts)
            totals["wrong"] += sum(v != truth for v in verdicts) / len(verdicts)
            totals["unsafe"] += sum(
                v == "fixed" and truth != "fixed" for v in verdicts
            ) / len(verdicts)
            totals["tokens"] += n * statistics.mean(x.get("tokens") or 0 for x in pool)
            totals["seconds"] += n * statistics.mean(
                x.get("seconds") or 0 for x in pool
            )
            totals["usd"] += n * statistics.mean(_usd(x) for x in pool)
    return totals if totals["verdicts"] else None


def pytracer_cost(results: dict[str, Any], setting: str) -> dict[str, float] | None:
    """pyTracer's verdicts in ``setting`` on the bugs the baseline judged, with the
    recording's tokens, time and dollars shared by its three branches, plus each
    replay's time and the model calls it made live (measured by the ledger; runs from
    before it, like v2's, have none, so their live calls are not counted)."""
    totals = {
        "verdicts": 0.0,
        "correct": 0.0,
        "abstained": 0.0,
        "wrong": 0.0,
        "unsafe": 0.0,
        "tokens": 0.0,
        "seconds": 0.0,
        "usd": 0.0,
    }
    for r in results.values():
        if r["truth"]["labels"].get("masked") or not r["truth"].get("baseline_runs"):
            continue
        scores, reported = r["scores"].get(setting), r["reproduce"].get(setting)
        if not scores:
            continue
        tries = (r["truth"].get("capture") or {}).get("tries") or []
        share_tokens = sum(t.get("tokens") or 0 for t in tries) / len(BRANCHES)
        share_seconds = sum(t.get("seconds") or 0 for t in tries) / len(BRANCHES)
        share_usd = sum(_usd(t) for t in tries) / len(BRANCHES)
        for branch in BRANCHES:
            outcome = scores[branch]["outcome"]
            totals["verdicts"] += 1
            totals[outcome if outcome in ("correct", "abstained") else "wrong"] += 1
            totals["unsafe"] += bool(scores[branch]["unsafe"])
            live = reported[branch].get("usage") or {}
            totals["tokens"] += share_tokens + live.get("prompt", 0) + live.get("completion", 0)
            totals["seconds"] += share_seconds + (reported[branch].get("seconds") or 0)
            totals["usd"] += share_usd + live.get("usd", 0)
    return totals if totals["verdicts"] else None


def _cost_basis(results: dict[str, Any]) -> str:
    """How pyTracer's cost was counted: with the live calls a replay made, when the run
    logged them (a usage ledger), or without them, for runs from before it."""
    logged = any(
        "usage" in branch
        for r in results.values()
        for setting in r.get("reproduce", {}).values()
        for branch in setting.values()
    )
    if logged:
        return (
            "pyTracer's cost is its recording, shared by the three branches, plus each "
            "replay and the model calls it made live (a strict replay makes none; "
            "cut-point and partial do, repeats included), as the usage ledger measured them."
        )
    return (
        "pyTracer's cost is its recording, shared by the three branches, plus each replay "
        "(a strict replay calls no model). This run logged no usage, so the model calls "
        "that cut-point and partial replays made live are not counted in their tokens."
    )


def _usd(run: dict[str, Any]) -> float:
    return float((run.get("usage") or {}).get("usd") or 0)


def _baseline_lines(results: dict[str, Any]) -> list[str]:
    rows = [(n, baseline_scores(results, n)) for n in BASELINE_NS]
    found = [(n, t) for n, t in rows if t]
    if not found:
        return []
    # Dollars are shown when the run measured them (a ledger with prices set).
    priced = any(t["usd"] for _, t in found)

    def usd(t: dict[str, float]) -> str:
        return f" {t['usd'] / t['verdicts']:.4f} |" if priced else ""

    lines = [
        "## Baseline: rerun the branch live N times",
        "",
        "The obvious alternative: run the branch live N times and call it fixed if most runs "
        "pass. Its runs are separate from the ground truth; for N below 5 every subset of the "
        "5 runs is scored and averaged. It cannot tell a new failure from the same one, so a "
        "failing `other` branch counts as wrong for it. " + _cost_basis(results)
        + " Tokens include the simulated customer's.",
        "",
        "| Method | Verdicts | Correct | Abstained | Wrong | Unsafe | Tokens per verdict | Minutes per verdict |"
        + (" USD per verdict |" if priced else ""),
        "|---|---|---|---|---|---|---|---|" + ("---|" if priced else ""),
    ]
    for setting in ("strict", "cut-point"):
        t = pytracer_cost(results, setting)
        if t:
            v = t["verdicts"]
            lines.append(
                f"| pyTracer {setting} | {v:.0f} | {t['correct']:.0f} | {t['abstained']:.0f} | "
                f"{t['wrong']:.0f} | {t['unsafe']:.0f} | {t['tokens'] / v:,.0f} | {t['seconds'] / v / 60:.1f} |"
                + usd(t)
            )
    for n, t in found:
        v = t["verdicts"]
        lines.append(
            f"| rerun live, N = {n} | {v:.0f} | {t['correct']:.1f} | 0 | {t['wrong']:.1f} | "
            f"{t['unsafe']:.1f} | {t['tokens'] / v:,.0f} | {t['seconds'] / v / 60:.1f} |"
            + usd(t)
        )
    return [*lines, ""]


def _bug_order(key: str) -> tuple[int, str]:
    """B2 before B10."""
    digits = "".join(c for c in key if c.isdigit())
    return (int(digits) if digits else 0, key)


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def _interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Two-sided exact (Clopper-Pearson) interval for k successes in n trials."""
    if n == 0:
        return 0.0, 1.0

    def solve(f: Any, target: float) -> float:  # f(p) rises with p: find f(p) = target
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) < target else (lo, mid)
        return (lo + hi) / 2

    # Lower: P(X >= k) = alpha/2. Upper: P(X <= k) = alpha/2, i.e. P(X > k) = 1 - alpha/2.
    lower = 0.0 if k == 0 else solve(lambda p: 1 - _binom_cdf(k - 1, n, p), alpha / 2)
    upper = 1.0 if k == n else solve(lambda p: 1 - _binom_cdf(k, n, p), 1 - alpha / 2)
    return lower, upper


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def _share(k: int, n: int) -> str:
    lo, hi = _interval(k, n)
    return f"{k} of {n} | {_pct(k / n) if n else '-'} | {_pct(lo)} to {_pct(hi)}"


def _scores(rows: list[tuple[str, str, dict[str, Any]]]) -> list[str]:
    """Correct, abstained and wrong with 95% intervals, and how far `fixed` can be trusted."""
    n = len(rows)
    counts = collections.Counter(s["outcome"] for _, _, s in rows)
    said_fixed = [s for _, _, s in rows if s["verdict"] == "fixed"]
    truly_fixed = [s for _, _, s in rows if s["truth"] == "fixed"]
    right = sum(s["truth"] == "fixed" for s in said_fixed)
    caught = sum(s["verdict"] == "fixed" for s in truly_fixed)
    return [
        "| Verdicts | Count | Share | 95% interval |",
        "|---|---|---|---|",
        f"| Correct | {_share(counts['correct'], n)} |",
        f"| Abstained | {_share(counts['abstained'], n)} |",
        f"| Wrong | {_share(counts['wrong'], n)} |",
        f"| `fixed` precision (reported fixed, and fixed) | {_share(right, len(said_fixed))} |",
        f"| `fixed` recall (fixed, and reported fixed) | {_share(caught, len(truly_fixed))} |",
    ]


def _by_shape(
    results: dict[str, Any], rows: list[tuple[str, str, dict[str, Any]]]
) -> list[str]:
    """The same verdicts split by the shape of each bug's fix (bugs.py)."""
    shapes = {b.key: b.shape for b in BUGS}
    groups: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for key, _, s in rows:
        groups[results[key].get("shape") or shapes.get(key, "unknown")].append(s)
    lines = [
        "| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |",
        "|---|---|---|---|---|---|",
    ]
    for shape, scores in sorted(groups.items()):
        c = collections.Counter(s["outcome"] for s in scores)
        lines.append(
            f"| {shape} | {len(scores)} | {c['correct']} | {c['abstained']} | {c['wrong']} "
            f"| {sum(s['unsafe'] for s in scores)} |"
        )
    return lines


def _first_error(stderr: str) -> str:
    """pyTracer's own error line, for a reproduce that gave no verdict."""
    for line in stderr.splitlines():
        if line.startswith("error:"):
            return line.replace("|", "/")
    return ""


def rescore(folder: Path) -> None:
    """Recompute labels and scores of a finished run from its saved JSON."""
    results: dict[str, Any] = {}
    for path in sorted(folder.glob("B*.json"), key=lambda p: _bug_order(p.stem)):
        result = json.loads(path.read_text())
        result["truth"]["labels"] = _labels(
            result["truth"]["runs"], result["truth"].get("capture")
        )
        result["scores"] = {
            s: score(result["truth"]["labels"], v)
            for s, v in result["reproduce"].items()
        }
        what_if = result.get("counterfactual")
        if what_if:
            what_if["labels"] = _labels(what_if["runs"])
            if "reproduce" in what_if:
                what_if["scores"] = score(what_if["labels"], what_if["reproduce"])
        path.write_text(json.dumps(result, indent=1))
        results[path.stem] = result
    if not results:
        sys.exit(f"no B*.json in {folder}")
    (folder / "summary.md").write_text(summary(results))
    print(summary(results))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bugs", default=",".join(b.key for b in BUGS))
    parser.add_argument(
        "--catalog",
        choices=sorted(CATALOGS),
        default="v2.1",
        help="the bug catalogue: v2 as pre-registered and tagged, or v2.1 with what v2 "
        "and the outside review found fixed (bugs.py)",
    )
    parser.add_argument(
        "--settings",
        default=",".join(PREREGISTERED_SETTINGS),
        help="comma-separated; also: cut-point (added analysis, not run by default)",
    )
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument(
        "--baseline-repeats",
        type=int,
        default=0,
        help="live runs per branch for the rerun-live baseline, separate from the "
        "ground truth (the v2 GPT-5.2 run uses 5)",
    )
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument(
        "--plan", action="store_true", help="print what would run, call no model"
    )
    parser.add_argument(
        "--max-usd", type=float, default=0.0, help="stop before spending more than this"
    )
    parser.add_argument(
        "--rescore", type=Path, help="recompute a finished run's scores, call no model"
    )
    args = parser.parse_args()
    if args.rescore:
        rescore(args.rescore)
        return
    # Every live model call is logged (tokens in and out, and dollars at the
    # BENCH_PRICE_* rates when set), so cost is measured, not estimated.
    if not args.plan:
        args.out.mkdir(parents=True, exist_ok=True)
        os.environ["BENCH_USAGE_LEDGER"] = str((args.out / "usage.jsonl").resolve())
    if args.max_usd:
        if not (os.environ.get("BENCH_PRICE_IN") and os.environ.get("BENCH_PRICE_OUT")):
            sys.exit(
                "--max-usd needs BENCH_PRICE_IN and BENCH_PRICE_OUT (USD per million tokens)"
            )
        os.environ["BENCH_MAX_USD"] = str(args.max_usd)
        print(f"spending cap ${args.max_usd:.2f}; already charged ${_spent():.2f}")
    chosen = [b for b in CATALOGS[args.catalog] if b.key in args.bugs.split(",")]
    settings = [s for s in args.settings.split(",") if s in SETTINGS and s != "counterfactual"]
    if "TAU2_DATA_DIR" not in os.environ:
        sys.exit("set TAU2_DATA_DIR to tau2-bench's data folder")
    root = Path(tempfile.mkdtemp(prefix="pytracer-seeded-"))
    results: dict[str, Any] = {}
    try:
        _run_bugs(args, chosen, settings, root, results)
    except Stop as stop:
        print(f"stopped: {stop}")
    if results:
        (args.out / "summary.md").write_text(summary(results))
        print(summary(results))
    if args.max_usd:
        print(f"charged so far (conservative): ${_spent():.2f} of ${args.max_usd:.2f}")
    shutil.rmtree(root, ignore_errors=True)


def _run_bugs(
    args: argparse.Namespace,
    chosen: list[Bug],
    settings: list[str],
    root: Path,
    results: dict[str, Any],
) -> None:
    for bug in chosen:
        repo = build_repo(bug, root)
        if args.plan:
            live_runs = (
                f"{4 * args.repeats} live runs, then 1 to {CAPTURE_TRIES} recordings"
            )
            if args.baseline_repeats:
                live_runs += (
                    f", then {len(BRANCHES) * args.baseline_repeats} baseline live runs"
                )
            print(
                f"{bug.key} task {bug.task_id}: repo {repo}; {live_runs}, "
                f"then reproduce x{len(BRANCHES)} per setting {settings}"
            )
            continue
        args.out.mkdir(parents=True, exist_ok=True)
        # Live truth first: it says whether the bug shows at all, and how main fails,
        # which the recording must match. A masked bug is not recorded or judged.
        truth = live_truth(bug, repo, root, args.repeats)
        captured = (
            None
            if truth["labels"]["masked"]
            else capture(bug, repo, args.out, truth["runs"]["main"])
        )
        if captured is not None:
            truth["capture"] = captured
            truth["labels"] = _labels(truth["runs"], captured)
        reported = {}
        if captured is not None and captured["shows_bug"]:
            reported = {
                s: reproduce(bug, repo, Path(captured["trace"]), s) for s in settings
            }
            if args.baseline_repeats:
                truth["baseline_runs"] = baseline_runs(
                    bug, repo, root, args.baseline_repeats
                )
        what_if = None
        if bug.counterfactual:
            what_if = counterfactual_track(
                bug, repo, root, args.out, args.repeats,
                Path(captured["trace"]) if captured else None,
            )
        results[bug.key] = {
            "catalog": args.catalog,
            "title": bug.title,
            "task": bug.task_id,
            "shape": bug.shape,
            "truth": truth,
            "reproduce": reported,
            "scores": {
                s: score(truth["labels"], v) for s, v in reported.items()
            },  # none for a masked bug
            **({"counterfactual": what_if} if what_if else {}),
        }
        (args.out / f"{bug.key}.json").write_text(
            json.dumps(results[bug.key], indent=1)
        )


if __name__ == "__main__":
    main()
