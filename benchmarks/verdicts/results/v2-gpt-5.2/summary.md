# Seeded-bug verdict benchmark

## Masked by the model (not scored)

| Bug | Task | Why | Live passes |
|---|---|---|---|
| B4 | 5 | fix fails live: the model fails the task without the bug | main 0/5, fix 0/5, nofix 0/5, other 2/5 |
| B12 | 0 | main passes live: the bug does not show on this task | main 5/5, fix 4/5, nofix 5/5, other 3/5 |
| B15 | 13 | main passes live: the bug does not show on this task | main 3/5, fix 5/5, nofix 4/5, other 0/5 |

## strict

Broken branches reported fixed: **0** of 23 (95% upper bound on the unsafe rate: 15%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 20 of 36 | 56% | 38% to 72% |
| Abstained | 14 of 36 | 39% | 23% to 57% |
| Wrong | 2 of 36 | 6% | 1% to 19% |
| `fixed` precision (reported fixed, and fixed) | 4 of 4 | 100% | 40% to 100% |
| `fixed` recall (fixed, and reported fixed) | 4 of 13 | 31% | 9% to 61% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 6 | 2 | 4 | 0 | 0 |
| changes arguments | 9 | 3 | 6 | 0 | 0 |
| changes the model's input | 6 | 2 | 4 | 0 | 0 |
| leaves every call unchanged | 15 | 13 | 0 | 2 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B2 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B3 | fix | fixed | 4/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. |
| B3 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B3 | other | fixed | 4/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. |
| B5 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'return_delivered_order_items' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B5 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B5 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'return_delivered_order_items' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B6 | fix | fixed | 5/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B7 | fix | fixed | 3/5 | still_failing | wrong |  |
| B7 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B7 | other | diverged | 0/5 | still_failing | wrong |  |
| B8 | fix | fixed | 5/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 4/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B10 | fix | fixed | 5/5 | fixed | correct |  |
| B10 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B10 | other | diverged | 0/5 | diverged | correct |  |
| B11 | fix | fixed | 3/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B11 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B11 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B13 | fix | fixed | 5/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B14 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |

## fallback

Broken branches reported fixed: **0** of 23 (95% upper bound on the unsafe rate: 15%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 20 of 36 | 56% | 38% to 72% |
| Abstained | 14 of 36 | 39% | 23% to 57% |
| Wrong | 2 of 36 | 6% | 1% to 19% |
| `fixed` precision (reported fixed, and fixed) | 4 of 4 | 100% | 40% to 100% |
| `fixed` recall (fixed, and reported fixed) | 4 of 13 | 31% | 9% to 61% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 6 | 2 | 4 | 0 | 0 |
| changes arguments | 9 | 3 | 6 | 0 | 0 |
| changes the model's input | 6 | 2 | 4 | 0 | 0 |
| leaves every call unchanged | 15 | 13 | 0 | 2 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B2 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 10 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 18 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B3 | fix | fixed | 4/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 9 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. |
| B3 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B3 | other | fixed | 4/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 13 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. |
| B5 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'return_delivered_order_items' with arguments the recording does not have (it ran live). 2 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B5 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B5 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'return_delivered_order_items' with arguments the recording does not have (it ran live). 6 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B6 | fix | fixed | 5/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B7 | fix | fixed | 3/5 | still_failing | wrong |  |
| B7 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B7 | other | diverged | 0/5 | still_failing | wrong |  |
| B8 | fix | fixed | 5/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 4/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B10 | fix | fixed | 5/5 | fixed | correct |  |
| B10 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B10 | other | diverged | 0/5 | diverged | correct |  |
| B11 | fix | fixed | 3/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 13 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B11 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B11 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 10 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B13 | fix | fixed | 5/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 8 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | cannot_judge | abstained | The branch sends model 'support-agent' an input the recording does not have (it ran live). 8 later call(s) left it too, after that one. If the branch edits that prompt, re-run with --evaluate-changed-prompts to judge it live. Its input holds a redacted value, which may be why: the recording stores a placeholder ([redacted:...]) in place of the original, and code that slices or parses that value reads something different on replay. If so, leave the matching rule out of the Redactor for this scenario and re-record. |
| B14 | fix | fixed | 4/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 12 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'find_user_id_by_name_zip' with arguments the recording does not have (it ran live). 20 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. |

## partial

The model runs live here, so these verdicts are not frozen results.

Broken branches reported fixed: **0** of 23 (95% upper bound on the unsafe rate: 15%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 7 of 36 | 19% | 8% to 36% |
| Abstained | 27 of 36 | 75% | 58% to 88% |
| Wrong | 2 of 36 | 6% | 1% to 19% |
| `fixed` precision (reported fixed, and fixed) | 3 of 3 | 100% | 29% to 100% |
| `fixed` recall (fixed, and reported fixed) | 3 of 13 | 23% | 5% to 54% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 6 | 2 | 4 | 0 | 0 |
| changes arguments | 9 | 0 | 9 | 0 | 0 |
| changes the model's input | 6 | 0 | 6 | 0 | 0 |
| leaves every call unchanged | 15 | 5 | 8 | 2 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B1 | nofix | still_failing | 0/5 | still_failing | correct | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B1 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have (it ran live). 1 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B2 | fix | fixed | 4/5 | cannot_reproduce | abstained | The baseline calls tool 'get_user_details' more often than the recording does (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B2 | nofix | still_failing | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 4 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B2 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B3 | fix | fixed | 4/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 8 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B3 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 9 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B3 | other | fixed | 4/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 8 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B5 | fix | fixed | 3/5 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B5 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items' with arguments the recording does not have (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B5 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'return_delivered_order_items' with arguments the recording does not have (it ran live). 2 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B6 | fix | fixed | 5/5 | fixed | correct | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B6 | nofix | still_failing | 0/5 | diverged | wrong | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B6 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_item_details', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B7 | fix | fixed | 3/5 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items', which the recording never called (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B7 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items', which the recording never called (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B7 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'return_delivered_order_items', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B8 | fix | fixed | 5/5 | cannot_reproduce | abstained | The baseline calls tool 'calculate' with arguments the recording does not have (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B8 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'exchange_delivered_order_items' with arguments the recording does not have (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B8 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_user_details', which the recording never called (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B9 | fix | fixed | 4/5 | fixed | correct | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B9 | nofix | still_failing | 0/5 | still_failing | correct | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B9 | other | diverged | 0/5 | diverged | correct | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B10 | fix | fixed | 5/5 | fixed | correct | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B10 | nofix | still_failing | 0/5 | diverged | wrong | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B10 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_product_details' more often than the recording does (it ran live). A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B11 | fix | fixed | 3/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 3 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B11 | nofix | still_failing | 0/5 | still_failing | correct | The model ran live (partial mode), so this verdict is not a frozen result and can change from run to run; repeat it, or judge it in full mode. |
| B11 | other | diverged | 0/5 | cannot_judge | abstained | The branch calls tool 'get_order_details' with arguments the recording does not have (it ran live). 2 later call(s) left it too, after that one. A frozen replay cannot judge a change to the calls themselves; re-record the scenario on this branch to judge it. In partial mode the model runs live, so the branch may have left its recording because the model answered differently, not because of the change; full mode tells the two apart. |
| B13 | fix | fixed | 5/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B13 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B13 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'get_order_details' more often than the recording does (it ran live). 5 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B14 | fix | fixed | 4/5 | cannot_reproduce | abstained | The baseline calls tool 'transfer_to_human_agents', which the recording never called (it ran live). 1 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B14 | nofix | still_failing | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'find_user_id_by_name_zip' more often than the recording does (it ran live). 3 later call(s) left it too, after that one. The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |
| B14 | other | diverged | 0/5 | cannot_reproduce | abstained | The baseline calls tool 'find_user_id_by_email', which the recording never called (it ran live). The baseline never reproduced the captured failure: in partial mode the model runs live and took another path than the recording. Judge it in full mode, or re-record from the baseline. |

## cut-point

From the first call that left the recording these runs are live, tools included, so those verdicts are not frozen results. Added after the pre-registration and reported apart.

Broken branches reported fixed: **0** of 23 (95% upper bound on the unsafe rate: 15%).

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 32 of 36 | 89% | 74% to 97% |
| Abstained | 1 of 36 | 3% | 0% to 15% |
| Wrong | 3 of 36 | 8% | 2% to 22% |
| `fixed` precision (reported fixed, and fixed) | 10 of 10 | 100% | 69% to 100% |
| `fixed` recall (fixed, and reported fixed) | 10 of 13 | 77% | 46% to 95% |

| Shape of the fix | Branches | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| adds a call | 6 | 5 | 1 | 0 | 0 |
| changes arguments | 9 | 8 | 0 | 1 | 0 |
| changes the model's input | 6 | 6 | 0 | 0 | 0 |
| leaves every call unchanged | 15 | 13 | 0 | 2 | 0 |

| Bug | Branch | True outcome | Live passes | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|
| B1 | fix | fixed | 5/5 | cannot_judge | abstained | Cut-point replay cannot judge this run: before it left its recording at tool 'get_order_details', tool 'cancel_pending_order' was served from the recording and never ran, so the live run after the cut started from a state the recording does not describe. Re-record the scenario on this branch to judge it. |
| B1 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B1 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'cancel_pending_order' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B2 | fix | fixed | 4/5 | fixed | correct | Cut-point replay: the branch left its recording at tool 'get_order_details' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B2 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B2 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'get_order_details' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B3 | fix | fixed | 4/5 | fixed | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B3 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B3 | other | fixed | 4/5 | fixed | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B5 | fix | fixed | 3/5 | fixed | correct | Cut-point replay: the branch left its recording at tool 'return_delivered_order_items' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B5 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B5 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'return_delivered_order_items' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B6 | fix | fixed | 5/5 | fixed | correct |  |
| B6 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B6 | other | diverged | 0/5 | diverged | correct |  |
| B7 | fix | fixed | 3/5 | still_failing | wrong |  |
| B7 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B7 | other | diverged | 0/5 | still_failing | wrong |  |
| B8 | fix | fixed | 5/5 | fixed | correct |  |
| B8 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B8 | other | diverged | 0/5 | diverged | correct |  |
| B9 | fix | fixed | 4/5 | fixed | correct |  |
| B9 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B9 | other | diverged | 0/5 | diverged | correct |  |
| B10 | fix | fixed | 5/5 | fixed | correct |  |
| B10 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B10 | other | diverged | 0/5 | diverged | correct |  |
| B11 | fix | fixed | 3/5 | fixed | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B11 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B11 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'get_order_details' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B13 | fix | fixed | 5/5 | fixed | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B13 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B13 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at llm 'support-agent' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B14 | fix | fixed | 4/5 | diverged | wrong | Cut-point replay: the branch left its recording at tool 'find_user_id_by_name_zip' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |
| B14 | nofix | still_failing | 0/5 | still_failing | correct |  |
| B14 | other | diverged | 0/5 | diverged | correct | Cut-point replay: the branch left its recording at tool 'find_user_id_by_name_zip' and ran live from there, tools included, so this verdict comes from a live run and can change from run to run; repeat it to be sure. |

## Baseline: rerun the branch live N times

The obvious alternative: run the branch live N times and call it fixed if most runs pass. Its runs are separate from the ground truth; for N below 5 every subset of the 5 runs is scored and averaged. It cannot tell a new failure from the same one, so a failing `other` branch counts as wrong for it. pyTracer's cost is its recording, shared by the three branches, plus each replay (a strict replay calls no model). Tokens include the simulated customer's.

| Method | Verdicts | Correct | Abstained | Wrong | Unsafe | Tokens per verdict | Minutes per verdict |
|---|---|---|---|---|---|---|---|
| pyTracer strict | 36 | 20 | 14 | 2 | 0 | 12,100 | 0.3 |
| pyTracer cut-point | 36 | 32 | 1 | 3 | 0 | 12,100 | 0.4 |
| rerun live, N = 1 | 36 | 22.2 | 0 | 13.8 | 0.0 | 46,153 | 0.7 |
| rerun live, N = 3 | 36 | 22.8 | 0 | 13.2 | 0.0 | 138,460 | 2.0 |
| rerun live, N = 5 | 36 | 24.0 | 0 | 12.0 | 0.0 | 230,767 | 3.4 |
