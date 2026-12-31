---
name: todo-spec
description: Turn a raw tracked TODO into a repository-grounded specification with observable acceptance criteria. Use when the user asks to spec a TODO; do not use to plan or implement it.
---

# TODO Spec

The procedure is Claude's
[`todo-spec.md`](../../../.claude/commands/todo-spec.md). Read it in full and
follow it. The link is relative to this skill's real directory, so resolve its
symlink first; links inside that file are relative to that file.

Prefer `TODO=<ID>`. Without one, use the item the conversation already names, and
otherwise ask. Never pick an item for the user.

## In Codex

Where that file names a Claude feature:

- **A subagent (step 6):** use one fresh, report-only agent if this session has
  them and allows it. Otherwise verify in a separate pass yourself and report
  that it was not independent.
- **`sonnet`:** your current model.
- **`/todo-plan <id>`:** name `$todo-plan TODO=<ID>`.
