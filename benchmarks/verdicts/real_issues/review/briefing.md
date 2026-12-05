# Briefing: checking five ported bugs against their real issues

Thank you for doing this. It takes about 45 minutes and needs no setup: you read
GitHub issues and short code changes, and you do not run anything.

## Why you are being asked

pyTracer is an open-source tool that tests AI agents by replaying recorded runs and
saying whether a code change fixed a captured failure. To test pyTracer fairly, its
benchmark plants bugs in a small customer-support agent and checks whether pyTracer
judges each fix correctly. Five of those bugs are copied ("ported") from real bugs
that were reported and fixed in popular agent frameworks. The five were chosen by a
rule and a random draw that were published before anyone looked at results.

We wrote the ports ourselves, so we cannot be the ones to say they are faithful. You
have no connection to pyTracer, so your judgement is independent. Whatever you
conclude will be published with the results, including any disagreement with us.

**Please do not ask us how pyTracer handles these bugs before you finish.** There
are no results yet, and your review should not depend on them.

## The agent the bugs are ported into

A support agent for a simulated online shop (from the public tau2-bench benchmark).
A customer chats with it; it looks up orders and makes changes (cancel, return,
exchange) through tools. Bugs live in one small file, `glue.py`, the code between
the language model and the tools. The parts that matter here:

```python
def call_tool(session, name, args):
    """Run a tool and give the model its result, or the error it raised."""
    try:
        return session.tool(name, args)
    except TimeoutError:
        ...                          # retry handling, not relevant here
    except Exception as exc:         # the model reads the error and recovers
        return f"Error: {exc}"


def history_for_model(history):
    """The conversation the model sees: all of it, policy first."""
    return list(history)            # history[0] is the shop's policy (the system prompt)
```

For each bug there are four versions of the agent:

- **bug**: the bug is in place;
- **fix**: the bug is fixed (the correct code above);
- **cosmetic**: the bug is still there, written slightly differently (a test that
  pyTracer is not fooled by a change that fixes nothing);
- **other**: the bug is fixed but a different bug is added (a test that pyTracer
  notices a new failure).

## What to judge for each bug

1. **Same mechanism?** Does the bug in our agent fail for the same reason as the
   original issue (not just "also a bug")?
2. **Same fix?** Does our fix correspond to what the real fix pull request changed?
3. **Fair variants?** Is the cosmetic version really the same bug, and is the
   "other" version really a different bug?

Answer each with **faithful**, **partly faithful** or **not faithful**, plus one or two
sentences on why. Anything else you notice is welcome.

---

## B11: an upstream error from a tool ends the run

