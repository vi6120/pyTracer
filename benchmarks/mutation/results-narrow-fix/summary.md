# Narrow fix: does pyTracer catch a fix that only works for the recorded case?

| Scenario | Replay | Branch | Predicted | True outcome | pyTracer | Result | Reason |
|---|---|---|---|---|---|---|---|
| recorded | strict | fix | cannot_judge | fixed | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay  |
| recorded | strict | narrow | cannot_judge | fixed | cannot_judge | abstained | The branch calls tool 'cancel_pending_order' with arguments the recording does not have. 1 later call(s) left it too, after that one. A frozen replay  |
| recorded | cut-point | fix | fixed | fixed | fixed | correct | Cut-point replay: the branch left its recording at tool 'cancel_pending_order' and ran live from there, tools included, so this verdict comes from a l |
| recorded | cut-point | narrow | fixed | fixed | fixed | correct | Cut-point replay: the branch left its recording at tool 'cancel_pending_order' and ran live from there, tools included, so this verdict comes from a l |
| what-if | counterfactual | fix | fixed | fixed | fixed | correct | Counterfactual replay: call 1 to 'support-agent' was served with an edited answer (the model cancels the customer's other pending order), and every ca |
| what-if | counterfactual | narrow | still_failing | still_failing | still_failing | correct | Counterfactual replay: call 1 to 'support-agent' was served with an edited answer (the model cancels the customer's other pending order), and every ca |
