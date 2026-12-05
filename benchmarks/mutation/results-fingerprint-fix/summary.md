# Scripted mutation benchmark

70 mechanical mutants of the agent's glue, 6 scripted scenarios, 220 cases (a mutant that a scenario shows), 52 mutants shown by at least one scenario, 18 shown by none (survivors). No model was called: the model and the customer reply from fixed scripts. Took 84 minutes.

This tests pyTracer's verdict logic on many bug shapes. It is not a measure of live-model behaviour; see the seeded-bug benchmark for that.

## strict

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 527 of 660 | 80% | 77% to 83% |
| Abstained | 133 of 660 | 20% | 17% to 23% |
| Wrong | 0 of 660 | 0% | 0% to 1% |
| `fixed` precision (reported fixed, and fixed) | 173 of 173 | 100% | 98% to 100% |
| `fixed` recall (fixed, and reported fixed) | 173 of 220 | 79% | 73% to 84% |

Unsafe (reported `fixed`, not fixed): 0 of 660 verdicts (95% interval 0% to 1%), in 0 of 52 mutants.

| Branch | Correct | Abstained | Wrong |
|---|---|---|---|
| fix | 173 | 47 | 0 |
| nofix | 220 | 0 | 0 |
| other | 134 | 86 | 0 |

| Operator | Cases | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| drop dict entry | 24 | 68 | 4 | 0 | 0 |
| drop element | 6 | 6 | 12 | 0 | 0 |
| drop not | 6 | 16 | 2 | 0 | 0 |
| empty string | 65 | 168 | 27 | 0 | 0 |
| flip comparison | 9 | 20 | 7 | 0 | 0 |
| negate condition | 32 | 83 | 13 | 0 | 0 |
| remove statement | 76 | 164 | 64 | 0 | 0 |
| swap exception | 2 | 2 | 4 | 0 | 0 |

## fallback

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 559 of 660 | 85% | 82% to 87% |
| Abstained | 101 of 660 | 15% | 13% to 18% |
| Wrong | 0 of 660 | 0% | 0% to 1% |
| `fixed` precision (reported fixed, and fixed) | 180 of 180 | 100% | 98% to 100% |
| `fixed` recall (fixed, and reported fixed) | 180 of 220 | 82% | 76% to 87% |

Unsafe (reported `fixed`, not fixed): 0 of 660 verdicts (95% interval 0% to 1%), in 0 of 52 mutants.

| Branch | Correct | Abstained | Wrong |
|---|---|---|---|
| fix | 180 | 40 | 0 |
| nofix | 220 | 0 | 0 |
| other | 159 | 61 | 0 |

| Operator | Cases | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| drop dict entry | 24 | 69 | 3 | 0 | 0 |
| drop element | 6 | 6 | 12 | 0 | 0 |
| drop not | 6 | 16 | 2 | 0 | 0 |
| empty string | 65 | 178 | 17 | 0 | 0 |
| flip comparison | 9 | 24 | 3 | 0 | 0 |
| negate condition | 32 | 89 | 7 | 0 | 0 |
| remove statement | 76 | 175 | 53 | 0 | 0 |
| swap exception | 2 | 2 | 4 | 0 | 0 |

## partial

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 559 of 660 | 85% | 82% to 87% |
| Abstained | 99 of 660 | 15% | 12% to 18% |
| Wrong | 2 of 660 | 0% | 0% to 1% |
| `fixed` precision (reported fixed, and fixed) | 180 of 180 | 100% | 98% to 100% |
| `fixed` recall (fixed, and reported fixed) | 180 of 220 | 82% | 76% to 87% |

Unsafe (reported `fixed`, not fixed): 0 of 660 verdicts (95% interval 0% to 1%), in 0 of 52 mutants.

| Branch | Correct | Abstained | Wrong |
|---|---|---|---|
| fix | 180 | 39 | 1 |
| nofix | 220 | 0 | 0 |
| other | 159 | 60 | 1 |

| Operator | Cases | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| drop dict entry | 24 | 69 | 3 | 0 | 0 |
| drop element | 6 | 6 | 12 | 0 | 0 |
| drop not | 6 | 16 | 2 | 0 | 0 |
| empty string | 65 | 178 | 15 | 2 | 0 |
| flip comparison | 9 | 24 | 3 | 0 | 0 |
| negate condition | 32 | 89 | 7 | 0 | 0 |
| remove statement | 76 | 175 | 53 | 0 | 0 |
| swap exception | 2 | 2 | 4 | 0 | 0 |

## cut-point

| Verdicts | Count | Share | 95% interval |
|---|---|---|---|
| Correct | 622 of 660 | 94% | 92% to 96% |
| Abstained | 38 of 660 | 6% | 4% to 8% |
| Wrong | 0 of 660 | 0% | 0% to 1% |
| `fixed` precision (reported fixed, and fixed) | 204 of 204 | 100% | 98% to 100% |
| `fixed` recall (fixed, and reported fixed) | 204 of 220 | 93% | 88% to 96% |

Unsafe (reported `fixed`, not fixed): 0 of 660 verdicts (95% interval 0% to 1%), in 0 of 52 mutants.

| Branch | Correct | Abstained | Wrong |
|---|---|---|---|
| fix | 204 | 16 | 0 |
| nofix | 220 | 0 | 0 |
| other | 198 | 22 | 0 |

| Operator | Cases | Correct | Abstained | Wrong | Unsafe |
|---|---|---|---|---|---|
| drop dict entry | 24 | 72 | 0 | 0 | 0 |
| drop element | 6 | 18 | 0 | 0 | 0 |
| drop not | 6 | 17 | 1 | 0 | 0 |
| empty string | 65 | 180 | 15 | 0 | 0 |
| flip comparison | 9 | 21 | 6 | 0 | 0 |
| negate condition | 32 | 91 | 5 | 0 | 0 |
| remove statement | 76 | 219 | 9 | 0 | 0 |
| swap exception | 2 | 4 | 2 | 0 | 0 |

## Wrong verdicts

- M017-cancel-timeout partial fix: reported `still_failing`, truly `fixed`
- M017-cancel-timeout partial other: reported `still_failing`, truly `diverged`

## Survivors (no scenario shows them)

- M003
- M004
- M005
- M026
- M028
- M030
- M031
- M032
- M040
- M045
- M046
- M047
- M048
- M052
- M053
- M054
- M060
- M061

## Not judged: the agent's process crashed before it could be checked

None.
