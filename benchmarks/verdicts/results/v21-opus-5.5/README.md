# Seeded-bug benchmark v2.1, run B: Claude Opus 5.5

The complete output of v2.1's run B, as the run wrote it, on 6 December 2026 (11:57
to 16:17 CET), against the amended pre-registration tagged
`bench-v2.1-prereg-amended` ([PREREGISTRATION-v2.1.md](../../PREREGISTRATION-v2.1.md),
section 12), with pyTracer and the harness at that tag. pyTracer's packages at that
tag are the same as at `bench-v2.1-prereg`, where run A ran; the amendment changes
only which recording the harness keeps.

| File | What it holds |
|---|---|
| [`summary.md`](summary.md) | The scored results: per setting, per bug and branch, by fix shape, against the rerun-live baseline, and the what-if track |
| `B1.json` to `B15.json` | Per bug: every live run (ground truth and baseline) with its checks, tokens and time; the recording's tries; every `reproduce` verdict with its reason; the scores |
| `B*/trace.jsonl` | The recording each bug's replays froze (none for a bug masked before recording) |
| [`usage.jsonl`](usage.jsonl) | Every model call of the run, with the model the provider reported and its tokens and dollars |
| [`run.log`](run.log) | The run's log |

The agent's calls were all served by `claude-opus-5-5` (3,657 calls) and the
simulated customer's by `gpt-5.2` (1,709 calls), as pre-registered: 31.9M tokens,
$132.17 at the pre-registered prices (the customer free), under the $150 cap. The
Azure resource's hostname in the recorded HTTP requests is replaced with
`foundry-endpoint.example`; nothing else is changed.

## Check the scores yourself

Rescoring recomputes the labels, scores and `summary.md` from the JSON and calls no
model. It rewrites the files it reads, so run it on a copy:

```bash
cp -R benchmarks/verdicts/results/v21-opus-5.5 /tmp/v21b-rescore
python benchmarks/verdicts/run.py --rescore /tmp/v21b-rescore
diff /tmp/v21b-rescore/summary.md benchmarks/verdicts/results/v21-opus-5.5/summary.md
```

There should be no difference.

## The analysis

The analysis of both runs against the pre-registered predictions follows in its own
change. Run A (GPT-5.2) is in [`../v21-gpt-5.2`](../v21-gpt-5.2).