- **Original issue:** [openai-agents-python#879](https://github.com/openai/openai-agents-python/issues/879), "MCP tools turn upstream HTTP errors into AgentsException, crashing the run"
- **Real fix:** [openai-agents-python#2598](https://github.com/openai/openai-agents-python/pull/2598), return the error as a structured result instead of raising
- **How we trigger it:** the first time the agent looks up an order, the order service
  behind the tool fails with `upstream order service returned 502 Bad Gateway`
  (nothing in the shop changes, so trying again is safe).
- **Bug:**
  ```python
      except Exception as exc:
          if "upstream" in str(exc):
              raise  # a failing upstream service is not the tool's error: give up
          return f"Error: {exc}"
  ```
  The error ends the whole run instead of reaching the model.
- **Fix:** the correct code: every error goes back to the model as `Error: ...`.
- **Cosmetic:** `if str(exc).find("upstream") >= 0:` (same condition).
- **Other:** errors reach the model again, but order ids lose their `#` before the
  tool is called, so lookups and changes fail.

## B12: text the model wrote alongside a tool call is dropped

- **Original issue:** [llama_index#21124](https://github.com/run-llama/llama_index/issues/21124), item 1, "Assistant text silently dropped when tool calls are present"
- **Real fix:** [llama_index#21180](https://github.com/run-llama/llama_index/pull/21180), keep the assistant text alongside the tool calls
- **Bug:**
  ```python
      return [m.model_copy(update={"content": None}) if getattr(m, "tool_calls", None) else m
              for m in history]
  ```
  When the model's message carries tool calls, its text is removed before the
  conversation is sent back to it.
- **Fix:** the correct code: the history is passed unchanged.
- **Cosmetic:** the same condition spelled out (`... is not None and m.tool_calls`).
- **Other:** text kept, but the customer's first message is dropped from the history.

## B13: the model gets an empty string instead of a tool's result

- **Original issue:** [openai-agents-python#2110](https://github.com/openai/openai-agents-python/issues/2110), an agent used as a tool returns a blank result to its caller
- **Real fix:** [openai-agents-python#2112](https://github.com/openai/openai-agents-python/pull/2112), return the tool's actual output on early termination
- **Bug:**
  ```python
          result = session.tool(name, args)
          return "" if name == "get_order_details" else result
  ```
  The order lookup runs, but the model is handed an empty string.
  *Note for your judgement:* the original is about an agent used as a tool whose
  result was lost; we ported the effect (the caller receives an empty result) onto
  the shop's order lookup tool.
- **Fix:** the correct code: the result is passed through.
- **Cosmetic:** `"" if name in ("get_order_details",) else result`.
- **Other:** results kept, but every cancellation is filed with the wrong reason.

## B14: tool arguments silently dropped

- **Original issue:** [crewAI#5275](https://github.com/crewAIInc/crewAI/issues/5275), "Bedrock tool call arguments silently dropped, tool invoked with empty input"
- **Real fix:** [crewAI#5415](https://github.com/crewAIInc/crewAI/pull/5415), which changed
  `func_info.get("arguments", "{}") or tool_call.get("input", {})` to
  `func_info.get("arguments") or tool_call.get("input", {})`: the default `"{}"` is a
  non-empty string, so the fallback to the real arguments never ran.
- **Bug:**
  ```python
      found = args.get("arguments", "{}") or args  # "{}" is truthy: never falls back
      args = json.loads(found) if isinstance(found, str) else dict(found)
  ```
  The model gives the right arguments, but the lookup finds the default `"{}"`
  first, so every tool runs with no arguments.
- **Fix:** the correct code: the arguments are passed as the model gave them. (Our
  agent has no wrapper to look under, so removing the faulty lookup does what the real
  fix's corrected lookup does: the real arguments are used.)
- **Cosmetic:** the default written as `"{" + "}"` (the same string).
- **Other:** arguments kept, but in an exchange the replacement items are paired with
  the wrong original items.
- *Note:* B14 replaced a first draw (crewAI#5460) that could not fail in this agent;
  the replacement was drawn at random by a rule fixed beforehand.

## B15: the system prompt never reaches the model

- **Original issue:** [llama_index#20872](https://github.com/run-llama/llama_index/issues/20872), "ReActAgent not including system_prompt in ReActChatFormatter"
- **Real fix:** [llama_index#20873](https://github.com/run-llama/llama_index/pull/20873), pass the system prompt into the formatter template
- **Bug:**
  ```python
      return list(history[1:])   # history[0] is the policy
  ```
  The shop's policy (the system prompt) is left out of what the model sees.
- **Fix:** the correct code: the policy stays first.
- **Cosmetic:** `history[1:][:]` (the same slice).
- **Other:** policy kept, but tool results are dropped, so the model's tool calls go
  unanswered.

---

## Your answers

| Bug | Same mechanism? | Same fix? | Fair variants? | Verdict | Why |
|---|---|---|---|---|---|
| B11 | | | | | |
| B12 | | | | | |
| B13 | | | | | |
| B14 | | | | | |
| B15 | | | | | |

Please also tell us:

- the date you finished;
- whether you have ever worked on pyTracer's code or seen its benchmark results (a
  plain yes or no);
- whether you are happy to be named in the published results, or prefer "an outside
  reviewer".
