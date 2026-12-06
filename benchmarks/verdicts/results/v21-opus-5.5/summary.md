# Seeded-bug verdict benchmark

## Masked by the model (not scored)

| Bug | Task | Why | Live passes |
|---|---|---|---|
| B4 | 5 | fix fails live: the model fails the task without the bug | main 0/5, fix 0/5, nofix 0/5, other 0/5 |
| B5 | 13 | fix fails live: the model fails the task without the bug | main 0/5, fix 2/5, nofix 0/5, other 0/5 |
| B7 | 13 | fix fails live: the model fails the task without the bug | main 0/5, fix 1/5, nofix 0/5, other 0/5 |
| B10 | 88 | fix fails live: the model fails the task without the bug | main 0/5, fix 2/5, nofix 0/5, other 0/5 |
| B11 | 13 | fix fails live: the model fails the task without the bug | main 0/5, fix 1/5, nofix 0/5, other 0/5 |
| B12 | 0 | main passes live: the bug does not show on this task | main 3/5, fix 4/5, nofix 3/5, other 0/5 |
| B15 | 13 | main passes live: the bug does not show on this task | main 3/5, fix 2/5, nofix 4/5, other 0/5 |

## strict

Broken branches reported fixed: **0** of 16 (95% upper bound on the unsafe rate: 21%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 14 of 24 | 58% | 37% to 78% |
| Abstained | 10 of 24 | 42% | 22% to 63% |
| Wrong | 0 of 24 | 0% | 0% to 14% |
| `fixed` precision (reported fixed, and fixed) | 3 of 3 | 100% | 29% to 100% |
| `fixed` recall (fixed, and reported fixed) | 3 of 8 | 38% | 9% to 76% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 1 | 2 | 0 | 0 |
| changes arguments | 6 | 2 | 4 | 0 | 0 |
| changes the model's input | 6 | 2 | 4 | 0 | 0 |
| leaves every call unchanged | 9 | 9 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B3 | fix | fixed | 5/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B3 | nofix | still_failing | 3/5 | still_failing | correct |  |
| B3 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B6 | fix | fixed | 4/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B8 | fix | fixed | 3/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 4/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B13 | fix | fixed | 4/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B14 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have. 2 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have. 2 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |

## fallback

Broken branches reported fixed: **0** of 16 (95% upper bound on the unsafe rate: 21%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 14 of 24 | 58% | 37% to 78% |
| Abstained | 9 of 24 | 38% | 19% to 59% |
| Wrong | 1 of 24 | 4% | 0% to 21% |
| `fixed` precision (reported fixed, and fixed) | 3 of 3 | 100% | 29% to 100% |
| `fixed` recall (fixed, and reported fixed) | 3 of 8 | 38% | 9% to 76% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 1 | 2 | 0 | 0 |
| changes arguments | 6 | 2 | 4 | 0 | 0 |
| changes the model's input | 6 | 2 | 3 | 1 | 0 |
| leaves every call unchanged | 9 | 9 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 12 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 24 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B3 | fix | fixed | 5/5 | still_failing | wrong |  |
| B3 | nofix | still_failing | 3/5 | still_failing | correct |  |
| B3 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 13 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B6 | fix | fixed | 4/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B8 | fix | fixed | 3/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 4/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B13 | fix | fixed | 4/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 9 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 10 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B14 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 13 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 11 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |

## partial

The model runs live here, so these verdicts are not frozen results.

Broken branches reported fixed: **0** of 16 (95% upper bound on the unsafe rate: 21%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 1 of 24 | 4% | 0% to 21% |
| Abstained | 22 of 24 | 92% | 73% to 99% |
| Wrong | 1 of 24 | 4% | 0% to 21% |
| `fixed` precision (reported fixed, and fixed) | 0 of 0 | - | 0% to 100% |
| `fixed` recall (fixed, and reported fixed) | 0 of 8 | 0% | 0% to 37% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 0 | 3 | 0 | 0 |
| changes arguments | 6 | 0 | 6 | 0 | 0 |
| changes the model's input | 6 | 0 | 6 | 0 | 0 |
| leaves every call unchanged | 9 | 1 | 7 | 1 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B1 | nofix | still_failing | 0/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (diverged x1, still failing x2): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B1 | other | diverged | 0/5 | cannot_reproduce | abstained | The recording does not show the failure this scenario captures: the baseline should fail no_duplicate_writes, but no_duplicate_writes passed. It recorded a different failure, so no verdict about this bug follows from it. Re-record a run that shows the bug, or correct the scenario's 'reproduces'. |
| B2 | fix | fixed | 3/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B2 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 4 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B2 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 5 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B3 | fix | fixed | 5/5 | cannot_reproduce | abstained | The baseline calls tool 'get_item_details' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B3 | nofix | still_failing | 3/5 | cannot_reproduce | abstained | The baseline calls tool 'get_item_details' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B3 | other | diverged | 0/5 | cannot_reproduce | abstained | The recording does not show the failure this scenario captures: the baseline should fail writes, but writes passed. It recorded a different failure, so no verdict about this bug follows from it. Re-record a run that shows the bug, or correct the scenario's 'reproduces'. |
| B6 | fix | fixed | 4/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (fixed x2, diverged x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B6 | nofix | still_failing | 0/5 | diverged | wrong | The model ran live (partial mode), so this verdict is not a frozen result; all 3 runs gave it (--live-repeats). |
| B6 | other | diverged | 0/5 | diverged | correct | The model ran live (partial mode), so this verdict is not a frozen result; all 3 runs gave it (--live-repeats). |
| B8 | fix | fixed | 3/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (fixed x1, cannot reproduce x1, diverged x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B8 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The recording does not show the failure this scenario captures: the baseline should fail record and pass writes, but writes failed. It recorded a different failure, so no verdict about this bug follows from it. Re-record a run that shows the bug, or correct the scenario's 'reproduces'. |
| B8 | other | diverged | 0/5 | cannot_reproduce | abstained | The recording does not show the failure this scenario captures: the baseline should fail record and pass writes, but writes failed. It recorded a different failure, so no verdict about this bug follows from it. Re-record a run that shows the bug, or correct the scenario's 'reproduces'. |
| B9 | fix | fixed | 4/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (fixed x1, cannot reproduce x1, diverged x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B9 | nofix | still_failing | 0/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (still failing x1, cannot reproduce x1, diverged x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B9 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'calculate', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B13 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'get_order_details', which the recording never called (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B13 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B13 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details', which the recording never called (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B14 | fix | fixed | 4/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B14 | nofix | still_failing | 0/5 | cannot_judge | abstained | The branch calls tool 'transfer_to_human_agents', which the recording never called (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B14 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |

## cut-point

From the first call that left the recording these runs are live, tools included, so those verdicts are not frozen results. Added after the pre-registration and reported apart.

Broken branches reported fixed: **0** of 16 (95% upper bound on the unsafe rate: 21%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 21 of 24 | 88% | 68% to 97% |
| Abstained | 2 of 24 | 8% | 1% to 27% |
| Wrong | 1 of 24 | 4% | 0% to 21% |
| `fixed` precision (reported fixed, and fixed) | 6 of 6 | 100% | 54% to 100% |
| `fixed` recall (fixed, and reported fixed) | 6 of 8 | 75% | 35% to 97% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 2 | 1 | 0 | 0 |
| changes arguments | 6 | 5 | 1 | 0 | 0 |
| changes the model's input | 6 | 5 | 0 | 1 | 0 |
| leaves every call unchanged | 9 | 9 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 3/5 | cannot_judge | abstained | Cut-point replay cannot judge this run: before it left its recording at tool 'get_order_details', tool 'cancel_pending_order' was served from the recording and never ran, so the live run after the cut started from a state the recording does not describe. Re-record the scenario on this branch to judge it. |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'cancel_pending_order' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B2 | fix | fixed | 3/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (fixed x2, diverged x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'get_order_details' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B3 | fix | fixed | 5/5 | fixed | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B3 | nofix | still_failing | 3/5 | still_failing | correct |  |
| B3 | other | diverged | 0/5 | still_failing | wrong | Cut-point replay: the branch left its recording at tool 'get_order_details' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B6 | fix | fixed | 4/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B8 | fix | fixed | 3/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 4/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B13 | fix | fixed | 4/5 | fixed | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B14 | fix | fixed | 4/5 | fixed | correct | Cut-point replay: the branch left its recording at tool 'find_user_id_by_name_zip' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'find_user_id_by_name_zip' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |

## Baseline: rerun the branch live N times

The obvious alternative: run the branch live N times and call it fixed if most runs pass. Its runs are separate from the ground truth; for N below 5 every subset of the 5 runs is scored and averaged. It cannot tell a new failure from the same one, so a failing `other` branch counts as wrong for it. pyTracer's cost is its recording, shared by the three branches, plus each replay and the model calls it made live (a strict replay makes none; cut-point and partial do, repeats included), as the usage ledger measured them. Tokens include the simulated customer's.

| Method | Verdicts | Correct | Abstained | Wrong | Unsafe | Tokens per verdict | Minutes per verdict | USD per verdict |
|---|---|---|---|---|---|---|---|---|
| pyTracer strict | 24 | 14 | 10 | 0 | 0 | 32,484 | 0.3 | 0.1361 |
| pyTracer cut-point | 24 | 21 | 2 | 1 | 0 | 88,185 | 0.7 | 0.3705 |
| rerun live, N = 1 | 24 | 14.2 | 0 | 9.8 | 0.2 | 56,333 | 0.4 | 0.2335 |
| rerun live, N = 3 | 24 | 15.7 | 0 | 8.3 | 0.0 | 168,999 | 1.3 | 0.7005 |
| rerun live, N = 5 | 24 | 16.0 | 0 | 8.0 | 0.0 | 281,665 | 2.1 | 1.1675 |

## What-if scenarios (counterfactual replay, judged apart)

Each changes the model's first reply that calls a tool. Ground truth: live runs of every branch with that reply changed by the harness. pyTracer: counterfactual replay of a plain recording with the same reply edited and every later call live.

| Bug | What if | Live passes under it | Branch | True outcome | pyTracer | Result |
|---|---|---|---|---|---|---|
| B12 | the model writes its plan beside its first tool call | main 4/5, fix 3/5, nofix 5/5, other 0/5 | | | | main passes live: the bug does not show on this task |
