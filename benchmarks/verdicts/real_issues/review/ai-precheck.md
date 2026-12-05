# Answers: five ported bugs checked against their real issues

**Read this first.** This review was done by Claude (an AI assistant) working in the
`pytracer-validation-code` checkout, at the request of someone working on pyTracer.
Earlier sessions in this workspace worked on pyTracer validation code. **So this is
not an independent review and should not be published as "an outside reviewer".**
Use it as a pre-check before the real outside review. I did not look at any
benchmark results or any of the agent's code in this repository. I used only the
briefing, the five issues, and the five merged fix PRs (diffs read on 2026-11-28).

## Summary table

| Bug | Same mechanism? | Same fix? | Fair variants? | Verdict | Why |
|---|---|---|---|---|---|
| B11 | Faithful | Faithful | Faithful | **Faithful** | An upstream service error is raised past the agent loop instead of reaching the model, which is the issue's mechanism. In both cases the fix sends the error to the model as text. The briefing describes the merged fix inaccurately (see notes). |
| B12 | Faithful | Faithful | Faithful | **Faithful** | Assistant text is removed from history only when the message carries tool calls, which is item 1 exactly. The real PR also fixed item 6 (JSON-serialising arguments). That is fine to leave out, since only item 1 was ported. |
| B13 | Partly faithful | Faithful | Faithful | **Partly faithful** | The effect matches: the caller gets `""` instead of a real result. The cause does not. The original read the result from the wrong place, so any early-terminating tool lost its output. The port hard-codes a tool name. |
| B14 | Faithful | Faithful (in effect) | Faithful | **Faithful** | This is the same truthy `"{}"` default stopping the `or` fallback, in nearly the same code. The port's fix removes the lookup, while the real fix drops the default. Both have the same effect, but the literal one-token fix would mirror the PR more closely. |
| B15 | Faithful (effect), simplified (code path) | Faithful | Faithful | **Faithful** | In both, prompt-assembly code silently leaves the user's system prompt out of what the model sees, and the model works without its policy. The original lost it through a template with no `{context}` slot; the port slices it off. In both, the fix restores the prompt. |

## Notes per bug

### B11 (openai-agents-python#879 → #2598)

- **The issue.** A non-2xx reply from an MCP tool's upstream service raised
  `AgentsException` and stopped the run. The expected behaviour was an error result
  the model could act on. The port's trigger (`502 Bad Gateway`) and its effect
  (the run ends, the model never sees the error) both match.
- **Correction to the briefing.** The briefing says the real fix will "return the
  error as a structured result instead of raising". That is what the PR's title and
  description say, but **not what the merged diff does**. The merged code catches
  `McpError`, logs a warning and **re-raises** it, no longer wrapped in
  `AgentsException`. `FunctionTool`'s default `failure_error_function` then turns it
  into an error string for the model. The net effect is the same (the model receives
  the error as text), so the port's fix is still faithful. Please reword the briefing
  so it matches the merged code.
- **Scope difference, for the record.** After the real fix, exceptions other than
  `McpError` still end the run. The port's fix sends every error to the model.
  For this trigger the two behave the same.
- **Condition.** The bug picks out the error by matching `"upstream"` in the message,
  where the original picked it out by exception type. That is an acceptable stand-in.
  The cosmetic `.find(...) >= 0` is the same condition.
- **Other.** Stripping `#` from order ids is a different bug, and it fires on every
  order call. Fair.

### B12 (llama_index#21124 item 1 → #21180)

- Faithful port. The real serializer returned only the tool-call items whenever tool
  calls were present, and the port sets `content=None` under the same condition. The
  real fix adds the text back when it is non-empty, which is what passing the history
  through unchanged does.
- **Worth checking (this is about whether the bug can fail, not about faithfulness).**
  The issue describes a *quality* loss, not a crash. The bug only does anything when
  the model actually writes text alongside its tool calls, and many models usually
  don't. Make sure the captured failure really depends on the dropped text.
- **Cosmetic.** `is not None and m.tool_calls` has the same truthiness as
  `getattr(..., None)`. Same bug.
- **Other.** Dropping the customer's first message is a different bug. Fair.

### B13 (openai-agents-python#2110 → #2112)

