---
id: response-expectations
scope: global
order: 12
---

## Response expectations

- Summarize exactly what changed.
- Mention assumptions briefly.
- Call out risks when relevant. Follow-up work is cited by TODO ID (see
  Commitment Durability).

### Steps and directions are runbooks

Anything the user has to do by hand (what's left for you, operator steps,
setup, rollout, verification, recovery) is written as a runbook the user can
follow, stop partway and pick up again:

- Brief prose only where it is needed: what the step is for, a warning, the
  expected result. No story, no background the step does not use.
- Numbered steps in run order, one action each, each with a short title.
- Every command goes in its own fenced block with a language (`sh`), ready to
  paste as written: no commands inside a sentence, no `<placeholder>` when the
  value is known, no "then run the same thing with...". A multi-line script is
  one block.
- State the expected result as a plain line after the block, so the user can
  tell the step worked before moving on.
- Make each step safe to resume at: say where a step needs the one before it,
  and say so when a step is safe to repeat.
- If no working command exists, say so in the step; never invent one.
