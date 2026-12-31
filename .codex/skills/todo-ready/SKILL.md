---
name: todo-ready
description: Approve a planned TODO for execution after the user has reviewed its plan, and release its Kanban cards when the machine has a board. Use when the user asks to mark a TODO ready or approve its plan; do not use to write, review or implement a plan.
---

# TODO Ready

This is the user's approval of a plan. Invoking it for an item is the approval:
check the gates, set the status, and release the cards if there are any. Do not
review, rewrite or implement the plan.

Before changing the tracker, read and apply
[Priority and order](../../../.claude/docs/README.todo-commands.md#priority-and-order).
The link is relative to this skill's real directory, so resolve its symlink
first. It defines the table, priority assessment, dependency checks, ordering
and reporting. A run that stops at a gate stays read-only.

## Find the item

Prefer `TODO=<ID>`. Without an ID, use the item the conversation already names,
and otherwise ask which one. Never pick an item for the user.

Find its row in `.local/TODO.md`, then act on its status:

- `planned`: check the gates below.
- `ready`, the plan has a `## Cards` section, and
  `.local/todos/<ID>.board.json` is missing or has `"released": false`: go to
  Release the cards.
- `ready` otherwise: report that it is already ready, and stop.
- `raw` or `spec'd`: report that it needs `/todo-spec` or `/todo-plan`, and
  stop.
- `in progress` or `done`: report that it needs `/todo-checkpoint <ID>`, and
  stop.

## Gates

1. `.local/todos/<ID>.plan.md` exists. Otherwise stop: it needs `/todo-plan`.
2. Run `~/.claude/bin/plan-loop-check .local/todos/<ID>.plan.md`. A `FAIL` does
   not block approval, but the report must give its reasons: the unattended
   loop will stop before this item.
3. Check every ID in the row's `Prerequisite` cell, the spec's
   **Dependencies** and any external prerequisite. A **pending** one does not
   block approval: a TODO that is itself `ready`, `in progress` or `done` and
   sits above this row. Any other unmet one does (missing, cyclic, external,
   not ready, or ordered later): keep `planned`, report it, and stop.

Then change this row's status from `planned` to `ready`, reassess priority, and
reorder the queue under the shared policy. Leave every other row's status as it
is: never promote an unrelated item or the pending prerequisite.

## Release the cards

Only when the plan has a `## Cards` section and
`~/.claude/bin/todo-board status` prints `board: on`. With `board: off`, skip
this section and never contact a host.

With a pending prerequisite, do not release: the copy sent to the board would
lack its work. Say to run `$todo-ready TODO=<ID>` again after it retires.

Otherwise run, from the repository:

```sh
~/.claude/bin/todo-board release <ID>
```

The command opens an SSH connection. If the sandbox blocks the network, request
approval to run exactly this command outside it. If approval is refused or
cannot be asked for, give the user the command to run and stop. Do not reach the
host any other way.

- Exit 0: card 1 is assigned and the board builds the item.
- Exit 2: a refusal, such as an uncommitted tree. Report its line. The row stays
  `ready`; the user clears the cause and runs this again. Never commit, stash or
  delete work to clear it.
- Exit 1: a failure, such as an unreachable host. Report its line.

## Report

- The ID, its summary, `model:` and `local:` from the plan, and `Effort` from
  the row.
- Every copy the plan's `## Placement` section keeps, or "none": approving the
  plan approves the duplication.
- The loop-safety result, and any pending prerequisite.
- The row's priority and position, any queue changes, and the next eligible
  ready item.
- When released: that `/todo-checkpoint <ID>` certifies the work once
  `~/.claude/bin/todo-board results <ID>` shows `chain: passed`. When not
  released and there are no cards: that `/todo-next <ID>` runs it.
