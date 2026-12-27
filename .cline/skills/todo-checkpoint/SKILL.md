---
name: todo-checkpoint
description: Review and repair an executed TODO, validate its acceptance criteria and Definition of Done, archive passing work and repair upcoming plans. Use /todo-checkpoint with an ID; includes a guarded git autocommit for passing work when repository instructions permit.
---

# Checkpoint one TODO

Usage: `/todo-checkpoint <ID>`. Validate and repair this item, then audit the
next plan without implementing it. Preserve all unrelated user work.

## Establish the target before exploring

Run this read-only check from the session's existing working directory. Do
not search for the tracker, spec, plan or policy: this check returns their
paths. Without an ID, run it without `--id` and read the returned `tracker`.

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

A nonzero exit stops this invocation. Report its error without searching
other checkouts or session histories. On success, state the returned root,
canonical ID, status, exact row summary and `sidecars` paths, then read the
returned `policy` file. After compaction, re-run this check with the
original ID.

## Load and attribute

Require an explicit ID and a row with `done` or `in progress` status. Without
an ID, list those rows and request one; do not guess. Earlier lifecycle states
or an absent row stop without changes. Read the spec and plan at the returned
`sidecars` paths, project conventions and relevant ADRs. Missing spec
prevents verifying acceptance and blocks
retirement. A missing plan is a disclosed WARN; use core DoD and recover the
change boundary below, without inventing plan evidence.

Resolve the plan's `baseline:` and inspect `git diff <baseline>` plus
`git status --porcelain --untracked-files=all`; read new files separately.
This includes staged, unstaged and already-committed changes. Attribute changes
using the Steps/Placement, actual diff and `.local/todos/<ID>.entry.md` when
present; other work stays untouched. Pre-existing edits in a path this item also
changed remain unrelated work unless explicitly incorporated by the operator.

If baseline is absent/invalid, recover from `git diff HEAD` plus status (including
staged/untracked work), then a matching item commit verified against the plan.
If no reliable diff is recoverable, review named files in full and explicitly
report degraded review. A failed diff is never evidence of no work. A clean
working tree alone does not establish no changes.

## Review and repair before validation

Perform one fresh, report-only review under shared policy over the full
attributed change set. Do not rely on a legacy `reviewed:` marker to skip it.
If `.local/REVIEW.md` already exists, adjudicate that first instead of replacing
it. Skip review only when complete change attribution proves no changes.

Check correctness, regressions, security, acceptance/constraint violations,
lost behavior or intent, placement/duplication, coverage, inaccurate claims and
the defect class this item aims to remove. Include relevant surrounding code.
Confirm each finding yourself; fix ordinary in-scope defects, dismiss false
claims with evidence, and capture every out-of-scope issue as a new raw TODO
with its scope reason. A violated spec constraint, missing acceptance criterion
or falsely claimed DoD is a structural FAIL recorded in Corrections, not a
silent scope change. Do not repeatedly review your own corrections.

When a regression test is added, establish that it fails without its fix where
the harness permits, using an isolated probe or carefully restored edit; never
discard user changes with git restore/checkout. Remove `.local/REVIEW.md` only
after all its findings have a durable disposition. Keep user-owned unrelated
report content intact.

## Run checks on the final repaired tree

Run relevant narrow checks first, then the project's canonical test command:
Makefile `test` target, otherwise `go test ./...`, package test script using the
project's package manager, or pytest as appropriate. Run every additional
validation/DoD command the plan names, exactly as listed. Confirm targeted
commands exercise actual tests/targets; zero matched tests is not a pass.

Report unavailable/denied checks as `not run: reason`, never PASS. A required
acceptance or validation gate that cannot run blocks automatic retirement;
retain the row for operator resolution. Pre-existing failures do not fail this
item only when independently established and tracked under a TODO ID.

Assess review, required tests, every acceptance criterion, relevant docs, tracked
technical debt and optional DoD requirements. Ordinary repaired findings can
pass. Unmet requirements FAIL; advisory out-of-scope issues with TODO IDs or a
disclosed review limitation can WARN. A WARN cannot waive a missing required
acceptance check. Tick only boxes actually verified here.

## Record outcome

On FAIL or blocked validation, set this row to `in progress`. Replace the plan's
`## Corrections` before its DoD checklist with current actionable findings,
one unchecked C1/C2/etc. entry per required condition, including paths and
specific completion evidence. Preserve the original baseline. If plan is
missing, write a clearly labeled recovery plan containing these corrections
and known spec/validation requirements so the explicit retry has durable input.
Maintain queue order, leave dependents blocked and suggest
`/todo-next <ID>` followed by another checkpoint. Never commit on FAIL.

On PASS or permissible WARN:

1. Record a concise `## Checkpoint` section in the plan with date, verdict,
   exact validation evidence, review independence and TODO IDs. If the plan
   was missing, create a recovery record for archiving. Remove obsolete
   Corrections. Before moving anything, ensure no destination for this item's
   spec, plan or entry evidence exists; an archive collision is a blocker,
   never permission to overwrite.
2. Move spec and plan into `.local/completed/`, confirm both arrived, then
   remove only this row from the tracker. Remove an item-specific generated
   `.local/<ID>.PROMPT.md` if present. Maintain the queue and resolve dependency
   notes through the archived evidence. Do not promote dependent statuses.
   Move `.local/todos/<ID>.entry.md` alongside the archived sidecars if present.
3. This skill explicitly instructs `git autocommit` for this passing item,
   subject to repository rules and the following guard. The alias stages
   everything, so first require `git check-ignore -q .local/TODO.md`, inspect
   `git status --porcelain --untracked-files=all` and attribute **every** changed
   path to this item. If ignore fails, unrelated/unattributed work exists,
   repository rules disallow it, or `git config --get alias.autocommit` is
   absent/unexpected, skip the commit and report the blocker. Never substitute
   `git add` or `git commit`. If clean, report NOTHING TO COMMIT.
4. When guarded commit can proceed, write `.local/COMMIT-MSG.txt` for this item
   alone: Conventional Commits subject, blank line and short why body including
   checkpoint fixes and required consumer notes; no AI attribution. Run
   `git autocommit` once. Verify new HEAD and clean status. A failed command,
   moved HEAD without the expected result or remaining changes stops chaining;
   do not retry or undo it. The row is already retired: report its archive and
   exact operator recovery step, not a suggestion to checkpoint an absent row.
   For skipped commits retain/update the handoff for the full uncommitted set.

## Fix ahead without executing

Only after successful commit or NOTHING TO COMMIT, recompute the next eligible
ready item and planned/ready dependents citing the retired ID. Re-anchor their
spec/plan paths, symbols, helpers, placement, prerequisites and commands to the
current tree. Correct mechanical drift in sidecars only. Approach, scope,
Acceptance Criteria or Constraints changes require demotion to `planned` and
fresh `/todo-ready` approval; an invalid spec approach goes back for
`/todo-spec`. Do not write a future baseline, edit source on a target's behalf,
or execute a target. Report all demotions and unattended limitations.

Report PASS/FAIL/WARN by criterion, exact commands/results, findings and
dispositions, tracked IDs, archive/commit outcome, next-plan repairs, queue
changes and the next command. State independent review limitations accurately.
