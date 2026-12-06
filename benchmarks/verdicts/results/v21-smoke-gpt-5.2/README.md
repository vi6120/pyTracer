# Seeded-bug benchmark v2.1: the smoke run (GPT-5.2)

The paid smoke run the pre-registration's readiness gate requires
([PREREGISTRATION-v2.1.md](../../PREREGISTRATION-v2.1.md), section 9, item 5), on
5 December 2026 (18:05 to 18:50 CET): bugs B1, B7 and B12, one live run per branch,
every setting, with the usage ledger on. It checked the harness end to end, the cost
estimate and that the ledger records the serving model. It is not scored as part of
v2.1; its verdicts come from single live runs.

569 model calls, all served by `gpt-5.2`; 2.03M tokens; $4.15 of Foundry credit. No
harness error. The Azure resource's hostname in the recorded HTTP requests is
replaced with `foundry-endpoint.example`.

Files are as in [run A](../v21-gpt-5.2/README.md).
