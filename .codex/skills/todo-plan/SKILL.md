---
name: todo-plan
description: Turn a spec'd TODO into an implementation plan with a Definition of Done, and Kanban cards when the machine has a board. Use when the user asks to plan a TODO; do not use to review a plan, approve it or implement it.
---

# TODO Plan

The procedure is Claude's
[`todo-plan.md`](../../../.claude/commands/todo-plan.md). Read it in full and
follow it. The link is relative to this skill's real directory, so resolve its
symlink first; links inside that file are relative to that file.

Prefer `TODO=<ID>`. Without one, use the item the conversation already names, and
otherwise ask. Never pick an item for the user.

## In Codex

Where that file names a Claude feature:

- **Step 6b, or a `codex-handoff` review of new cards:** skip it, because a
  review of your own plan is not independent. The row stays `planned`, and the
  report says `Codex review: skipped — planned`.
- **A subagent (step 5):** use one fresh, report-only agent if this session has
  them and allows it. Otherwise verify in a separate pass yourself and report
  that it was not independent.
- **The `model:` field:** still name `haiku`, `sonnet` or `opus`. It picks the
  model Claude's `/todo-next` uses.
- **Next step:** `$todo-design-review TODO=<ID>` in a new session (optional),
  then `$todo-ready TODO=<ID>`.

`todo-board drop` and `push` open SSH. If the sandbox blocks the network,
request approval to run exactly that command. If approval is refused, give the
user the command and stop. Do not reach the host any other way.
