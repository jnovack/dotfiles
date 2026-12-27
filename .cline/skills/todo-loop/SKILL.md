---
name: todo-loop
description: Drive approved TODOs serially through implementation, checkpoint and guarded commit, with bounded retries and a read-only preflight. Use /todo-loop with --check, --max-items N or --max-fails K; does not schedule jobs or approve items.
---

# Run the TODO queue

Read the shared policy (`cat ~/.cline/skills/todo-help/references/queue-policy.md`),
todo-next (`cat ~/.cline/skills/todo-next/SKILL.md`) and
todo-checkpoint (`cat ~/.cline/skills/todo-checkpoint/SKILL.md`).
Execute those procedures in series, one item at a time. Load their
instructions directly when Cline's skill tool is unavailable. Do not spawn a
mutating orchestration agent: keep writes in the main Cline session so its
approval controls apply. Read-only verification agents follow shared policy.

## Arguments

- `--max-items N`: positive integer retirement limit; default queue exhaustion.
- `--max-fails K`: positive integer consecutive checkpoint failure limit per
  item; default 2, allowing one retry.
- `--check`: read-only preflight and report, with no file/log/status changes.

Reject unknown flags and invalid values without writes. Claude's
`--stall-minutes` flag is unsupported: Cline has no equivalent cross-session
liveness helper in this port. Explain that explicitly if supplied.

## Preflight and entry

1. Require repository root, named branch, resolvable HEAD, tracker and ignored
   `.local/`. Inspect full status and existing loop log, active rows and plans.
   `--check` must not migrate an old tracker or repair a plan.
2. Establish from exposed Cline session/configuration evidence that the required
   tools and commands can run without prompting. Never infer this from Claude
   settings, a plan's `unattended: yes`, or an ordinary Act-mode session. Do not
   change approval settings. Unknown permissions mean `NOT READY`, with an
   explanation; individual commands remain usable interactively.
3. Require the guarded checkpoint commit mechanism (`git autocommit`) to exist
   and match repository instructions. A competing writer, another queued job
   that could touch this tree or unknown ownership of active work blocks the
   run. Do not infer abandonment from silence or automatically take over an
   in-progress row. The operator resolves it with `/todo-checkpoint <ID>`.
4. With no active `done`/`in progress` row, require a clean tree and start at
   selection. For exactly one `done` row, resume at checkpoint only if its work
   ownership is established and the tree contains solely that item's changes.
   For exactly one `in progress` row with Corrections, retry only with verified
   ownership and no concurrent writer. Otherwise stop and report recovery.
   More than one active row stops. Do not stash or clean to force entry.
5. For each item that could run within the limit, including earlier ready
   prerequisites followed by their dependents, read spec/plan, dependency chain,
   placement, Commands and DoD. Require `unattended: yes`, concrete commands,
   satisfied external prerequisites and authorized operations. Check needed
   local services such as Docker when relevant. Never use Claude-only helpers
   as Cline permission evidence. An explicit external-executor requirement
   stops the serial chain rather than being skipped.

Print branch, evidence for permissions, entry point, limits and ordered items
with each preflight result. `--check` stops with one of:

- `READY TO RUN — N items, permissions and prerequisites verified`
- `NOT FULLY UNATTENDED — stops before ID after at most K items: reasons`
- `NOT READY — failing preflight evidence`

For an actual run, a first-item/global preflight failure stops. A known later
plan blocker allows the safe prefix only, rechecked before every dispatch.
These verdicts do not schedule anything or promise support for Claude cron.

## Cycle and durable evidence

Append timestamped BEGIN/START/RETRY/PASS/WARN/FAIL/DEMOTED/STOP events to
`.local/TODO-LOOP.log` for actual runs. Use an ISO timestamp from the system
clock. Log IDs, retry counts, commit SHAs and exact blocker evidence. On resume,
read the log and revalidate disk/git state; a remembered result is not evidence.

1. Re-read tracker and choose the eligible ready item under shared policy, or
   the verified entry-point item. Never mark anything ready. Stop at the item
   limit or when no item is eligible, naming the next preparation step.
2. Recheck plan safety, prerequisites and ownership. Capture pre-item HEAD,
   statuses and archive presence in the log; no archive for this ID may already
   exist. Run `/todo-next <ID>` through its entire review/bookkeeping procedure.
   Verify that this row became `done` and unrelated statuses were preserved.
   Any blocker, denial or incomplete execution stops.
3. Run `/todo-checkpoint <ID>` through commit handling and fix-ahead. Verify
   its reported verdict against the tracker, both archived sidecars, git HEAD
   and status. Do not advance merely because a row disappeared.
4. PASS/WARN continues only after the row is absent, both archives exist,
   required evidence is recorded, the guarded commit is verified on top of
   pre-item HEAD and the tree is clean. NOTHING TO COMMIT continues only when
   HEAD stayed unchanged, the archived baseline equals HEAD and status is
   clean. A skipped/failed commit stops even if retirement already happened;
   never checkpoint the absent row again.
5. FAIL must leave `in progress` and current Corrections. Increment this item's
   count and retry `/todo-next <ID>` only below the failure limit and after
   renewed safety checks. Stop for blocked validation requiring the operator,
   a denied action or a missing required capability; do not spend retries
   repeating an external blocker. Log target-plan demotions before selecting
   again, and never re-approve them automatically.

Do not push, deploy, modify a live service, create scheduled jobs, invent
notifications, or route a denied action through a subagent. Do not wait for
answers inside the unattended loop; stop with durable evidence. Leave the tree
as it stands on stop, preserve user changes and capture newly deferred work as
raw TODOs. Report retired IDs/commits, last verdict, reason, tree state, queue,
new TODO IDs and the exact next operator action.
