---
name: todo-next
description: Implement one approved, eligible TODO in the current Cline session, or retry an explicit ID after checkpoint corrections. Use /todo-next with an optional ID; stops before checkpoint and never commits.
---

# Execute one TODO

Usage: `/todo-next [ID]`. This skill implements exactly one item.

## Establish the target before exploring

Run this read-only check from the session's existing working directory,
with `--id <ID>` appended when an ID was given. Do not search for the tracker,
spec, plan or policy: this check returns their paths.

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --select local
```

It returns the selected row, its `sidecars`, the `skipped` list and
`implemented_by`; report every skipped row with its reason. A nonzero exit
(nothing eligible, a non-local explicit ID, another active row, or changes
outside `.local/`) stops before any write; report the error, `skipped` and
`blockers`. Do not search other checkouts or session histories. On success,
read the returned `policy` file and `tracker`. State the root, canonical ID,
status, exact row summary and `sidecars` paths before any work.

After compaction, re-run the plain form, without `--select local`: by then this
item's own edits make the tree dirty, and the selection check would stop the run.

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

## Select and prepare

1. With an ID, require a `ready` row, or `in progress` with `## Corrections`
   for an explicit failed-checkpoint retry. An in-progress item without
   corrections needs `/todo-checkpoint <ID>` and must not be blindly restarted.
   Without an ID, take the row preflight selected; it is the first `ready` row in
   table order whose plan says `local: yes` and has no board cards, and whose
   prerequisites are retired. Never promote raw/spec'd/planned items.
2. Require its spec and plan, verify hard dependencies and external prerequisites
   now, and read project conventions and the affected files. When
   `git branch --show-current` prints `todo/<other>` for another item, stop
   read-only: work done there would be committed to that item's pull request.
   An ordering note
   saying the item waits for a pull request to merge is an unmet external
   prerequisite until the check in
   [Prerequisite](../../../.claude/docs/README.todo-commands.md#prerequisite)
   clears it (the link is relative to this skill's real directory, so resolve
   its symlink first). If any remaining
   dependency or prerequisite is unmet, stop read-only, naming the selected ID
   and the exact blocker, and tell the operator to clear it or invoke
   `/todo-next` with a later ID. Do not re-run selection or choose another item
   in this invocation. All failed gates above remain read-only, and these gates
   precede baseline, attribution, tracker and implementation writes. Expose any
   explicit executor mismatch before work.
3. Record `git status --porcelain --untracked-files=all` and current diffs to
   distinguish pre-existing work. Record current `git rev-parse HEAD` as
   `baseline:` in plan frontmatter only if absent. Preserve an existing baseline
   on retries. If HEAD or an existing baseline cannot be resolved, stop before
   implementation rather than inventing a change boundary.
4. Before implementation, record the initial selection report's
   `implemented_by` as `implemented_by:` in plan frontmatter. Preserve earlier
   comma-separated IDs and append a different model only once; retain `unknown`
   if an earlier attempt used it. Do this even if the attempt later stops before
   `done`. An identity-only compaction preflight must not overwrite that run's
   recorded attribution.
5. Mark this item `in progress` and keep row order as the queue (no `Order`
   column). Only the selected row's lifecycle changes here. This state survives
   an interruption; do not falsely mark done on a blocked run.

## Implement and review

Cline takes only plans whose frontmatter says `local: yes`, decided by Claude's
`/todo-plan`, and that have no board cards; the plan's `model:` names Claude's
model for the item and does not switch Cline's provider.

- Follow spec, plan and any Corrections. Verify what earlier attempts already
  completed; do not undo working code just to replay steps.
- Reuse existing code before adding. If correct placement needs a file the
  Steps omitted, make the smallest appropriate change and record it in the
  plan's Placement section. A spec constraint conflict needs a decision.
- Write the tests the plan's `## Tests` section specifies, if it has one,
  with its cases and expected outcomes, and run each mutation it names. Never
  change a planned expected outcome to make the code pass; if one looks
  wrong, stop and report it.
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

Report the ID, actual model if known, Effort/Priority/position, changes,
commands and results, review independence/findings, placement deviations, TODO
IDs and blockers. Checkpoints run in Claude, so name `/todo-checkpoint <ID>` in
Claude Code as the next step, and stop.
