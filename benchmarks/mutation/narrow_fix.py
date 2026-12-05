"""Generalisation: does pyTracer catch a fix that only works for the recorded case?

A frozen replay judges a branch on the conversation that was recorded, so a fix that
special-cases what the recording happens to contain looks fixed there. Counterfactual
replay asks what happens on a different answer. This check makes that concrete, in the
scripted world of the mutation benchmark, where every run is deterministic and free.

The bug: order ids lose their ``#`` before a tool is called. On the scripted cancel
conversation (tau2 retail task 88), the model cancels order #W8835847, so the bug makes
the cancellation fail. Three branches:

- ``main``: the bug;
- ``fix``: the real fix (ids passed as given);
- ``narrow``: puts the ``#`` back only for #W8835847, the order the recording has.

Two scenarios, each with checks for what should happen in it:

- ``recorded``: the conversation as recorded. Both fixes cancel #W8835847.
- ``what-if``: the model's first reply cancels the customer's other pending order,
  #W7999678, instead (a counterfactual edit of that reply). The real fix cancels it;
  the narrow fix strips its ``#`` like the bug does, and the cancellation fails.

Ground truth: scripted live runs of every branch, the what-if forced by the benchmark
harness (``BENCH_FORCE_REPLY``, independent of pyTracer), judged by the checks. pyTracer:
``pytracer reproduce`` from a plain recording of ``main``: the recorded scenario in
strict and in cut-point replay (both fixes change a tool call's arguments, so strict
abstains on them by design), the what-if by counterfactual replay. Expected verdicts:
recorded strict, both ``cannot_judge``; recorded cut-point, both ``fixed``; what-if, fix
``fixed`` and narrow ``still_failing``. (Before the first run these were written only
as "recorded: both fixed", without naming the setting; that run showed strict
abstaining, which is what it should do, so the setting is now named.)

    python benchmarks/mutation/narrow_fix.py

Needs what ``benchmarks/verdicts/run.py`` needs; no API key. Exits 1 if any verdict
differs from the ground truth.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
VERDICTS = HERE.parent / "verdicts"
sys.path.insert(0, str(VERDICTS))

import run as bench  # noqa: E402
from bugs import Bug, _prepare, apply  # noqa: E402

RECORDED, OTHER = "#W8835847", "#W7999678"
SCRIPT = VERDICTS / "smoke_script_task88.json"
BUG = _prepare('    if "order_id" in args:\n        args["order_id"] = str(args["order_id"]).lstrip("#")\n')
NARROW = _prepare(
    '    if "order_id" in args:\n        args["order_id"] = str(args["order_id"]).lstrip("#")\n'
    f'    if args.get("order_id") == "{RECORDED[1:]}":  # the order the bug report showed\n'
    f'        args["order_id"] = "{RECORDED}"\n'
)
WHAT_IF = {
    "tool_calls": [
        {"id": "call_0", "name": "cancel_pending_order",
         "arguments": {"order_id": OTHER, "reason": "ordered by mistake"}}
    ]
}
REASON = "the model cancels the customer's other pending order"
BRANCHES = ("fix", "narrow")
# (scenario, how pyTracer replays it): the collection, and the reproduce flags.
CHECKS = (("recorded", "strict", []), ("recorded", "cut-point", ["--cut-point"]),
          ("what-if", "counterfactual", []))
EXPECTED = {
    ("recorded", "strict"): {"fix": "cannot_judge", "narrow": "cannot_judge"},
    ("recorded", "cut-point"): {"fix": "fixed", "narrow": "fixed"},
    ("what-if", "counterfactual"): {"fix": "fixed", "narrow": "still_failing"},
}
ABSTAIN = {"cannot_judge", "cannot_reproduce"}


def _bug() -> Bug:
    model = f"scripted:{SCRIPT}"
    return Bug(key="narrow-fix", title="order ids lose their '#'", task_id="88", bug=[],
               cosmetic=[], other=[], shape="changes arguments",
               env={"BENCH_MODEL": model, "BENCH_USER_MODEL": model})


def _collections(bug: Bug) -> dict[str, dict[str, Any]]:
    """Each scenario's collection: the gold checks for the recorded conversation, and
    the same checks for the other order under the what-if (with its counterfactual)."""
    recorded = bench._collection(bug, "strict")
    what_if = json.loads(json.dumps(recorded).replace(RECORDED, OTHER))
    what_if["scenarios"][0]["counterfactual"] = {
        "call": "support-agent", "occurrence": 1, "set": WHAT_IF, "reason": REASON,
    }
    return {"recorded": recorded, "what-if": what_if}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=bench", "-c", "user.email=bench@pytracer.local", *args],
                   cwd=repo, check=True, capture_output=True)


def build_repo(bug: Bug, root: Path) -> Path:
    correct = (bench.AGENT / "glue.py").read_text()
    glue = {"main": apply(correct, [BUG]), "fix": correct, "narrow": apply(correct, [NARROW])}
    repo = root / "repo"
    (repo / "support_agent").mkdir(parents=True)
    for name in ("__init__.py", "harness.py"):
        shutil.copy(bench.AGENT / name, repo / "support_agent" / name)
    for scenario, collection in _collections(bug).items():
        (repo / f"collection-{scenario}.yaml").write_text(yaml.safe_dump(collection, sort_keys=False))
    (repo / "support_agent" / "glue.py").write_text(glue["main"])
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "the bug")
    for branch in BRANCHES:
        _git(repo, "checkout", "-q", "-b", branch, "main")
        (repo / "support_agent" / "glue.py").write_text(glue[branch])
        _git(repo, "commit", "-qam", branch)
    _git(repo, "checkout", "-q", "main")
    return repo


def _failure(run: dict[str, Any]) -> tuple[str, ...] | None:
    """The checks a run failed, and its error: None if it passed. Only the scenario's
    checks count (tau2's database check is for the recorded request)."""
    failed = sorted(n for n, a in (run.get("assertions") or {}).items() if not a["passed"])
    return (*failed, f"error={run.get('error_type')}") if failed else None


def truth(bug: Bug, repo: Path, root: Path, scenario: str) -> dict[str, Any]:
    """Each branch's true outcome in ``scenario``, from a scripted live run."""
    env = dict(bug.env)
    if scenario == "what-if":
        env["BENCH_FORCE_REPLY"] = json.dumps({"role": "support-agent", "set": WHAT_IF})
    runs = {}
    for branch in ("main", *BRANCHES):
        checkout = repo if branch == "main" else bench._checkout(repo, branch, root)
        done = subprocess.run(
            [sys.executable, str(VERDICTS / "child.py"), "live", str(checkout), "88",
             str(checkout / f"collection-{scenario}.yaml")],
            env={**os.environ, **env}, capture_output=True, text=True,
        )
        lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
        if done.returncode != 0 or not lines:
            raise RuntimeError(f"{scenario}/{branch} run failed:\n{done.stderr[-1500:]}")
        runs[branch] = json.loads(lines[-1])
    labels = {}
    for branch in BRANCHES:
        failure = _failure(runs[branch])
        labels[branch] = ("fixed" if failure is None
                          else "still_failing" if failure == _failure(runs["main"]) else "diverged")
    return {"main_fails": _failure(runs["main"]), "labels": labels}


def verdicts(bug: Bug, repo: Path, trace: Path, scenario: str, flags: list[str]) -> dict[str, dict[str, Any]]:
    out = {}
    for branch in BRANCHES:
        done = subprocess.run(
            ["pytracer", "reproduce", "--repo", str(repo), "--baseline", "main", "--branch", branch,
             "--collection", f"collection-{scenario}.yaml", "--isolation", "local", "--no-install",
             "--freeze-trace", str(trace), "--trace-dest", "traces/run.jsonl", *flags],
            env={**os.environ, **bug.env}, capture_output=True, text=True,
        )
        verdict, reason = None, None
        for line in done.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] == "task-88":
                verdict = parts[1]
            elif line.startswith("task-88: "):
                reason = line[len("task-88: "):]
        out[branch] = {"verdict": verdict, "reason": reason}
    return out


