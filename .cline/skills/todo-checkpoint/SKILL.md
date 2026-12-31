---
name: todo-checkpoint
description: Certify a completed or board-built TODO. Check out its branch in a /tmp worktree, verify the spec and plan were implemented, review and fix the changes, retire the item, commit with git autocommit and archive its Kanban cards. Use /todo-checkpoint with an ID; not for implementing an open item.
---

# Checkpoint one TODO

Usage: `/todo-checkpoint <ID>`. Missing ID stops without changes.

## Establish the target before exploring

Run this read-only check from the session's existing working directory, which is
the main checkout:

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

A nonzero exit stops this invocation. Report its error without searching other
checkouts or session histories. On success, state the returned root, canonical
ID, status, exact row summary and `sidecars` paths. After compaction, run it
again with the original ID.

## Procedure

Read Claude's checkpoint command in full and follow it:

```sh
cat ~/Source/dotfiles/.claude/commands/todo-checkpoint.md
```

Its links are relative to `~/Source/dotfiles/.claude/commands/`. For a board
item, read the Checkpoint section it links to before doing anything.

Where that file names a Claude feature:

- **A subagent (step 2):** use one fresh, report-only `spawn_agent` when
  available and authorized. Otherwise review in a separate pass yourself and
  report the review as not independent. Report the same when you are the model
  named in `implemented_by:`.
- **`sonnet` or `opus`:** the active Cline model.
- **`reviewed:`:** ignore it and review the whole change set.
- **A Hermes item:** stop without changes. It is checkpointed in Claude.
- **`/todo-next <id>`:** for a board item's retry, name it as Claude's command:
  Cline's `/todo-next` does not take a plan with cards.

This skill is the instruction that permits `git autocommit`, under step 5's
guard. It is the only commit command; never push.

`todo-board` opens an SSH connection, so request approval for it. If approval is
refused, give the user the command to run and stop. Do not reach the host any
other way.
