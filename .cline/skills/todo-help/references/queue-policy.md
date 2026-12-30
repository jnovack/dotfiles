# Shared TODO policy for Cline

Read this file before selecting work or making a successful tracker update. An
invalid invocation stops without changing files. All paths beginning `.local/`
are relative to the target repository, never the skill installation directory.
Read the repository's `AGENTS.md`, `CLAUDE.md` and applicable Cline rules first.

## Repository and request identity

For commands that operate on a tracker, run the read-only helper from the
session's existing working directory before exploring or editing the project:

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

Use an explicit invocation's ID. For commands without an ID, omit `--id` and
apply that command's selection rules to this checkout's tracker. Only todo-add
may use `--allow-missing-tracker`, without an ID, to initialize a new tracker.
The reference-only todo-help command does not need a repository or tracker.

The helper prints the root, tracker hash and selected row; it makes no writes.
Failure stops the invocation. Do not change directories to make it pass. An
isolated Desktop worktree may omit the ignored `.local/` directory: report that
fact and ask the user to open the intended checkout or deliberately establish
that worktree's tracker. Do not copy or symlink the original tracker implicitly.
Do not search the home directory, other repositories or Cline session logs to
recover a missing item. Named global skill/reference files remain valid inputs.

Keep the original invocation, confirmed root and canonical ID as task authority.
A generated summary cannot rename the item, authorize another checkout or turn
an unverified hypothesis into a requirement. After compaction, re-run the check
and re-read the selected row and needed source. If the original request is lost
or conflicts with the summary, ask for the target again before any mutation.

Immediately before a tracker write, re-read the real file and verify the selected
ID, status and exact text. If the hash changed, reconcile the current rows first.
A failed text replacement requires fresh evidence, not a broader replacement
or an invented table. Do not claim a file read was empty merely because a
summary says so; use the current tool result or read the relevant range again.

Keep grounding targeted to the current requirement. Fetch small relevant file
ranges and command results, expanding only to resolve a concrete uncertainty.
If a required user question times out, report the unanswered question and stop;
do not infer approval or keep reissuing the same question.

## Storage and lifecycle

```text
raw → spec'd → planned → ready → in progress → done → retired
```

The only status authority is `.local/TODO.md`. `done` means implementation
finished and still awaits checkpoint; it does not satisfy a dependency. A
passing checkpoint removes the row and moves its spec and plan to
`.local/completed/`. Active sidecars are `.local/todos/<ID>.spec.md` and
`.local/todos/<ID>.plan.md`. Never duplicate lifecycle status in sidecars.

```markdown
# TODO

| ID | Priority | Type | Status | Effort | Prerequisite | Summary |
| --- | --- | --- | --- | --- | --- | --- |
| FIX-SEARCH-01 | P2 | bug | raw | — | — | Return the exact search total |
```

Read columns by header name. Row order is the queue; never add an `Order`
column, and record each item's immediate prerequisite IDs in `Prerequisite`
(`—` when none). Migrate missing columns in place, preserving IDs,
summaries, existing priorities, statuses and explicit operator ordering. Never
clear the tracker to recreate its table. Read it again immediately before a
write, preserving unrelated changes. Keep `.local/` ignored: if the repository
does not already ignore it, create `.local/.gitignore` with `*` and `!.gitignore`
on separate lines. Do not overwrite an existing ignore file. Do not reformat
generated tracking files to satisfy Markdown duplicate-heading lint rules.

## Priority and order

- **P0:** Active outage, confirmed critical exposure, imminent data loss,
  or explicit operator assignment.
- **P1:** Confirmed correctness/reliability defect with material impact,
  or an explicit near-term commitment.
- **P2:** Normal useful work; default when urgency is unknown.
- **P3:** Optional polish, speculative or explicitly deferred work.

Assess impact, urgency, current evidence, dependencies and operator intent.
Do not derive priority from category, effort, age or lifecycle status. Preserve
explicit operator priorities and sequencing. Ask before changing an explicit
assignment when new evidence conflicts with it.

1. Check hard prerequisites in active specs, plans and raw summaries. Contextual
   references and file overlap alone are not dependencies. Verify retired IDs
   through their archived completion evidence. Missing IDs, cycles and unmet
   external conditions remain blockers.
2. Put hard prerequisites before dependents. Among independent items, order P0
   through P3, then actionable before externally blocked work, then preserve
   existing relative order. Honor explicit operator sequencing. Record a chosen
   serial sequence for overlapping changes when needed, without inventing a
   hard dependency. Preserve relative order of cyclic/conflicting items and
   block their dispatch.
