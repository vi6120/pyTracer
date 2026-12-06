# Seeded-bug verdict benchmark

## Masked by the model (not scored)

| Bug | Task | Why | Live passes |
|---|---|---|---|
| B12 | 0 | main passes live: the bug does not show on this task | main 1/1, fix 0/1, nofix 0/1, other 0/1 |

## strict

Broken branches reported fixed: **0** of 4 (95% upper bound on the unsafe rate: 60%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 4 of 6 | 67% | 22% to 96% |
| Abstained | 2 of 6 | 33% | 4% to 78% |
| Wrong | 0 of 6 | 0% | 0% to 46% |
| `fixed` precision (reported fixed, and fixed) | 1 of 1 | 100% | 2% to 100% |
| `fixed` recall (fixed, and reported fixed) | 1 of 2 | 50% | 1% to 99% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 1 | 2 | 0 | 0 |
| leaves every call unchanged | 3 | 3 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 1/1 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B1 | nofix | still_failing | 0/1 | still_failing | correct |  |
| B1 | other | diverged | 0/1 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B7 | fix | fixed | 1/1 | fixed | correct |  |
| B7 | nofix | still_failing | 0/1 | still_failing | correct |  |
| B7 | other | diverged | 0/1 | diverged | correct |  |

## fallback

Broken branches reported fixed: **0** of 4 (95% upper bound on the unsafe rate: 60%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 4 of 6 | 67% | 22% to 96% |
| Abstained | 2 of 6 | 33% | 4% to 78% |
| Wrong | 0 of 6 | 0% | 0% to 46% |
| `fixed` precision (reported fixed, and fixed) | 1 of 1 | 100% | 2% to 100% |
| `fixed` recall (fixed, and reported fixed) | 1 of 2 | 50% | 1% to 99% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 1 | 2 | 0 | 0 |
| leaves every call unchanged | 3 | 3 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 1/1 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B1 | nofix | still_failing | 0/1 | still_failing | correct |  |
| B1 | other | diverged | 0/1 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B7 | fix | fixed | 1/1 | fixed | correct |  |
| B7 | nofix | still_failing | 0/1 | still_failing | correct |  |
| B7 | other | diverged | 0/1 | diverged | correct |  |

## partial

The model runs live here, so these verdicts are not frozen results.

Broken branches reported fixed: **0** of 4 (95% upper bound on the unsafe rate: 60%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 0 of 6 | 0% | 0% to 46% |
| Abstained | 6 of 6 | 100% | 54% to 100% |
| Wrong | 0 of 6 | 0% | 0% to 46% |
| `fixed` precision (reported fixed, and fixed) | 0 of 0 | - | 0% to 100% |
| `fixed` recall (fixed, and reported fixed) | 0 of 2 | 0% | 0% to 84% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 0 | 3 | 0 | 0 |
| leaves every call unchanged | 3 | 0 | 3 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 1/1 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B1 | nofix | still_failing | 0/1 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (still failing x2, diverged x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B1 | other | diverged | 0/1 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have (it ran live). 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B7 | fix | fixed | 1/1 | cannot_judge | abstained | The branch calls tool 'return_delivered_order_items' with arguments the recording does not have (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B7 | nofix | still_failing | 0/1 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B7 | other | diverged | 0/1 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (diverged x2, cannot reproduce x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |

## cut-point

From the first call that left the recording these runs are live, tools included, so those verdicts are not frozen results. Added after the pre-registration and reported apart.

Broken branches reported fixed: **0** of 4 (95% upper bound on the unsafe rate: 60%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 5 of 6 | 83% | 36% to 100% |
| Abstained | 1 of 6 | 17% | 0% to 64% |
| Wrong | 0 of 6 | 0% | 0% to 46% |
| `fixed` precision (reported fixed, and fixed) | 1 of 1 | 100% | 2% to 100% |
| `fixed` recall (fixed, and reported fixed) | 1 of 2 | 50% | 1% to 99% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 2 | 1 | 0 | 0 |
| leaves every call unchanged | 3 | 3 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 1/1 | cannot_judge | abstained | Cut-point replay cannot judge this run: before it left its recording at tool 'get_order_details', tool 'cancel_pending_order' was served from the recording and never ran, so the live run after the cut started from a state the recording does not describe. Re-record the scenario on this branch to judge it. |
| B1 | nofix | still_failing | 0/1 | still_failing | correct |  |
| B1 | other | diverged | 0/1 | diverged | correct | Cut-point replay: the branch left its recording at tool 'cancel_pending_order' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B7 | fix | fixed | 1/1 | fixed | correct |  |
| B7 | nofix | still_failing | 0/1 | still_failing | correct |  |
| B7 | other | diverged | 0/1 | diverged | correct |  |

## Baseline: rerun the branch live N times

The obvious alternative: run the branch live N times and call it fixed if most runs pass. Its runs are separate from the ground truth; for N below 5 every subset of the 5 runs is scored and averaged. It cannot tell a new failure from the same one, so a failing `other` branch counts as wrong for it. pyTracer's cost is its recording, shared by the three branches, plus each replay and the model calls it made live (a strict replay makes none; cut-point and partial do, repeats included), as the usage ledger measured them. Tokens include the simulated customer's.

| Method | Verdicts | Correct | Abstained | Wrong | Unsafe | Tokens per verdict | Minutes per verdict | USD per verdict |
|---|---|---|---|---|---|---|---|---|
| pyTracer strict | 6 | 4 | 2 | 0 | 0 | 14,144 | 0.3 | 0.0287 |
| pyTracer cut-point | 6 | 5 | 1 | 0 | 0 | 17,906 | 0.3 | 0.0361 |
| rerun live, N = 1 | 6 | 4.0 | 0 | 2.0 | 0.0 | 45,525 | 0.5 | 0.0921 |

## What-if scenarios (counterfactual replay, judged apart)

Each changes the model's first reply that calls a tool. Ground truth: live runs of every branch with that reply changed by the harness. pyTracer: counterfactual replay of a plain recording with the same reply edited and every later call live.

| Bug | What if | Live passes under it | Branch | True outcome | pyTracer | Result |
|---|---|---|---|---|---|---|
| B12 | the model writes its plan beside its first tool call | main 1/1, fix 1/1, nofix 1/1, other 0/1 | | | | main passes live: the bug does not show on this task |
