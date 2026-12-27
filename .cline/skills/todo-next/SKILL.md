---
name: todo-next
description: Implement one approved, eligible TODO in the current Cline session, or retry an explicit ID after checkpoint corrections. Use /todo-next with an optional ID; stops before checkpoint and never commits.
---

# Execute one TODO

Usage: `/todo-next [ID]`. This skill implements exactly one item.

## Establish the target before exploring

Run this read-only check from the session's existing working directory,
with `--id <ID>` when an ID was given. Do not search for the tracker, spec,
plan or policy: this check returns their paths.

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

A nonzero exit stops this invocation. Report its error without searching
other checkouts or session histories. On success, read the returned `policy`
file and `tracker`. Without an ID, select the item below, then re-run the
check with its ID to get its `sidecars` paths. State the root, canonical ID,
status, exact row summary and `sidecars` paths before any work. After
compaction, re-run this check with the selected ID.

## Select and prepare

1. With an ID, require a `ready` row, or `in progress` with `## Corrections`
   for an explicit failed-checkpoint retry. An in-progress item without
   corrections needs `/todo-checkpoint <ID>` and must not be blindly restarted.
   Without an ID, select the smallest-Order eligible ready item under shared
   policy. Report skipped blockers. Never promote raw/spec'd/planned items.
2. Require its spec and plan, verify hard dependencies and external prerequisites
   now, and read project conventions and the affected files. All failed gates
   above remain read-only. Expose any explicit executor mismatch before work.
3. Record `git status --porcelain --untracked-files=all` and current diffs to
   distinguish pre-existing work. Save that entry evidence in
   `.local/todos/<ID>.entry.md`, including the contents of pre-existing untracked
   files that overlap this item. Preserve the original entry evidence on retries.
   Checkpoint must not attribute pre-existing edits to this item just because
   they share a path. Record current `git rev-parse HEAD` as
   `baseline:` in plan frontmatter only if absent. Preserve an existing baseline
   on retries. If HEAD or an existing baseline cannot be resolved, stop before
   implementation rather than inventing a change boundary.
4. Mark this item `in progress` and maintain Priority/Order. This state survives
   an interruption; do not falsely mark done on a blocked run.

## Implement and review

Implement with Cline's active model and tools. A plan's legacy Claude model tag
is advisory as described in shared policy. No external-model prompt handoff is
needed just to use a non-Claude Cline provider.

- Follow spec, plan and any Corrections. Verify what earlier attempts already
  completed; do not undo working code just to replay steps.
- Reuse existing code before adding. If correct placement needs a file the
  Steps omitted, make the smallest appropriate change and record it in the
  plan's Placement section. A spec constraint conflict needs a decision.
- Run the plan's exact commands. Record missing commands in the plan when a
  routine necessary action was omitted; stop for a denied command, unresolved
  scope decision or external authorization. Never bypass permissions by
  delegating a denied action to a subagent.
- Run required checks and assess every criterion/DoD item. Test failures or
  unresolved blockers leave the row `in progress` with a durable note in the
  plan and the next action in the report.
- Review the item-attributed `git diff <baseline>` and every plausibly new
  untracked file in one fresh report-only pass under shared policy. Read changed
  files and relevant ADRs, check correctness, regressions, constraints, placement,
  coverage and completion claims. If `.local/REVIEW.md` exists, adjudicate its
  findings without overwriting it or launching a duplicate pass. Resolve each
  finding as fixed, dismissed with evidence or tracked under a new raw TODO ID.
  Fix in-scope defects and rerun affected checks after the last code change.
- Do not stage, commit or create git stash snapshots. Do not write a `reviewed:`
  SHA: checkpoint will independently assess the full attributed change set.
- Only after successful implementation, review adjudication and required checks,
  re-read the tracker and mark this row `done`, preserving other edits and
  maintaining the queue. Do not remove the row or satisfy dependents yet.
  Update the repository's commit-message handoff if it uses one, retaining
  descriptions of the full uncommitted set.

Report the ID, actual model if known, Effort/Priority/Order, changes, commands
and results, review independence/findings, placement deviations, TODO IDs and
blockers. Suggest `/todo-checkpoint <ID>` and stop; do not execute another item.