3. Physically arrange rows in that order; row order is the queue. Keep
   concise `## Ordering notes` naming IDs, priority reasons, explicit overrides,
   dependencies and unresolved blockers. Specs own behavioral requirements.
4. After every successful lifecycle update, reassess affected priorities and
   the remaining queue. On retirement, resolve blocker notes against archived
   evidence and drop the retired ID from every `Prerequisite` cell. Never
   promote another item's status just because it moved or became unblocked. Do
   not restart in-progress work when reordering.
5. Report the affected item's priority/position, changes and reasons, and the
   next eligible ready item or first preparation step in table order. If
   unchanged, say the assessment retained the queue. Reassessment does not
   execute another item.

Cline's `/todo-next` selects only through `preflight.py --select local`: the
first `ready` row in table order whose plan says `local: yes` and has no board
cards, and whose prerequisite IDs are retired (absent from the table, with a
`.local/completed/` file). Preflight reports candidates it skipped for
mechanical eligibility failures; if the selected item has a remaining external
or spec-only blocker, stop read-only, name it and have the operator clear it or
explicitly request a later ID. Do not select another row in that invocation.
Default selection excludes `in progress` and `done` rows. Keep mechanical
selection in preflight.
Explicit IDs override queue position only. A failed-checkpoint retry requires an
explicit ID, `in progress` status and a plan with `## Corrections`. If nothing
is eligible, report the blocker or next preparation step without promoting
anything.

## Type, effort and IDs

Type is one of `bug` (restore intended behavior), `feat` (new visible behavior),
`refactor` (structure only), `test` (tests/fixtures/harness only), `docs` (prose
only), or `task` (everything else). Assess at capture; confirm at specification.
Type, priority, effort and model are independent. Never rename an ID when its
type changes.

Effort measures code, time and token volume, independently of reasoning
difficulty: `Light` means a small established change in one or two files;
`Medium` means several files or one component with bounded design;
`Heavy` means cross-cutting, multi-component or migration work. Raw items use
`—`; spec sets effort and plan revises it from concrete steps.

IDs use `CATEGORY-DESCRIPTOR-##`. Common categories: `TEST`, `REFACTOR`, `CI`,
`LOG`, `FIX`, `FEAT`, `DOCS`, `API`, `DB`, `WEB`, `TASK`. Choose a distinctive
uppercase descriptor. Scan the tracker, active sidecars and completed filenames
for the highest suffix for that category/descriptor, then increment it, padding
to at least two digits. Retired IDs are never reused.

## Cline execution and verification

Use Cline's active model. New plans use `model: cline` and separately record
`reasoning: mechanical|standard|complex`. Cline implements only plans whose
frontmatter says `local: yes` (decided by Claude's `/todo-plan`, flippable at
`/todo-ready`) and that have no board cards, and `preflight.py --select local`
enforces it. Model tags are
not advisory for selection; a Claude plan's `model:` names Claude's model and
does not switch Cline's provider. An explicit requirement for another executor
still stops and is reported.

Use Cline's actual exposed tools; do not assume Claude's `Skill`, `Agent`,
`CronCreate`, `PushNotification`, session scratchpad or `~/.claude/bin/` helpers
exist. Load sibling skill instructions through Cline's skill tool when available,
otherwise read their `SKILL.md` directly. Resolve relative skill links from the
skill file that contains them. Keep project paths relative to the repository.

For spec/plan verification and code review, use one fresh, report-only Cline
`spawn_agent` when available and authorized. Give it explicit read-only scope,
the repository root and relevant files/criteria. It must not modify files or
run commands that write; return findings in its reply. Do not assume subagents
have MCP tools or that parent permission prompts apply inside them. Adjudicate
each finding against the tree yourself. If unavailable, do a separate direct
verification pass and disclose that independent review did not run. Do not
claim that a self-review was independent. One pass, then corrections; no endless
review-until-clean cycle.

Commands listed in a plan must be self-contained and match the repository's
actual tools. Review current Cline permissions and external prerequisites;
Claude's permission files cannot establish Cline approval. `unattended: yes`
describes a plan, not proof that the current session can run without prompts.
Never change permission settings or route around a denial to make a plan pass.
Stop on a denied command and report exactly what was denied.

Preserve unrelated user work. No reset, checkout, clean, destructive stash,
staging, commit or push as incidental bookkeeping. Checkpoints and commits run
in Claude; no Cline skill commits. Update an existing commit-message handoff to
describe the full uncommitted set, without AI attribution. Capture concrete
deferred work as new raw TODOs when the active command permits it. During
todo-spec, report out-of-scope
findings for a separate capture request instead of modifying unrelated rows.
