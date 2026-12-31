---
name: todo-ready
description: Mark a planned TODO ready after the user approves its implementation plan. Use /todo-ready with an ID; this is the human review gate, not an execution command.
---

# Approve a TODO plan

Usage: `/todo-ready <ID>`. The user's invocation for a specific ID authorizes
its readiness transition; do not ask them to repeat that approval. Another
skill suggesting this command does not authorize it.

## Establish the target before exploring

Run this read-only check from the session's existing working directory. Do
not search for the tracker, spec, plan or policy: this check returns their
paths.

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

A nonzero exit stops this invocation. Report its error without searching
other checkouts or session histories. On success, state the returned root,
canonical ID, status, exact row summary and `sidecars` paths, then read the
returned `policy` file.

## Approve

1. Require the row, spec and plan (`sidecars.spec.exists` and
   `sidecars.plan.exists`). Missing ID/files stops without changing the
   tracker. `ready` is already approved. `in progress`/`done` needs execution
   completion or checkpoint. `raw` needs spec and `spec'd` needs plan. Only
   `planned` transitions here.
2. Read the plan and show model/reasoning, Effort, overview, placement reuse and
   every retained copy. If placement or command details are absent, report
   them as not recorded. Evaluate command/prerequisite completeness and the
   unattended declaration using Cline's actual available permissions. Unknown
   approval state cannot establish unattended safety. An unattended failure
   does not alone block readiness for a manually run item; disclose it clearly.
3. Verify dependencies. An unmet prerequisite is allowed only when it is a
   tracked item already `ready`, `in progress` or `done`, ordered earlier in
   the queue. This allows approving a chain while dispatch waits for each
   prerequisite to retire. Missing IDs, cycles, external blockers, later
   prerequisites and earlier items still needing preparation block readiness;
   retain `planned` and report them.
   An ordering note saying the item waits for a pull request to merge is an
   external blocker until the check in
   [Prerequisite](../../../.claude/docs/README.todo-commands.md#prerequisite)
   clears it (the link is relative to this skill's real directory, so resolve its
   symlink first). Run that check before any tracker write.
4. Change only this item's `planned` status to `ready`, then reassess queue
   priority/order without promoting any prerequisite or unrelated item.

Report ID, summary, model/reasoning, Effort, Priority, Order, pending dependency
IDs, overview, retained copies and unattended verdict/reasons. Name any queue
changes and suggest `/todo-next`. Do not execute it.
