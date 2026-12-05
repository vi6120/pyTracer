# Seeded-bug benchmark v2, run A: GPT-5.2

The complete output of v2's run A, as the run wrote it, on 28 November 2026 (13:24 to
19:21 CET), against the pre-registration tagged `bench-v2-prereg` and amended by
`bench-v2-prereg-amended` ([PREREGISTRATION.md](../../PREREGISTRATION.md)).

| File | What it holds |
|---|---|
| [`summary.md`](summary.md) | The scored results: per setting, per bug and branch, by fix shape, and against the rerun-live baseline |
| `B1.json` to `B15.json` | Per bug: every live run (ground truth and baseline) with its checks, tokens and time; the recording's tries; every `reproduce` verdict with its reason; the scores |
| `B*/trace.jsonl` | The recording each bug's replays froze (none for the three masked bugs) |
| [`run.log`](run.log) | The run's log |

## Check the scores yourself

Rescoring recomputes the labels, scores and `summary.md` from the JSON and calls no
model. It rewrites the files it reads, so run it on a copy:

```bash
cp -R benchmarks/verdicts/results/v2-gpt-5.2 /tmp/v2-rescore
python benchmarks/verdicts/run.py --rescore /tmp/v2-rescore
diff /tmp/v2-rescore/summary.md benchmarks/verdicts/results/v2-gpt-5.2/summary.md
```

The only difference you should see is one sentence under the baseline table, which
the current scripts add: this run logged no usage, so the model calls cut-point and
partial replays made live are not counted in their tokens (see below). Every number
is the same. To replay the recordings, and to check
that replays give the same verdict every time, see
[`benchmarks/determinism`](../../../README.md#determinism); the replays need
tau2-bench and `BENCH_MODEL=openai/gpt-5.2`, but no API key.

## What to know before reading the numbers

- **Run A only.** The pre-registration also planned run B on Opus 5.5. It was moved,
  before it ran, to benchmark v2.1, so that both models run on the improved benchmark.
  Prediction P1 ("0 unsafe verdicts in both runs") is therefore tested here for GPT-5.2
  only.
- **Cut-point's token cost is understated** in `summary.md`'s baseline table: it counts
  the recording, but not the model calls a cut-point replay makes live after the cut.
  An upper bound is one live run of the branch, so cut-point costs between 12,100 and
  about 57,000 tokens per verdict. Its minutes include the live part.
- **Cost in USD was not measured:** the run had no token ledger, so input and output
  tokens are not split. Tokens are the measured figure.
- **One edit to the recordings:** in `B*/trace.jsonl`, the hostname of the Azure
  endpoint the run called is replaced with `foundry-endpoint.example` (in the
  `pytracer.http` attribute, the only place it appears). Nothing else is changed, and a
  replay of the edited traces gives the same verdicts as the run.
- **The ported bugs B11 to B15** were reviewed by an outside reader with an AI
  assistant's help; B13 was found partly faithful (same effect, different cause), the
  others faithful. B12 and B15 were masked by GPT-5.2.
- **The analysis against the pre-registration** (each prediction, each wrong verdict)
  is on the benchmarks page.
