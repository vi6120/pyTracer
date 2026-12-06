# Seeded-bug benchmark v2.1, run A: GPT-5.2

The complete output of v2.1's run A, as the run wrote it, on 5 and 6 December 2026
(19:05 to 01:41 CET), against the pre-registration tagged `bench-v2.1-prereg`
([PREREGISTRATION-v2.1.md](../../PREREGISTRATION-v2.1.md)), with pyTracer at that tag.

| File | What it holds |
|---|---|
| [`summary.md`](summary.md) | The scored results: per setting, per bug and branch, by fix shape, against the rerun-live baseline, and the what-if track |
| `B1.json` to `B15.json` | Per bug: every live run (ground truth and baseline) with its checks, tokens and time; the recording's tries; every `reproduce` verdict with its reason; the scores |
| `B*/trace.jsonl` | The recording each bug's replays froze (none for a bug masked before recording) |
| [`usage.jsonl`](usage.jsonl) | Every model call of the run, with the model the provider reported and its tokens and dollars |
| [`run.log`](run.log) | The run's log |

Every call was served by `gpt-5.2` (7,516 calls: 5,149 by the agent, 2,367 by the
simulated customer), 27.5M tokens, $56.22 of Foundry credit at the pre-registered
prices. The Azure resource's hostname in the recorded HTTP requests is replaced with
`foundry-endpoint.example`; nothing else is changed.

## Check the scores yourself

Rescoring recomputes the labels, scores and `summary.md` from the JSON and calls no
model. It rewrites the files it reads, so run it on a copy:

```bash
cp -R benchmarks/verdicts/results/v21-gpt-5.2 /tmp/v21-rescore
python benchmarks/verdicts/run.py --rescore /tmp/v21-rescore
diff /tmp/v21-rescore/summary.md benchmarks/verdicts/results/v21-gpt-5.2/summary.md
```

There should be no difference.

## The analysis

The analysis against the pre-registered predictions follows in its own change. Run
B (Opus 5.5) has not run yet.