def main() -> None:
    if "TAU2_DATA_DIR" not in os.environ:
        sys.exit("set TAU2_DATA_DIR to tau2-bench's data folder")
    for name in list(os.environ):
        if name.endswith(("_API_KEY", "_API_BASE")):
            del os.environ[name]
    bug = _bug()
    root = Path(tempfile.mkdtemp(prefix="pytracer-narrow-fix-"))
    rows, wrong = [], 0
    try:
        repo = build_repo(bug, root)
        trace = root / "trace.jsonl"
        done = subprocess.run(
            [sys.executable, str(VERDICTS / "child.py"), "capture", str(repo), "88", str(trace),
             str(repo / "collection-recorded.yaml")],
            env={**os.environ, **bug.env}, capture_output=True, text=True,
        )
        if done.returncode != 0:
            raise RuntimeError(f"recording failed:\n{done.stderr[-1500:]}")
        truths = {s: truth(bug, repo, root, s) for s in ("recorded", "what-if")}
        for scenario, replay, flags in CHECKS:
            t = truths[scenario]
            v = verdicts(bug, repo, trace, scenario, flags)
            for branch in BRANCHES:
                got = v[branch]["verdict"]
                result = ("abstained" if got in ABSTAIN
                          else "correct" if got == t["labels"][branch] else "WRONG")
                wrong += result == "WRONG"
                rows.append((scenario, replay, branch, EXPECTED[(scenario, replay)][branch],
                             t["labels"][branch], str(got), result, v[branch]["reason"] or ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    lines = [
        "# Narrow fix: does pyTracer catch a fix that only works for the recorded case?",
        "",
        "| Scenario | Replay | Branch | Predicted | True outcome | pyTracer | Result | Reason |",
        "|---|---|---|---|---|---|---|---|",
        *[f"| {' | '.join(r[:7])} | {r[7][:150]} |" for r in rows],
    ]
    text = "\n".join(lines) + "\n"
    out = HERE / "results-narrow-fix"
    out.mkdir(exist_ok=True)
    (out / "summary.md").write_text(text)
    print(text)
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
