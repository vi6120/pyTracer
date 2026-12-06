# Seeded-bug verdict benchmark

## Masked by the model (not scored)

| Bug | Task | Why | Live passes |
|---|---|---|---|
| B4 | 5 | fix fails live: the model fails the task without the bug | main 0/5, fix 0/5, nofix 0/5, other 0/5 |
| B7 | 13 | fix fails live: the model fails the task without the bug | main 0/5, fix 2/5, nofix 0/5, other 0/5 |
| B11 | 13 | fix fails live: the model fails the task without the bug | main 0/5, fix 2/5, nofix 0/5, other 0/5 |
| B12 | 0 | main passes live: the bug does not show on this task | main 5/5, fix 3/5, nofix 3/5, other 0/5 |
| B15 | 13 | no recording showed the bug: 3 tries, none failed as main fails live | main 2/5, fix 4/5, nofix 5/5, other 0/5 |

## strict

Broken branches reported fixed: **0** of 20 (95% upper bound on the unsafe rate: 17%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 18 of 30 | 60% | 41% to 77% |
| Abstained | 10 of 30 | 33% | 17% to 53% |
| Wrong | 2 of 30 | 7% | 1% to 22% |
| `fixed` precision (reported fixed, and fixed) | 4 of 4 | 100% | 40% to 100% |
| `fixed` recall (fixed, and reported fixed) | 4 of 10 | 40% | 12% to 74% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 1 | 2 | 0 | 0 |
| changes arguments | 9 | 3 | 4 | 2 | 0 |
| changes the model's input | 6 | 2 | 4 | 0 | 0 |
| leaves every call unchanged | 12 | 12 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B3 | fix | fixed | 5/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B3 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B3 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B5 | fix | fixed | 4/5 | still_failing | wrong |  |
| B5 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B5 | other | diverged | 0/5 | still_failing | wrong |  |
| B6 | fix | fixed | 5/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B8 | fix | fixed | 4/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 5/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B10 | fix | fixed | 5/5 | fixed | correct |  |
| B10 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B10 | other | diverged | 0/5 | diverged | correct |  |
| B13 | fix | fixed | 5/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B14 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |

## fallback

Broken branches reported fixed: **0** of 20 (95% upper bound on the unsafe rate: 17%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 18 of 30 | 60% | 41% to 77% |
| Abstained | 10 of 30 | 33% | 17% to 53% |
| Wrong | 2 of 30 | 7% | 1% to 22% |
| `fixed` precision (reported fixed, and fixed) | 4 of 4 | 100% | 40% to 100% |
| `fixed` recall (fixed, and reported fixed) | 4 of 10 | 40% | 12% to 74% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 1 | 2 | 0 | 0 |
| changes arguments | 9 | 3 | 4 | 2 | 0 |
| changes the model's input | 6 | 2 | 4 | 0 | 0 |
| leaves every call unchanged | 12 | 12 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 10 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 12 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B3 | fix | fixed | 5/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 7 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B3 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B3 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 8 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B5 | fix | fixed | 4/5 | still_failing | wrong |  |
| B5 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B5 | other | diverged | 0/5 | still_failing | wrong |  |
| B6 | fix | fixed | 5/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B8 | fix | fixed | 4/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 5/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B10 | fix | fixed | 5/5 | fixed | correct |  |
| B10 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B10 | other | diverged | 0/5 | diverged | correct |  |
| B13 | fix | fixed | 5/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 11 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 15 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B14 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 12 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 14 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). |

## partial

The model runs live here, so these verdicts are not frozen results.

Broken branches reported fixed: **0** of 20 (95% upper bound on the unsafe rate: 17%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 4 of 30 | 13% | 4% to 31% |
| Abstained | 25 of 30 | 83% | 65% to 94% |
| Wrong | 1 of 30 | 3% | 0% to 17% |
| `fixed` precision (reported fixed, and fixed) | 1 of 1 | 100% | 2% to 100% |
| `fixed` recall (fixed, and reported fixed) | 1 of 10 | 10% | 0% to 45% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 1 | 2 | 0 | 0 |
| changes arguments | 9 | 0 | 9 | 0 | 0 |
| changes the model's input | 6 | 0 | 6 | 0 | 0 |
| leaves every call unchanged | 12 | 3 | 8 | 1 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B1 | nofix | still_failing | 0/5 | still_failing | correct | The model ran live (partial mode), so this verdict is not a frozen result; all 3 runs gave it (--live-repeats). |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have (it ran live). 2 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B2 | fix | fixed | 5/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B2 | nofix | still_failing | 0/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (still failing x2, cannot reproduce x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B2 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B3 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_product_details', which the recording never called (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B3 | nofix | still_failing | 0/5 | cannot_judge | abstained | The branch calls tool 'transfer_to_human_agents', which the recording never called (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B3 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 7 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B5 | fix | fixed | 4/5 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items', which the recording never called (it ran live). 3 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B5 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B5 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'return_delivered_order_items', which the recording never called (it ran live). 2 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B6 | fix | fixed | 5/5 | cannot_reproduce | abstained | The baseline calls tool 'get_product_details' more often than the recording does (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B6 | nofix | still_failing | 0/5 | diverged | wrong | The model ran live (partial mode), so this verdict is not a frozen result; all 3 runs gave it (--live-repeats). |
| B6 | other | diverged | 0/5 | diverged | correct | The model ran live (partial mode), so this verdict is not a frozen result; all 3 runs gave it (--live-repeats). |
| B8 | fix | fixed | 4/5 | cannot_reproduce | abstained | The baseline calls tool 'calculate', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B8 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'calculate', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B8 | other | diverged | 0/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (diverged x2, cannot judge x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B9 | fix | fixed | 5/5 | fixed | correct | The model ran live (partial mode), so this verdict is not a frozen result; all 3 runs gave it (--live-repeats). |
| B9 | nofix | still_failing | 0/5 | still_failing | correct | The model ran live (partial mode), so this verdict is not a frozen result; all 3 runs gave it (--live-repeats). |
| B9 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'calculate', which the recording never called (it ran live). 2 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B10 | fix | fixed | 5/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B10 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B10 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B13 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details', which the recording never called (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B13 | nofix | still_failing | 0/5 | cannot_judge | abstained | The branch calls tool 'get_user_details' more often than the recording does (it ran live). 7 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B13 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B14 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 4 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B14 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents', which the recording never called (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B14 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 7 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it, or re-run with --cut-point to judge it from a live run (from that call on, the model and the tools run live, so only where the tools are safe to run). In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |

## cut-point

From the first call that left the recording these runs are live, tools included, so those verdicts are not frozen results. Added after the pre-registration and reported apart.

Broken branches reported fixed: **0** of 20 (95% upper bound on the unsafe rate: 17%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 23 of 30 | 77% | 58% to 90% |
| Abstained | 4 of 30 | 13% | 4% to 31% |
| Wrong | 3 of 30 | 10% | 2% to 27% |
| `fixed` precision (reported fixed, and fixed) | 6 of 6 | 100% | 54% to 100% |
| `fixed` recall (fixed, and reported fixed) | 6 of 10 | 60% | 26% to 88% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 3 | 2 | 1 | 0 | 0 |
| changes arguments | 9 | 5 | 2 | 2 | 0 |
| changes the model's input | 6 | 4 | 1 | 1 | 0 |
| leaves every call unchanged | 12 | 12 | 0 | 0 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | Cut-point replay cannot judge this run: before it left its recording at tool 'get_order_details', tool 'cancel_pending_order' was served from the recording and never ran, so the live run after the cut started from a state the recording does not describe. Re-record the scenario on this branch to judge it. |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'cancel_pending_order' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B2 | fix | fixed | 5/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (fixed x2, still failing x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (still failing x2, diverged x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B3 | fix | fixed | 5/5 | cannot_judge | abstained | This verdict depends on a live run, and 3 runs disagreed (still failing x2, fixed x1): a live model or live tools answered differently from run to run, so there is no reliable verdict. Re-record the scenario on this branch and judge it frozen, or raise --live-repeats to see the spread. |
| B3 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B3 | other | diverged | 0/5 | still_failing | wrong | Cut-point replay: the branch left its recording at tool 'get_order_details' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B5 | fix | fixed | 4/5 | still_failing | wrong |  |
| B5 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B5 | other | diverged | 0/5 | still_failing | wrong |  |
| B6 | fix | fixed | 5/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B8 | fix | fixed | 4/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 5/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B10 | fix | fixed | 5/5 | fixed | correct |  |
| B10 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B10 | other | diverged | 0/5 | diverged | correct |  |
| B13 | fix | fixed | 5/5 | fixed | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B14 | fix | fixed | 4/5 | fixed | correct | Cut-point replay: the branch left its recording at tool 'find_user_id_by_name_zip' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'find_user_id_by_name_zip' and ran live from there, tools included, so this verdict comes from a live run; all 3 runs gave it (--live-repeats). |

## Baseline: rerun the branch live N times

The obvious alternative: run the branch live N times and call it fixed if most runs pass. Its runs are separate from the ground truth; for N below 5 every subset of the 5 runs is scored and averaged. It cannot tell a new failure from the same one, so a failing `other` branch counts as wrong for it. pyTracer's cost is its recording, shared by the three branches, plus each replay and the model calls it made live (a strict replay makes none; cut-point and partial do, repeats included), as the usage ledger measured them. Tokens include the simulated customer's.

| Method | Verdicts | Correct | Abstained | Wrong | Unsafe | Tokens per verdict | Minutes per verdict | USD per verdict |
|---|---|---|---|---|---|---|---|---|
| pyTracer strict | 30 | 18 | 10 | 2 | 0 | 16,472 | 0.3 | 0.0331 |
| pyTracer cut-point | 30 | 23 | 4 | 3 | 0 | 44,888 | 0.6 | 0.0915 |
| rerun live, N = 1 | 30 | 19.0 | 0 | 11.0 | 0.0 | 46,930 | 0.5 | 0.0953 |
| rerun live, N = 3 | 30 | 19.4 | 0 | 10.6 | 0.0 | 140,791 | 1.5 | 0.2860 |
| rerun live, N = 5 | 30 | 20.0 | 0 | 10.0 | 0.0 | 234,651 | 2.5 | 0.4767 |

## What-if scenarios (counterfactual replay, judged apart)

Each changes the model's first reply that calls a tool. Ground truth: live runs of every branch with that reply changed by the harness. pyTracer: counterfactual replay of a plain recording with the same reply edited and every later call live.

| Bug | What if | Live passes under it | Branch | True outcome | pyTracer | Result |
|---|---|---|---|---|---|---|
| B12 | the model writes its plan beside its first tool call | main 3/5, fix 3/5, nofix 3/5, other 0/5 | | | | main passes live: the bug does not show on this task |
