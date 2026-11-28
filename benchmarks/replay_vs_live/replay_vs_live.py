"""Replay versus live: what one check of a branch costs each way, from a finished run.

Reads a seeded-bug run (``benchmarks/verdicts/run.py`` with ``--baseline-repeats``)
and compares one live run of a scenario (the agent and the simulated customer calling
the model) with one ``pytracer reproduce`` of a branch in each setting. Calls no
model: every number comes from the run's own JSON.

- **Live:** every ground-truth and baseline run's wall time and tokens.
- **Replay:** every reproduce's wall time (the baseline and the branch, as
  ``reproduce`` runs them). A strict replay calls no model, so its model tokens are 0
  by construction. The other settings call the model for part of the run; the run had
  no token ledger, so their tokens are not measured and are not shown as a number.

    python benchmarks/replay_vs_live/replay_vs_live.py --results benchmarks/verdicts/results/v2-gpt-5.2
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SETTINGS = ("strict", "fallback", "partial", "cut-point")
CALLS_MODEL = {
    "strict": "no",
    "fallback": "only calls the recording lacks",
    "partial": "yes, the model runs live",
    "cut-point": "after the cut",
}


def _p(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def collect(folder: Path) -> tuple[list[dict[str, Any]], dict[str, list[float]]]:
    live: list[dict[str, Any]] = []
    replays: dict[str, list[float]] = {s: [] for s in SETTINGS}
    for path in sorted(folder.glob("B*.json")):
        result = json.loads(path.read_text())
        truth = result["truth"]
        for runs in [
            *truth["runs"].values(),
            *(truth.get("baseline_runs") or {}).values(),
        ]:
            live += [r for r in runs if r.get("seconds")]
        for setting, branches in result.get("reproduce", {}).items():
            if setting in replays:
                replays[setting] += [
                    v["seconds"] for v in branches.values() if v.get("seconds")
                ]
    return live, replays


def summary(
    folder: Path, live: list[dict[str, Any]], replays: dict[str, list[float]]
) -> str:
    seconds = [r["seconds"] for r in live]
    tokens = [r.get("tokens") or 0 for r in live]
    live_median = statistics.median(seconds)
    lines = [
        "# Replay versus live",
        "",
        f"From `{folder.name}`: {len(live)} live runs and the replays of every scored branch. "
        "Wall time per check, in seconds; tokens include the simulated customer's.",
        "",
        "| Check | Runs | Median s | 90th percentile s | Median tokens | Calls the model |",
        "|---|---|---|---|---|---|",
        f"| One live run | {len(live)} | {live_median:.1f} | {_p(seconds, 0.9):.1f} | "
        f"{statistics.median(tokens):,.0f} | yes |",
    ]
    for setting in SETTINGS:
        values = replays[setting]
        if not values:
            continue
        shown = "0" if setting == "strict" else "not measured"
        lines.append(
            f"| `reproduce`, {setting} | {len(values)} | {statistics.median(values):.1f} | "
            f"{_p(values, 0.9):.1f} | {shown} | {CALLS_MODEL[setting]} |"
        )
    strict = statistics.median(replays["strict"]) if replays["strict"] else None
    if strict:
        lines += [
            "",
            f"A strict replay is {live_median / strict:.1f}x faster than one live run at the median "
            f"and calls no model. Most of its {strict:.1f} s is starting Python and loading the "
            "retail environment, once for the baseline and once for the branch.",
        ]
    lines += [
        "",
        "Partial replays run the model live for the baseline and for the branch, so one takes "
        "about two live runs. Fallback and cut-point are as fast as strict until a branch leaves "
        "its recording, then run that part live (the 90th percentile).",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results", type=Path, required=True, help="a finished seeded-bug run folder"
    )
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    live, replays = collect(args.results)
    if not live:
        sys.exit(f"no live runs in {args.results}")
    text = summary(args.results, live, replays)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