- **Why it is only partly faithful.** In the original, `as_tool` built its result
  with `ItemHelpers.text_message_outputs(new_items)`, which collects only assistant
  *text messages*. When a tool stopped early (`ToolsToFinalOutputResult`,
  `stop_on_first_tool`, `StopAtTools`), there were none, so the result was `""`. It
  was a **wrong-source extraction**, and it depended on the *shape* of the output,
  not on which tool ran. The port's `"" if name == "get_order_details"` gives the same
  effect, but the cause is a hard-coded tool name. The briefing's own note says this
  openly, which is good.
- **How to make it more faithful.** Make the bug depend on the form of the result,
  not the tool's name. For example, keep only results that are plain text and return
  `""` for structured ones (`result if isinstance(result, str) else ""`), or read a
  field of the result that is empty for this tool. This only works if
  `get_order_details` returns something structured in this agent, which I have not
  checked. If it does, this would mirror "extract text only, lose the real output",
  and the fix (pass the actual result through) would match `return
  output.final_output` even more closely.
- **Fix.** Passing the result through matches the real fix, which returns the
  agent's actual output instead of the extracted text. Faithful.
- **Variants.** The cosmetic is the same condition. The other variant (wrong
  cancellation reason) is a different bug, but see the general note on whether
  it is reached.

### B14 (crewAI#5275 → #5415)

- The closest port of the five. `args.get("arguments", "{}") or args` mirrors
  `func_info.get("arguments", "{}") or tool_call.get("input", {})`. The truthy
  default short-circuits the fallback, `json.loads("{}")` gives `{}`, and the tool
  runs with no arguments.
- **Difference.** In crewAI the bug fired only for Bedrock-format calls, which have
  no `function` wrapper. In the port it fires on every call. That is fine for a port.
- **Suggestion.** The real PR is a one-token change: it removes the default. If the
  port's fix were the literal `args.get("arguments") or args`, the bug→fix diff would
  match the PR exactly, and the fix would still work, since the lookup returns `None`
  and falls back to `args`. Removing the lookup works just as well. It is only a less
  literal mirror of the PR.
- **Variants.** `"{" + "}"` is the same string, so the same bug. The other variant
  (exchange items paired wrongly) is a different bug, but see the general note on
  whether it is reached.

### B15 (llama_index#20872 → #20873)

- **Original.** `ReActAgent` stored `system_prompt` as `formatter.context`, but the
  default formatter used `REACT_CHAT_SYSTEM_HEADER`, which has no `{context}` slot.
  So the prompt was never rendered into what the LLM received. The fix switches to
  `CONTEXT_REACT_CHAT_SYSTEM_HEADER` when a context is set.
- **Port.** `history[1:]` removes the policy. The code path differs (a template
  choice in the original, a slice in the port), but the failure is the same. The
  prompt-building code silently leaves out the operator's system prompt, and the
  model acts without its policy. `glue.py` has no template layer, so a slice is a
  reasonable stand-in. The fix (put the policy back in first position) matches the
  real fix's effect.
- **Variants.** `history[1:][:]` is the same slice. In the other variant (tool
  results dropped), chat APIs usually *reject* an assistant tool call that has no
  matching tool message. That variant will likely show up as an API error, not as
  the agent misbehaving. It is still a real new failure, but you may want to know
  that in advance.

## General notes

1. **Can each "other" bug be reached in the task replayed for that bug?** B13-other
   only fires on a cancellation, and B14-other only fires on an exchange. If the
   task captured for B13 or B14 contains no cancellation or exchange, the "other"
   variant behaves exactly like "fix", and pyTracer cannot be expected to notice
   anything. That would make the test empty, not a pass. Please check this for all
   five. B11, B12 and B15's "other" bugs fire on almost any run, so they are not a
   concern.
2. **The cosmetic variants are fair but shallow.** Each one is a rewrite of a single
   expression, so they are certainly "the same bug". If you want a harder test of
   "not fooled by a change that fixes nothing", a restructured version would be
   stronger: for example, moving the faulty condition into a helper function, or
   moving it to the point where the result is used. This is not a faithfulness
   problem.
3. B14's note about the replaced first draw (crewAI#5460) is recorded, but I did not
   check it, because I was not asked to.

## Requested details

- **Date finished:** 2026-11-28
- **Ever worked on pyTracer's code or seen its benchmark results:** Yes. I worked
  on pyTracer validation code in earlier sessions in this workspace. I have not seen
  this benchmark's results.
- **Naming:** please do not list this as "an outside reviewer". If it is used at
  all, describe it as an AI-assisted pre-check done from inside the project.
