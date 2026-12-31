---
description: Mark a planned TODO item as ready for execution (the human review gate)
argument-hint: <id>
model: haiku
---

# /todo-ready

Mark a planned TODO item as ready for execution after the user has reviewed the plan.

`/todo-plan` step 6b applies steps 2–4 itself when its Codex review passes and Claude
agrees, so this command is for the items it left `planned` and those a checkpoint moved
back. Change those steps with both callers in mind.

Before any successful tracker update or default queue selection, read and apply
[Priority and order](../docs/README.todo-commands.md#priority-and-order).
It defines the table schema, priority assessment, dependency checks, stable
ordering and reporting. Invalid invocations that stop at a gate stay read-only.

## What to do

### 1 — Load the item

Read `.local/TODO.md`. Find the row with the given ID.

- If not found: report "ID not found in .local/TODO.md." and stop.
- If status is `ready`, the plan has a `## Cards` section, and `.local/todos/<id>.board.json` is missing or has `"released": false`: check the external prerequisites as in step 4, then skip to step 4b.
- Otherwise, if status is `ready`: report "Already marked ready." and stop.
- If status is `in progress`: report "Item is in progress — execution has started or a checkpoint failed. Finish the work and run `/todo-checkpoint <id>`." Stop.
- If status is `done`: report "Already done." and stop.
- If status is `spec'd` or `raw`: report the current status and suggest the appropriate prior step (`/todo-plan` or `/todo-spec`). Stop.
- If status is `planned`: proceed.

### 2 — Confirm the plan file exists

Check for `.local/todos/<id>.plan.md`.

- If missing: report "No plan file found. Run `/todo-plan <id>` first." and stop.

### 3 — Read the plan

Extract from the plan file:

- `model:` field
- `local:` field (missing → `no`)
- Overview section (first sentence)
- `## Placement` section: count the rows that reuse or extend existing code, and list
  every row kept as a copy (a plan written before the section existed has none — report
  "not recorded")

Also read the `Effort` value from the item's `.local/TODO.md` row.

Then run the loop-safety check and keep its output for the report:

```bash
~/.claude/bin/plan-loop-check .local/todos/<id>.plan.md
```

A `FAIL` does not block `ready`, because the operator can still run the item by hand. It
does mean `/todo-loop` will stop before this item, and this gate is where the operator
must learn that, not at 3am.

### 4 — Update .local/TODO.md

Verify its hard dependencies (the row's `Prerequisite` cell, checked against
the spec's **Dependencies**) and external prerequisites first. `ready` is
approval of the plan, not a claim that it can run now, so one kind of unmet
prerequisite does not block it: a **pending** one, which is a TODO item that
is itself `ready` (or `in progress`/`done`) and sits earlier in the queue.
Readying a dependent ahead of it is what lets `/todo-loop` run a whole
dependency chain in one night instead of stopping after the first item.
Dispatch stays gated: `/todo-next` skips a ready item until its prerequisites
retire, and `/todo-checkpoint` step 6 re-anchors the dependent's plan when
each prerequisite retires, dropping it back to `planned` if that changes
approach, scope, Acceptance Criteria or Constraints.

An unmerged pull request, recorded in an ordering note or a prerequisite's retired
record, is an unmet external prerequisite. Check it as
[Prerequisite](../docs/README.todo-commands.md#prerequisite) says: it needs state
`MERGED` and the merge commit on the local default branch before the record goes. Until
then keep a `planned` row `planned`, release nothing for a `ready` one, report the PR
and stop.

Any other unmet prerequisite still blocks. If one is missing, cyclic,
external, or an item that is not yet `ready` or is ordered after this one,
retain `planned`, report the blocker, and stop; readiness does not override
it. Otherwise change `planned` to `ready`, reassess priority, and
reorder the queue under the shared policy. Do not promote unrelated items,
and never promote the pending prerequisite itself.

### 4b — Release the cards

Skip this step unless the plan has a `## Cards` section and
`~/Source/dotfiles/bin/todo-board status` prints `board: on`. Run it only once the row
is `ready`.

If a prerequisite is still pending, do not release: the report says to run
`/todo-ready <id>` again after it retires. Otherwise:

```bash
~/Source/dotfiles/bin/todo-board release <id>
```

The board works in a fresh clone of `origin` and ends in a pull request, so exit 2 also
means a `HEAD` that is not on `origin`'s default branch, or a `todo/<id>` already there.
Exit codes and what to do about them are in
[Release](../docs/README.todo-board.md#release). Put the command's output in
the report, in place of "Run /todo-next to execute." A released item is built
on the board; `/todo-checkpoint <id>` certifies it.

### 5 — Report

```text
<ID> — <summary>
Model:    <model>
Effort:   <Light|Medium|Heavy>
Priority: <P0|P1|P2|P3>
Position: <N of M> — <priority/dependency reason>
Pending:  <prerequisite IDs it waits on, ahead of it in the queue, or "none">
Overview: <first sentence of plan overview>
Placement: <N reuse/extend; copies kept: <list, or "none">>
Unattended: yes
        or: NO — <each FAIL reason> — /todo-loop will stop before this item
Local:    <value> — the operator may flip it by editing the plan's local: field
Marked ready. Run /todo-next to execute.
```

On `NO`, add one line naming the fix: `/todo-plan <id>` to re-plan with a `## Commands`
section, or run this item by hand and schedule the loop with `--max-items` set to stop
before it.

Also report any queue changes and the next eligible ready item.

Copies kept are listed because this is the human gate: a duplication approved here
without being seen is the kind that accumulates.
