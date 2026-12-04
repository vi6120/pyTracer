# Outside review of the five ported bugs (B11 to B15)

The pre-registration asked someone with no link to pyTracer to check that each ported
bug is faithful to its original issue and fix. These are the review's files,
unchanged.

| File | What it is |
|---|---|
| [`briefing.md`](briefing.md) | The briefing the reviewer received |
| [`answers-karthik-jamadgni-ramesh.md`](answers-karthik-jamadgni-ramesh.md) | His verdicts, with his disclosure of how he worked |
| [`ai-precheck.md`](ai-precheck.md) | The AI assistant's pre-check he read before answering |

**Verdicts:** B11, B12, B14 and B15 faithful; B13 partly faithful (the same effect, a
different cause). The reviewer is Karthik Jamadgni Ramesh (askdesk).

**How independent it is.** He used an AI assistant that had first drafted its own
pre-check of the ports, on a pyTracer contributor's laptop; his five verdicts match the
pre-check's. He chose B11 to B14 himself and adopted the pre-check's B15 verdict and
notes. A recheck of B15 without the pre-check was requested and declined for lack of
time. A review with no AI assistance is under way for the next benchmark version.

**What changed after it.** The briefing described B11's real fix as returning the error
as a structured result, following the pull request's title; the merged code re-raises
the error and the SDK's default handler gives the model the error as text. The reviewer
corrected this in his copy before answering. Our briefing for later reviews has the
corrected wording, asks reviewers to work without an AI assistant, and asks how they
know the person who asked them. The ports themselves are unchanged, as the
pre-registration requires; the review's suggestions for B13 and B14 are planned for the
next benchmark version.
