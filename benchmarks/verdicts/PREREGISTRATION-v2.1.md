# Seeded-bug benchmark v2.1: pre-registration

Written 5 December 2026, before any v2.1 run. It fixes the bugs, the expected
outcomes, the metrics, the runs, the budgets and the predictions, so the results
cannot be fitted to them afterwards. The git tag `bench-v2.1-prereg` marks this text
and the code it names; every v2.1 result is reported against it, including the ones
that come out badly for pyTracer. v2's pre-registration
([PREREGISTRATION.md](PREREGISTRATION.md)) and its results stay as they were.

## 1. Why v2.1

v2 ran on GPT-5.2 only (run A, 28 November 2026,
[results](results/v2-gpt-5.2/README.md)). It gave no unsafe verdict in any setting,
and five of its six predictions held. It also found sixteen things to fix, in the
benchmark, in pyTracer and in the review of the ported bugs (pytracer-internal doc 21,
section 10, F1 to F16). v2.1 runs the same 15 bugs with those fixed, on both GPT-5.2
and Opus 5.5 (v2's run B, moved here before it ran).

## 2. What stays the same

- tau2-bench retail, pinned at `v2.0.0`: its tasks, policy, tools, database check and
  user simulator. The simulated customer is GPT-5.2 in every run.
- The 15 bugs, their tasks, and the four branches: `main` carries the bug, `fix`
  fixes it, `nofix` changes nothing that matters, `other` fixes it and adds another.
- Ground truth from live runs: a branch is fixed if most of its runs pass; `nofix` is
  still failing by construction; a failing `other` diverged. A bug is masked (not
  scored) if `main` passes by majority or `fix` fails by majority.
- The rerun-live baseline: fixed if most of N live runs pass, else still failing;
  N = 1, 3 and 5 from runs separate from the ground truth.
- The scoring: correct, abstained, wrong and unsafe, with 95% Clopper-Pearson
  intervals, and `fixed` precision and recall, overall and by fix shape.

## 3. What changes from v2

### The bugs (`--catalog v2.1`, `bugs.py`)

| Finding | Change |
|---|---|
| F1 | Every bug declares the failure it causes (`reproduces`: checks it fails, checks it must still pass). A recording is kept only if it shows exactly that (up to 3 tries; otherwise masked), and the scenario carries the declaration, so `reproduce` refuses a baseline that does not show it. B6 to B10 must also pass `writes`. |
| F6 | B13 is ported by cause: the glue keeps only a result's readable `message`, so every structured result reaches the model empty. |
| F7 | B14's `fix` is the real pull request's one-token change (the default dropped). |
| F8 | Every `nofix` also moves the function the bug lives in behind a helper. |
| F9, F10 | B3's, B12's and B15's `other` bugs fire on their task whatever the model does (B3 and B11 share one; B12 and B14 share one; B15's drops the refund's payment method). |

`benchmarks/verdicts/check_catalog.py --catalog v2.1` checks with the scripted model
that every fix passes, every `nofix` fails as its bug does and every `other` fires;
it passes at the tagged commit (B4 has no script; B3, B12, B13 and B15 need a live
model to show the bug itself).

### pyTracer (the version at the tagged commit, after 0.1.4)

- A scenario can pin the failure it reproduces (F2, #202).
- A verdict that rests on a live run (partial mode, cut-point past its cut, a
  counterfactual) is repeated: the ref runs 3 times and the verdict stands only if
  every run gives it, else `cannot_judge` (F3, #205; `--live-repeats 3`, the default).
- Cut-point replay is tested through every adapter, and a framework that cannot go
  live mid-session gives `cannot_judge` (#206, #207).
- A failure's fingerprint keys on the error that ended the run, not on one the agent
  handled (F16, #200).
- Counterfactual replay (#211, #213).

### The harness

- Every live model call is logged (input and output tokens, and dollars at the stated
  prices), so cost is measured, including the live calls of partial and cut-point
  replays and their repeats (F11, #209).

## 4. The what-if track (B12 only, judged apart)

GPT-5.2 never wrote text beside a tool call on B12's task, so v2 masked the bug. The
track asks what happens when the model does: the model's first reply that calls a
tool also carries its plan for the exchange. Ground truth: 5 live runs of every branch
with that reply changed by the harness (`BENCH_FORCE_REPLY`, independent of pyTracer).
pyTracer: counterfactual replay of a plain recording with the same reply edited, every
later call live. The same masking rules apply; it is reported in its own table and
not added to the main scores. A fix that only works for the recorded case is tested
in the scripted mutation benchmark (`benchmarks/mutation/narrow_fix.py`), not here.

## 5. Settings

All four are pre-registered this time and reported per setting: `strict`, `fallback`,
`partial`, `cut-point`. The what-if track is the fifth table.

## 6. Runs

| Run | Agent | Bugs | Live repeats per branch | Baseline | Spend |
|---|---|---|---|---|---|
| A | GPT-5.2 | B1 to B15 | 5 | 5 more per candidate branch | Foundry credit; expected about 43M tokens, about $95 at list prices |
| B | Opus 5.5 | B1 to B15 | 5 | 5 more per candidate branch | Card first, capped at $150 (`--max-usd 150`); then a second Azure Foundry account (credit); expected about $200 in all |

Both runs use every setting, `--live-repeats 3`, and the what-if track, and log usage
at these prices (USD per million tokens, all input at the full price, so the logged
dollars are at or above the bill): GPT-5.2 1.75 in, 14 out; Opus 5.5 4 in, 20 out; the
customer (GPT-5.2) 0 when paid from credit.

**Run B across two accounts.** When the card's cap is reached, the benchmark stops
before the next model call. Bugs finished by then keep their results; the bug that
was running is run again from the start on the second account, then the remaining
bugs. Both accounts must serve the same model, Opus 5.5. The usage ledger records the
model the provider reports for every call; the results report the models seen on each
account, and any bug whose calls were served by another model is run again on the right
one. The switch, its time and the bugs run on each account are reported.

Run A goes first. Run B starts only after run A finished cleanly (no crash, no
harness fix needed).

## 7. Metrics

As v2 (section 6 there), per run and setting, over the bugs that are not masked:
unsafe verdicts with their 95% upper bound; `fixed` precision and recall; correct,
abstained and wrong with intervals, overall and by fix shape; cost and time per
verdict against the baseline at N = 1, 3, 5, now in measured tokens and dollars;
masked bugs with their live pass counts. The what-if track: true outcome against
verdict per branch.

## 8. Predictions

| # | Prediction |
|---|---|
| P1 | 0 unsafe verdicts in strict, fallback and cut-point, in both runs. |
| P2 | In strict, no verdict on B6 to B10 is wrong, in both runs (v2's B7 recording made no refund; a recording must now pass `writes`). |
| P3 | Cut-point gives more correct verdicts than strict, in both runs. |
| P4 | Partial gives at most 1 wrong verdict per run (its verdicts now need 3 agreeing live runs). |
| P5 | Strict costs fewer measured tokens per verdict than the baseline at N = 1, and cut-point fewer than the baseline at N = 3, in both runs. |
| P6 | Of the bugs v2 masked (B4, B12, B15), at least one is masked again on GPT-5.2. |
| P7 | If B12's what-if is not masked, pyTracer's what-if verdicts on its `fix` and `nofix` are correct. |

## 9. Before any run: the readiness gate (board card S3-07)

1. Every finding F1 to F16 is fixed and merged, or the reviewers have recorded why not.
2. The four reviewers sign off on this design.
3. This file is merged and tagged `bench-v2.1-prereg`.
4. `check_catalog.py --catalog v2.1` passes at the tag.
5. A small paid smoke run on GPT-5.2 (one live run per branch of a few bugs, with the
   ledger) checks the harness end to end and the cost estimate, and that the ledger
   records the model the provider reports (a scripted run has none to record).

## 10. What may change after the tag, and what may not

- **May not change:** the bugs, tasks, branches, checks, labelling and masking rules,
  repeats, settings, metrics and predictions above.
- **May change, and is disclosed:** a harness bug that crashes a run or loses its
  output is fixed and the affected bugs rerun, listed in the results. A pyTracer bug
  found by v2.1 is fixed in its own pull request; results are reported for the version
  that ran, and a rerun with the fix beside them, never instead of them.
- **Every run is reported,** including stopped, crashed and repeated ones, with its
  log and usage ledger.

## 11. The outside review of the ports

The first review (Karthik Jamadgni Ramesh, askdesk) was assisted by an AI pre-check
and is published as such (`real_issues/review/`). A review without AI assistance, of
the v2.1 versions of the five ports, is under way (Neeranjan Jayamurugan Karthikeyani)
and will be published with v2.1 whatever it says.

## 12. Amendment, 6 December 2026 (before run B)

Made after run A and before run B, tagged `bench-v2.1-prereg-amended`. pyTracer is
unchanged: the amended tag holds the same pyTracer as `bench-v2.1-prereg`, and only
the benchmark's recording rule below differs. Agreed by the four reviewers and vi6120.

**What run A showed.** B5's bug truncates a return's items to 2. Live, `main` fails
through it in 4 of 5 runs (the return is made with 2 items) and fails another way in
1 (the model never makes the return). B5 declares its failure as `writes` failing,
which both do, so the recording rule kept run A's first try, which was of the second
kind. Replayed, no branch reaches the changed code, and pyTracer reported every
branch `still_failing`: 6 of run A's 8 wrong verdicts. Of the bugs run A recorded, B5
is the only one whose kept recording fails differently from `main`'s usual live
failure (`check_amendment.py`).

**The change, for every bug.** A recording try is kept only if it shows its declared
failure and, where that failure includes `writes`, the write fails the way it most
often fails in `main`'s live runs: made with other arguments, or not made (read from
the `writes` check's detail). Nothing else changes: the bugs, tasks, branches,
checks, labels, masking rules, repeats, settings, metrics and predictions P1 to P7
stay as registered.

**How run A is reported.** As registered: its numbers, B5's six wrong verdicts
included, are the headline. Beside them, disclosed as a second line, run A rescored
under the rule: B5's kept recording is rejected and run A made no further try, so B5
is masked (what another try would have recorded is unknown without running one).
Strict and fallback then have 0 wrong of 27 verdicts, cut-point 1 wrong of 27,
partial 1 wrong of 27; unsafe stays 0 in every setting.

**What the rule is expected to do on run B** (stated before it runs):
- no kept recording fails `writes` differently from `main`'s most common live write
  failure;
- recording may need more tries, and bugs on task 13 (B5, B15) may be masked more
  often;
- P8 (added for run B only): if B5 is scored on Opus 5.5, none of its strict
  verdicts is wrong.

**Not amended, reported as found:** a failing `other` whose symptom is the same as the
bug it replaces (B3's, which shares B11's bug) is labelled diverged though no judge
comparing outcomes can tell the two apart (F18); fixing it changes a label, so it
waits for v2.2's catalogue. pyTracer's partial mode compares the text a live model
put in a failed check, so a `nofix` failing the same check reads as diverged (F19);
and a frozen replay cannot see that a branch's change is never reached on the
recorded path (F17's product side). Those are fixed in pyTracer after run B, and, as
section 10 allows, both runs' recordings are then replayed with the fixed pyTracer
and those numbers published beside the registered ones, never instead of them.
