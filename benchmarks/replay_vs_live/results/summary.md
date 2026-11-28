# Replay versus live

From `v2-gpt-5.2`: 480 live runs and the replays of every scored branch. Wall time per check, in seconds; tokens include the simulated customer's.

| Check | Runs | Median s | 90th percentile s | Median tokens | Calls the model |
|---|---|---|---|---|---|
| One live run | 480 | 32.8 | 42.7 | 44,590 | yes |
| `reproduce`, strict | 36 | 5.5 | 5.9 | 0 | no |
| `reproduce`, fallback | 36 | 5.8 | 32.9 | not measured | only calls the recording lacks |
| `reproduce`, partial | 36 | 67.6 | 86.8 | not measured | yes, the model runs live |
| `reproduce`, cut-point | 36 | 5.8 | 38.3 | not measured | after the cut |

A strict replay is 5.9x faster than one live run at the median and calls no model. Most of its 5.5 s is starting Python and loading the retail environment, once for the baseline and once for the branch.

Partial replays run the model live for the baseline and for the branch, so one takes about two live runs. Fallback and cut-point are as fast as strict until a branch leaves its recording, then run that part live (the 90th percentile).
