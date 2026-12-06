"""Apply the 6 December 2026 amendment's recording rule to a finished run.

The amendment (PREREGISTRATION-v2.1.md, section 12) adds one condition to which
recording is kept: where a bug's declared failure includes ``writes``, the write must
fail the way it most often fails in ``main``'s live runs (made with other arguments,
or not made). This replays that decision on every recording try a run made, calls no
model, and shows which bugs' kept recordings the rule changes.

    python check_amendment.py results/v21-gpt-5.2
    python check_amendment.py results/v21-gpt-5.2 --rescore-to /tmp/v21-amended

With ``--rescore-to``, a copy of the run is rescored as if the rule had applied: a bug
whose kept recording the rule rejects, with no later try to fall back on, has no
recording (masked). What a further try would have recorded is unknown without running
one, so this is the most a rescore can say.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import run as bench
from bugs import CATALOGS


def _kind(run: dict) -> str:
    failed = sorted(
        n for n, a in (run.get("assertions") or {}).items() if not a["passed"]
    )
    write = bench._write_failure(run)
    return (
        ",".join(failed) + (f" (write {write})" if write else "")
        if failed
        else "passed"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("results", type=Path)
    parser.add_argument("--rescore-to", type=Path)
    args = parser.parse_args()
    bugs = {b.key: b for b in CATALOGS["v2.1"]}
    changed: list[str] = []
    print(
        f"{'bug':4} {'main fails writes':18} {'recording tries':48} {'kept before':12} kept after"
    )
    for path in sorted(args.results.glob("B*.json"), key=lambda p: int(p.stem[1:])):
        result = json.loads(path.read_text())
        bug, truth = bugs[path.stem], result["truth"]
        tries = (truth.get("capture") or {}).get("tries") or []
        if not tries:
            continue  # masked before recording
        main_runs = truth["runs"]["main"]
        target, write_target = (
            bench._bug_failure(main_runs),
            bench._bug_write_failure(main_runs),
        )
        before = next(
            (i for i, t in enumerate(tries) if bench._shows_bug(bug, t, target)), None
        )
        after = next(
            (
                i
                for i, t in enumerate(tries)
                if bench._shows_bug(bug, t, target, write_target)
            ),
            None,
        )
        if before != after:
            changed.append(bug.key)
        show = lambda i: "none" if i is None else f"try {i + 1}"  # noqa: E731
        print(
            f"{bug.key:4} {str(write_target):18} {'; '.join(_kind(t) for t in tries)[:48]:48} {show(before):12} {show(after)}"
        )
    print(f"\nkept recording changed by the amendment: {', '.join(changed) or 'none'}")
    if args.rescore_to is not None:
        shutil.copytree(args.results, args.rescore_to)
        for key in changed:
            target_file = args.rescore_to / f"{key}.json"
            result = json.loads(target_file.read_text())
            result["truth"]["capture"]["shows_bug"] = False
            target_file.write_text(json.dumps(result, indent=1))
        bench.rescore(args.rescore_to)
        print(f"amended rescore written to {args.rescore_to}/summary.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
