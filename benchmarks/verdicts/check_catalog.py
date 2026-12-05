"""Check a bug catalogue's branches before any live run, at no model cost.

Each bug's four branches (``main``, ``fix``, ``nofix``, ``other``) run once with the
scripted model and customer (``smoke_script_task<id>.json``) on the bug's task, and
are judged by the scenario's checks, as a live run would be. It checks what the
catalogue promises:

- ``fix`` passes;
- ``nofix`` fails exactly as ``main`` does (a cosmetic or structural change fixes
  nothing);
- ``other`` fails: its added bug fires on the bug's task (v2's B3 ``other`` fired in
  only 1 of 5 live runs);
- ``main`` shows the bug, unless the bug needs a live model to show (the script does
  not react to what the model is sent, so a bug in the model's input or in a result's
  text cannot show under it); those are listed, not failed.

Bugs whose task has no script are listed as not checked.

    python benchmarks/verdicts/check_catalog.py --catalog v2.1

Needs tau2-bench (``TAU2_DATA_DIR``) and the pyTracer packages, as ``run.py`` does;
no API key. Exits 1 if any promise is broken.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run as bench  # noqa: E402
from bugs import CATALOGS, CHANGES_MODEL_INPUT, Bug  # noqa: E402

# A scripted conversation per task; B11's lookup failure needs a script that looks up.
SCRIPTS = {
    "88": "smoke_script_task88.json",
    "0": "smoke_script_task0.json",
    "1": "smoke_script_task1.json",
    "13": "smoke_script_task13.json",
}
SCRIPT_FOR_BUG = {"B11": "smoke_script_task13_lookup.json"}
# Bugs a script cannot show: their effect is on what the model reads, and the script
# replies the same whatever it is sent.
NEEDS_A_LIVE_MODEL = {"B12", "B13", "B15"}


def _scripted(bug: Bug) -> Bug | None:
    script = SCRIPT_FOR_BUG.get(bug.key) or SCRIPTS.get(bug.task_id)
    if script is None:
        return None
    model = f"scripted:{HERE / script}"
    return replace(bug, env={**bug.env, "BENCH_MODEL": model, "BENCH_USER_MODEL": model})


def check(bug: Bug, root: Path) -> dict[str, Any]:
    scripted = _scripted(bug)
    if scripted is None:
        return {"bug": bug.key, "checked": False, "note": f"no script for task {bug.task_id}"}
    repo = bench.build_repo(scripted, root)
    runs = {}
    for branch in ("main", *bench.BRANCHES):
        checkout = repo if branch == "main" else bench._checkout(repo, branch, root)
        runs[branch] = bench._live_once(scripted, checkout, branch)
    failure = {b: bench._failure(r) for b, r in runs.items()}
    live_only = bug.key in NEEDS_A_LIVE_MODEL or (
        bug.shape == CHANGES_MODEL_INPUT and failure["main"] is None
    )
    problems = []
    if failure["fix"] is not None:
        problems.append(f"fix fails: {failure['fix']}")
    if failure["nofix"] != failure["main"]:
        problems.append(f"nofix fails as {failure['nofix']}, main as {failure['main']}")
    if failure["other"] is None:
        problems.append("other passes: its bug does not fire on this task")
    if failure["main"] is None and not live_only:
        problems.append("main passes: the bug does not show")
    return {"bug": bug.key, "checked": True, "failure": failure, "live_only": live_only,
            "problems": problems}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", choices=sorted(CATALOGS), default="v2.1")
    parser.add_argument("--bugs", help="comma-separated, e.g. B3,B15 (default: all)")
    args = parser.parse_args()
    if "TAU2_DATA_DIR" not in os.environ:
        sys.exit("set TAU2_DATA_DIR to tau2-bench's data folder")
    for name in list(os.environ):  # a script needs no key, and none may be used
        if name.endswith(("_API_KEY", "_API_BASE")):
            del os.environ[name]
    bugs = [b for b in CATALOGS[args.catalog] if not args.bugs or b.key in args.bugs.split(",")]
    root = Path(tempfile.mkdtemp(prefix="pytracer-catalog-"))
    try:
        results = [check(b, root) for b in bugs]
    finally:
        shutil.rmtree(root, ignore_errors=True)
    broken = 0
    print("| Bug | main | fix | nofix | other | Result |\n|---|---|---|---|---|---|")
    for r in results:
        if not r["checked"]:
            print(f"| {r['bug']} | | | | | not checked: {r['note']} |")
            continue
        f = r["failure"]
        cell = lambda b: "pass" if f[b] is None else "fail"  # noqa: E731
        main_cell = cell("main") + (" (needs a live model)" if r["live_only"] and f["main"] is None else "")
        verdict = "; ".join(r["problems"]) or "ok"
        broken += bool(r["problems"])
        print(f"| {r['bug']} | {main_cell} | {cell('fix')} | {cell('nofix')} | {cell('other')} | {verdict} |")
    sys.exit(1 if broken else 0)


if __name__ == "__main__":
    main()
