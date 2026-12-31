---
name: todo-ready
description: Mark a planned TODO ready after the user approves its implementation plan, and release its Kanban cards when the machine has a board. Use /todo-ready with an ID; this is the human review gate, not an execution command.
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
   tracker. `in progress`/`done` needs execution completion or checkpoint.
   `raw` needs spec and `spec'd` needs plan. Only `planned` transitions here.
   `ready` is already approved, with one exception: the plan has a `## Cards`
   section and `.local/todos/<ID>.board.json` is missing or has
   `"released": false`. Then check step 3 and go to Release the cards.
2. Read the plan and show model/reasoning, `local:`, Effort, overview,
   placement reuse and
   every retained copy. If placement or command details are absent, report
   them as not recorded. Evaluate command/prerequisite completeness and the
   unattended declaration using Cline's actual available permissions. Unknown
   approval state cannot establish unattended safety. An unattended failure
   does not alone block readiness for a manually run item; disclose it clearly.
   Also run `~/.claude/bin/plan-loop-check .local/todos/<ID>.plan.md` and
   report its reasons on `FAIL`, which does not block approval either.
3. Verify dependencies. An unmet prerequisite is allowed only when it is a
   tracked item already `ready`, `in progress` or `done`, ordered earlier in
   the queue. This allows approving a chain while dispatch waits for each
   prerequisite to retire. Missing IDs, cycles, external blockers, later
   prerequisites and earlier items still needing preparation block readiness;
   retain `planned` and report them.
   An unmerged pull request, recorded in an ordering note or a prerequisite's
   retired record, is an external blocker until the check in
   [Prerequisite](../../../.claude/docs/README.todo-commands.md#prerequisite)
   clears it (the link is relative to this skill's real directory, so resolve its
   symlink first). Run that check before any tracker write or card release.
4. Change only this item's `planned` status to `ready`, then reassess queue
   priority/order without promoting any prerequisite or unrelated item.

## Release the cards

Only when the plan has a `## Cards` section and
`~/Source/dotfiles/bin/todo-board status` prints `board: on`. With
`board: off`, skip this section and never contact a host.

The board builds in a fresh clone of `origin`, one commit per card on
`todo/<ID>`, and ends in a pull request. With a pending prerequisite, do not
release: the clone would lack its work. Say to run `/todo-ready <ID>` again
after it retires. Otherwise run, from the repository root preflight returned:

```sh
~/Source/dotfiles/bin/todo-board release <ID>
```

The command opens an SSH connection, so request approval for it. If approval is
refused, give the user the command to run and stop. Do not reach the host any
other way.

- Exit 0: card 1 is assigned and the board builds the item.
- Exit 2: a refusal: an uncommitted tree, a `HEAD` that is not the tip of
  `origin`'s default branch, or a `todo/<ID>` already on `origin`. Report its
  line. The row stays `ready`; the user clears the cause and runs this again.
  Never commit, stash, push or delete anything to clear it.
- Exit 1: a failure, such as an unreachable host. Report its line.

## Report

Report ID, summary, model/reasoning, `local:`, Effort, Priority, Order, pending
dependency IDs, overview, retained copies and unattended verdict/reasons. Name
any queue changes. After a release, say that
`~/Source/dotfiles/bin/todo-board results <ID>` shows the build, and that
`/todo-checkpoint <ID>` certifies it once it prints `chain: passed`. With no
cards, suggest `/todo-next`. Do not execute it.
