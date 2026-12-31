---
name: todo-checkpoint
description: Certify a completed or board-built TODO. Check out its branch in a /tmp worktree, verify the spec and plan were implemented, review and fix the changes, retire the item, commit with git autocommit and archive its Kanban cards. Use when the user asks to checkpoint a TODO; do not use to implement an open one.
---

# TODO Checkpoint

The procedure is Claude's
[`todo-checkpoint.md`](../../../.claude/commands/todo-checkpoint.md). Read it in
full and follow it. The link is relative to this skill's real directory, so
resolve its symlink first; links inside that file are relative to that file.

Prefer `TODO=<ID>`. Without one, follow its step 1 for a missing ID.

## In Codex

Where that file names a Claude feature:

- **A subagent (step 2):** use one fresh, report-only agent if this session has
  them and allows it. Otherwise review in a separate pass yourself and report
  the review as not independent.
- **`sonnet` or `opus`:** your current model.
- **`reviewed:`:** ignore it and review the whole change set.
- **A Hermes item:** stop without changes. It is checkpointed in Claude.
- **`/todo-ready <id>`:** `$todo-ready TODO=<ID>`. `/todo-next` is Claude's.

This skill is the instruction that permits `git autocommit`, under step 5's
guard.

The sandbox may block `todo-board` (SSH), `gh` (network), and
`todo-board worktree` and `git autocommit` (both write `.git`). Request
approval to run exactly that command. If approval is refused, give the user the
command and stop. Do not reach the host or commit any other way.
