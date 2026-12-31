# TODO Skill System

A set of eight Claude Code slash commands for lifecycle-managed TODO tracking. Works in any repo. Every item moves
from a raw captured thought through spec, plan, execution, and validation — the same level of rigor as a formal
refactor step.

## Why this exists

Raw TODOs stall. There is no forcing function to clarify what "done" looks like, no plan specific enough to hand to a
subagent, and no checkpoint to confirm the work actually landed cleanly. This system provides all three.

## Lifecycle

```text
raw → spec'd → planned → ready → in progress → done → (row removed, files archived)
```

| Status | Meaning |
| --- | --- |
| raw | Captured. No spec yet. |
| spec'd | Clarified. Acceptance criteria written. |
| planned | Implementation steps and DoD defined. |
| ready | Plan reviewed. Cleared for execution. |
| in progress | Execution started, or a checkpoint failed. Needs work. |
| done | The whole plan was executed and is expected to pass. Awaiting a checkpoint. |

`done` is the only transient status: it means the implementing agent believes the work
is complete, not that anything has verified it. A passing `/todo-checkpoint` **removes
the row** and moves the spec and plan into `.local/completed/`, so the index holds only
live work. Nothing is retired on the strength of an agent's own claim, and nothing that
passed lingers in the list.

Status lives in `.local/TODO.md` only — the spec and plan sidecar files carry no
status field, so there is nothing to drift out of sync.

`in progress` covers two different situations, told apart by whether the plan file
carries a `## Corrections` section. With one, the item failed a checkpoint and
`/todo-next <id>` will re-run it against those corrections. Without one, the item is
either still running or was abandoned mid-flight. `/todo-loop` tells the two apart with
`~/.claude/bin/todo-agent-live` and checkpoints an abandoned item automatically.

### One item, one plan

`done` covers the whole item. "The files are written, the deploy comes later" is not
`done`. So every Acceptance Criterion must be one the implementer can meet before it
reports `done`. When some can only be met later or by the operator (a deploy, a host
rebuild, a check on a live system), split the item by number:

- **`FEAT-FOO-01`** holds the work the implementer finishes, and its criteria.
- **`FEAT-FOO-02`** holds the later work, with its own row, spec and criteria, and
  `FEAT-FOO-01` in its `Prerequisite`. Use the next free number in the group, counting
  `.local/completed/`. Work that waits on different things gets a number each.
- **Dependents point at the number they need.** A row that needs the deployed service
  waits on `-02`; one that only needs the files waits on `-01`.
- **Never write "part A" and "part B" in one item**, and never use `unattended: no` to
  hold later work open. That field is for a step inside the plan that needs the operator.

An item that is all operator work keeps its steps in its spec and stays `spec'd`: it gets
no plan, `/todo-next` never selects it, and reports list it as waiting on the operator.
When the operator confirms its criteria, retire it without a checkpoint
([Live work only](#live-work-only)).

Added 2026-12-26 (operator): two ansible items each held an agent part and an operator
part. They sat at `done` with live checks no checkpoint could pass.

On a machine with a Kanban board, a `local: yes` plan with cards is built on
the board instead of by `/todo-next`: see
[README.todo-board.md](README.todo-board.md).

## File layout

Everything the todo system writes lives under `.local/` — gitignored,
ephemeral, per-repo working state. Nothing it creates is meant to be
committed.

```text
~/.claude/commands/          <- these skill files (global, works in any repo)
  todo-add.md
  todo-spec.md
  todo-plan.md
  todo-ready.md
  todo-next.md
  todo-checkpoint.md
  todo-loop.md
  todo-help.md

<repo>/
  .local/
    TODO.md                  <- index table of LIVE work only, machine-maintained
    todos/
      <ID>.spec.md           <- what, why, acceptance criteria
      <ID>.plan.md           <- how, placement, commands, model tag, unattended, local, DoD, baseline/reviewed SHAs
    completed/
      <ID>.spec.md           <- moved here by a passing /todo-checkpoint
      <ID>.plan.md
    <ID>.PROMPT.md           <- generated prompt for non-Claude models (if used)
    TODO-LOOP.log            <- /todo-loop event log (if used)
```

If the repo's root `.gitignore` does not already ignore `.local/**`, `/todo-add`
creates `.local/.gitignore` (`*` / `!.gitignore`) the first time it runs.

## .local/TODO.md format

```markdown
# TODO

| ID | Priority | Type | Status | Effort | Prerequisite | Summary |
| --- | --- | --- | --- | --- | --- | --- |
| FEAT-REGISTRY-01 | P1 | refactor | ready | Medium | — | Migrate service to RegistryRunner |
| TEST-SMOKE-01 | P2 | test | raw | — | FEAT-REGISTRY-01 | Add smoke tests for get-* binaries |
```

The table is maintained by the skills. Do not edit status values by hand — let `/todo-plan` or `/todo-ready` set
`ready`, and `/todo-next` and `/todo-checkpoint` handle `done`.

## Priority and order

This is the shared policy for every TODO command. `.local/TODO.md` owns
`Priority` and the queue order, which is the order of the rows (there is no
number column), alongside type, status, effort and prerequisite; do not mirror these
fields into spec/plan frontmatter. Read columns by header name, not fixed
positions. Lifecycle status, priority, type, effort and model choice are
independent.

| Priority | Meaning |
| --- | --- |
| P0 | Urgent: active outage, confirmed critical security exposure or imminent data loss. Requires concrete evidence or an explicit operator assignment. |
| P1 | High: confirmed correctness or reliability defect with material operator impact, or an explicit near-term commitment. |
| P2 | Normal: useful feature work, prevention, maintainability and ordinary documentation work. Default when urgency is unknown. |
| P3 | Low: optional polish, speculative work or explicitly deferred improvements. |

Assess impact, urgency, known failures, dependencies and operator intent from
the description, current tree and available sidecars. Do not invent evidence
or infer priority from category, effort, age or lifecycle status. A raw item
can be P1, and a ready item can be P3. Preserve explicit operator priorities
and sequencing; do not silently override them. If new evidence conflicts with
an explicit assignment, report it and ask before changing that assignment.

### Assess and maintain the queue

1. Re-read the current tracker before writing; preserve unrelated edits and
   all existing IDs, summaries, effort and statuses except the command's own
   authorized lifecycle transition. Remove a legacy `Order` column once, keeping
   the rows in its order. Add missing `Priority`, `Type`,
   `Effort` or `Prerequisite` columns once for older trackers (`Prerequisite`
   goes immediately before `Summary`; fill it per
   [Prerequisite](#prerequisite)). Preserve existing priority values;
   assess missing ones, using P2 when evidence is insufficient. Assess a
   missing `Type` from each row's summary and ID prefix (see [Type](#type)).
   Keep prior row
   order as the tie-breaker. Never clear a tracker to recreate its table.
2. Check explicit prerequisites in active specs/plans and raw-item summaries;
   contextual references and file overlap alone are not blockers. A retired
   ID resolves through `.local/completed/`; verify its completion evidence.
   One with an `Unmerged PR:` line is not yet satisfied
   ([Prerequisite](#prerequisite)).
   A `done` row still awaits checkpoint and is not a satisfied prerequisite.
   Missing IDs, dependency cycles and unmet external conditions remain
   blockers; record them rather than guessing that they are resolved.
   Keep each row's `Prerequisite` cell in step with what this check finds.
3. Put hard prerequisites before their dependents even when their stated
   priority is lower. Among independent items, place P0 before P1 before P2
   before P3. Within a priority, put actionable work before externally blocked
   work, then preserve existing relative order. Honor explicit operator
   sequencing. File overlap alone is not a hard dependency, but record a
   chosen serial sequence when overlapping changes would stale each other.
4. Row order is the recommended total queue: arrange rows that way, and move
   only the rows whose place changed. Keep concise
   `## Ordering notes` in TODO.md for priority reasons, explicit overrides,
   dependencies and unresolved blockers, naming the affected IDs. These notes
   explain exceptions; specs remain the behavioral authority. Notes follow
   [Live work only](#live-work-only): current state of live rows, never a
   history of them. If dependencies
   conflict or form a cycle, preserve those items' relative order, report the
   conflict and block their dispatch; the queue is not proof of eligibility.
5. After every successful add, spec, plan, ready, dispatch, implementation
   completion, checkpoint failure or retirement, reassess affected priorities
   and the remaining queue. New findings go through the same assessment as
   other additions. On retirement, remove the row, move the item's own notes
   to `.local/completed/<ID>.retired.md`, rewrite other items' notes that
   named it to their current state, drop the retired ID from every
   `Prerequisite` cell. Keep existing sidecars
   intact. Never mark another
   item ready/done or retire it merely because it moved or became unblocked.
   Reordering does not interrupt or restart an in-progress item.
6. Report the affected item's priority and position, any changed priorities or
   sequencing and why, and the next eligible ready item (or the first
   item needing spec/plan/review if none is eligible). If nothing changed,
   say the assessment retained the queue. Do not execute another item as part
   of reassessment.

### Live work only

`.local/TODO.md` is this repo's to-do list, not its history (operator,
2026-12-23: "if they are not todo, they are not welcome on the list; if
they are not for this project, they belong in the repo's list"). A
3,886-line ansible tracker, 25 rows under 211 note bullets of history, is
what this rule prevents.

- **Notes state the present.** A note on a live row says what is left,
  the open decision, the blocker or the ordering exception. When a fact
  changes, rewrite the note; don't append a dated update under it. No
  "retired", "closed", "DONE" or "superseded" narratives, and no "older
  notes below are history".
- **Finished work leaves the list.** A retired item's row goes, and its
  notes move to `.local/completed/<ID>.retired.md` beside its spec and plan.
  An item closed without a checkpoint (an operator decision, a
  superseded or dropped item, work done outside the todo flow) is retired
  the same way. Don't keep it as a `done` row with a DONE summary. If it has
  a `.local/todos/<ID>.board.json`, run `todo-board drop <ID>` first, which
  archives its cards.
  `done` only means awaiting checkpoint.
- **Other repos' work goes to their list.** An item whose remaining work
  lives in another repo moves to that repo's `.local/TODO.md`, with its
  sidecars. When this repo waits on it, say so in a short note naming the
  other repo and ID. `Prerequisite` holds this tracker's IDs only.
- **Closures and decisions live in the archive or the spec.** An operator
  decision that shapes a live item goes into its spec, or its note when
  there is no spec. A decision that closed an item goes into that item's
  `.retired.md`.

### Select work

For `/todo-next` without an ID, select the first ready item in the table
whose hard dependencies and external prerequisites are verified
satisfied. A higher-priority raw/planned/blocked item does not prevent a lower
ready eligible item from running. Skip in-progress/done items by default.
An explicit ID overrides queue position, not readiness or prerequisites;
the existing failed-checkpoint retry is still allowed only with Corrections.
If ready items exist but are all blocked, report their blockers and stop.
If none are ready, report the next preparation step without promoting or
executing anything. After a checkpoint, recompute selection from the updated
queue rather than retaining the next ID captured before retirement.

Examples: adding a confirmed P1 defect places it before independent P2 work;
equally urgent additions retain existing tie order. A P2 prerequisite stays
before its P1 dependent. Retiring that prerequisite removes its row;
its dependent retains its current lifecycle status.
Reprioritizing a raw item never makes it executable.

## Type

`Type` says what kind of change the item is. It is a closed set; pick the one
that describes the end state of the change, not the words in the description.

| Type | Meaning |
| --- | --- |
| bug | Existing behavior is wrong; the change restores the intended behavior. |
| feat | New capability, or a deliberate change to user- or operator-visible behavior. |
| refactor | Restructures code without changing behavior. |
| test | Test-only: new guards, coverage, fixtures or test infrastructure. |
| docs | Documentation or comments only. |
| task | Everything else: chores, lint cleanup, CI/build, dependency bumps, measurement, investigation, ops. |

`/todo-add` assesses it from the description. `/todo-spec` corrects it once the
item is grounded in the tree. A "fix" that turns out to need new behavior is
`feat`, and a "bug" that is really a missing test is `test`. Later commands
leave it alone unless the spec's scope changes.

Type is independent of the ID's category prefix. The prefix records what the
item looked like at capture and names an area as often as a kind (`WEB`, `API`,
`DB`). IDs are stable, so an item is never renamed when its Type changes:
`FIX-FOO-01` with Type `feat` is valid. Type never sets Priority. A `bug` can be
P3 and a `docs` item can be P1.

## Effort

`Effort` estimates how much code, time, and token budget executing the item
takes — **not** how hard the reasoning is. That distinction matters: reasoning
difficulty is the `model:` tag in the plan file, and the two often diverge. A
large mechanical rename is `Heavy` effort on the `haiku` model; a subtle
one-line concurrency fix is `Light` effort on `opus`.

| Effort | Shape |
| --- | --- |
| Light | A few lines across one or two files. Doc/config fixes, a targeted change on an established pattern, dead-code deletion. Quick, low token cost. |
| Medium | A non-trivial change across several files, or one whole component. Some design work. |
| Heavy | Lots of code and lots of thinking — cross-cutting, multi-component, a migration or reindex, or cross-repo coordination. Often better handled on the refactor track than in one todo pass. |
| — | Not yet sized. Every `raw` item; filled in at `/todo-spec`. |

`/todo-add` writes `—`. `/todo-spec` sets the estimate once the item is grounded
in the tree. `/todo-plan` revises it if enumerating the steps shows the item is
bigger or smaller than the spec read.

## Prerequisite

`Prerequisite` lists the **immediate** prerequisites of the item: the tracker
IDs that must be retired before this item can start, comma-separated, or `—`
when there are none. Immediate means direct only. If `FEAT-BESZELAGENT-01`
needs `FEAT-BESZEL-01`, which needs `FEAT-LXC-01`, the agent's cell is
`FEAT-BESZEL-01`; the chain is read by following cells. Leave out an ID that
another listed prerequisite already requires: an item that needs both
`FEAT-VWBACKUP-01` and `FEAT-VAULTWD-01`, where the backup item itself needs
`FEAT-VAULTWD-01`, lists only `FEAT-VWBACKUP-01`. Listing the whole chain
would go stale every time an intermediate item changes.

```markdown
| 7 | P2 | FEAT-BESZEL-01 | feat | planned | Medium | FEAT-LXC-01 | Beszel hub LXC |
| 8 | P2 | FEAT-BESZELAGENT-01 | feat | spec'd | Medium | FEAT-BESZEL-01 | Beszel agent on every host |
```

- Only tracker IDs go in the cell, including `done` rows still awaiting
  checkpoint. External conditions (a host, a secret, an operator decision)
  stay in `## Ordering notes`, which the cell does not replace.
- **An unmerged pull request is an unmet external prerequisite**, whatever the
  row's status and whether the ID was given explicitly or this is a retry. It is
  recorded in two places, and both are checked: a dependent's ordering note that
  it waits for the PR to merge, and an `Unmerged PR: <url>` line in the retired
  prerequisite's `.local/completed/<ID>.retired.md`. The line also holds a
  dependent added after the retirement, so while it stands a new dependent keeps
  the retired ID in its cell and its spec's **Dependencies**. Run
  `gh pr view <url> --json state,mergeCommit`. The PR is satisfied only when the
  state is `MERGED` and
  `git merge-base --is-ancestor <mergeCommit.oid> <default branch>` exits 0 for
  the local default branch. Then delete the note and the line. Otherwise the
  item stays held: not merged, a query that fails, or a commit missing locally,
  in which case ask the operator to update the default branch. Work built without
  it would lack the code it depends on.
- Hard prerequisites only, as in step 2 of the queue policy: file overlap or a
  contextual mention is not a prerequisite.
- The spec's **Dependencies** section is the authority once a spec exists; the
  cell mirrors its tracker-ID entries that are immediate. Before a spec, the
  cell carries what the raw description states.
- `/todo-add` fills it from the description (`—` when none is stated).
  `/todo-spec` sets it from the grounded spec, `/todo-plan` corrects it if the
  steps reveal a missing or false prerequisite, and `/todo-checkpoint` drops a
  retired ID from every cell. A cell naming an ID that is neither in the
  tracker nor retired in `.local/completed/` is a blocker to report, never to
  delete silently.
- Row order still puts each prerequisite before its dependents; the column makes
  that visible in the row, it does not change the ordering rule.

## ID format

`CATEGORY-DESCRIPTOR-##` — for example `TEST-SMOKE-03`, `FEAT-REGISTRY-01`, `CI-DOCKER-02`.

`/todo-add` generates the ID automatically by scanning existing IDs for the highest numeral in the same
category-descriptor group.

Common categories: `TEST` `REFACTOR` `CI` `LOG` `FIX` `FEAT` `DOCS` `API` `DB` `WEB` `TASK`

## Commands

### `/todo-add <text>`

Capture a raw want. Generates an ID, creates `.local/TODO.md` if it does not exist, inserts a `raw` row with `Effort` `—`, an assessed priority and queue order. No sidecar files yet.

```text
/todo-add moxfall-service needs to migrate to RegistryRunner
→ REFACTOR-REGISTRY-01 added as raw
→ Next: /todo-spec REFACTOR-REGISTRY-01
```

### `/todo-spec <id>`

Asks clarifying questions in developer terms — what breaks, what does done look like, dependencies, constraints.
Writes `<id>.spec.md`. Bumps status to `spec'd` and sets the `Effort` column now that the item is grounded in the tree.

Skips questions if the .local/TODO.md row already contains enough detail (e.g. items migrated from a narrative TODO list).

Grounds the spec in the tree before writing it — the row's stated diagnosis is a hypothesis, not a finding — then runs
a sonnet verification pass over the finished spec. That pass checks two things: every factual claim about the repo
(paths, symbols, caller counts, "X appears nowhere"), and the preconditions the prescribed approach depends on but
never states. The second is what earns it: every claim in a spec can be true while the approach still cannot run.
It also writes Constraints with placement in mind: a constraint forbidding changes to a shared helper forces a copy, so
it is kept only when genuinely required, with its reason.

### `/todo-plan <id> [--no-review]`

Reads the spec. Writes `<id>.plan.md` with a numbered implementation plan, a model recommendation, and a DoD
checklist. Bumps status to `planned`, and revises the `Effort` column if writing the concrete steps shows the item
is bigger or smaller than the spec read.

It stops while a prerequisite is built on the Kanban board and its pull request is not yet merged and pulled, because
the plan would be anchored on code the default branch lacks. A chain built without the board can be planned up front.

Run again on a `planned` or `ready` item, it re-audits the existing plan and cards against the current tree and repairs
them in place, with no verification subagent and no Codex review unless it writes new cards. New cards are checked by a
subagent and then by Codex on Sol, and a `ready` row goes back to `planned` until `/todo-ready` releases them. It plans
in full again when you ask for that, or when the plan no longer covers the spec or its approach no longer works. A
released board item is not audited.

Anchors every cited path, symbol and signature against the current tree before writing, and records a `## Placement`
section: where each new symbol lives and what existing code it reuses, with a rule of three on copies (see *Keeping
the project cohesive*). It also writes a `## Tests` section: for each test, what it proves, its cases with concrete
expected outcomes (negative cases included) and the mutation that must fail it, but not the test code. The
implementer writes the tests and may not change a planned expectation, so its own reading of the spec does not grade
itself. Then it runs a sonnet verification pass: do the anchors resolve, is each step executable in
order (including whether its validation commands match anything), do the steps cover the spec's Acceptance Criteria,
do the planned tests have concrete expectations and mutations that fail them, and does the placement hold up. Any patch or code the plan supplies is reviewed as an implementation, however well
the planner tested it. `/todo-next` dispatches this file verbatim, so an error here is inherited as instruction.

Every plan is written to run unattended, or to say plainly that it cannot. Its `## Commands` section lists each
shell command the implementer and checkpoint run, verbatim and self-contained, so no agent has to invent a command
for a step written in prose. Its frontmatter declares `unattended: yes` or `unattended: no — <reason>`.
`~/.claude/bin/plan-loop-check` makes that mechanical. It fails a plan that lacks either field, declares `no`, or
has a command in any shell fence that a Bash `deny` or `ask` rule in the settings files matches. Deny rules apply in
every permission mode, including auto, so a matching command is a certain stop. This was added after a 2026-10-30
overnight loop stopped at its first checkpoint: the agent picked `rsync` for an unnamed "scratch copy", and `rsync`
is denied.

```bash
~/.claude/bin/plan-loop-check .local/todos/*.plan.md
```

```text
PASS  FIX-EXAMPLE-01
FAIL  TEST-EXAMPLE-02  denied by Bash(rsync *) in ~/.claude/settings.json: rsync -a ./ /tmp/test-example-02/
FAIL  DOCS-EXAMPLE-03  declared `unattended: no` — needs the staging cluster
```

Exit 0 when every plan passes, 1 when any fails. The auto-mode classifier can still refuse a command no rule names.
That cannot be predicted from settings, so the loop's stop rules remain the backstop.

`local:` says whether Qwen4 may implement the plan, on the Kanban board when the
plan has cards and in Cline otherwise: `yes — <basis>` or `no — <rule>`, and a
missing field means `no`. The rules, with their reasons, are in
[`todo-plan.md`](../commands/todo-plan.md) step 3e:

- Eligibility: `unattended: yes` and a passing `plan-loop-check`; no
  `model: opus`, live or external service, new dependency, delivered change
  outside the repo, `hermes-send` or open design choice. File count is not a
  rule. Disposable work in `/tmp/<id>/` or other scratch locations is allowed;
  only delivered changes must stay in the repo.
- Size: both budgets apply to each card, or to the whole plan when it has no
  cards. About 200 authored lines or fewer, tests included, where literal and
  mechanical edits in any number of files count nothing and a docs-only card or
  plan has no authored-line limit. On a card the 200 is a ceiling, and a new test
  harness gets its own card. 2,000 lines to read or fewer: a card counts
  its delivered text (shared preamble, body, appended Verify line and fixed
  worker rules) plus the files or ranges it names, with a file that an earlier
  card creates or grows at its estimated size; a plan without cards counts the
  spec, the plan and the files or ranges the Steps name.
- Shape: the fix is decided, edits are anchored (authored code described, not
  pre-written), reads are bounded, checks state pass conditions, new tests are
  specified in `## Tests` with mutations, external facts are settled, stops are
  mechanical and literals stand alone. With cards, each card's text meets these
  rules: it carries the test cases and settled facts, and the mutations stay in
  `## Tests`.

Claude's `/todo-next` and `/todo-loop` ignore the field. Cline's `/todo-next`
takes only `yes` plans without cards, through `preflight.py --select local`.
Checkpoints of Cline-implemented items run in Claude with a full review, because
`implemented_by` is not `claude-*`.

To send a ready `local: yes` item without cards to Cline from Claude, say "send
it to Cline" or "hand `<ID>` to Cline". The `cline-handoff` skill runs
`~/.claude/bin/cline-run` as a background command: Cline's `/todo-next`
headless on Qwen4, with every tool call auto-approved. It leaves
`/todo-checkpoint <ID>` to Claude.

The model recommendation follows this guide:

| Model | Work type |
| --- | --- |
| haiku | Mechanical — cleanup, config, simple tests |
| sonnet | Standard — features, refactors, multi-file changes |
| opus | Complex — architecture, deep analysis, ambiguous scope |

The user can edit the `model:` field to any value, including non-Claude models.

Once the row is `planned`, the command runs a Codex design review through the `codex-handoff` skill. Codex may correct
the spec and plan, and its questions come back to you.

| Review outcome | Row |
| --- | --- |
| Codex passes, and Claude agrees after reading its changes | `ready`, unless one of `/todo-ready`'s own checks blocks it |
| Codex passes, but Claude disagrees | `planned`, even if Codex wrote `ready`; the report says what Claude disagrees with |
| Codex did not start, was out of usage, failed, reported a blocker, or has an unanswered question | `planned`, with the reason |
| Skipped with `--no-review`, "no review", "skip review", "just plan" or similar | `planned` |

The opt-out skips only Codex. The sonnet verification pass always runs.

### `/todo-ready <id>`

Confirms the plan file exists and bumps status from `planned` to `ready`. This is the human review gate for every
item `/todo-plan`'s Codex review did not already make `ready`, and for any a checkpoint moved back to `planned`. Run
it after you have read the plan and are satisfied with it. Its report lists every copy the plan keeps, so a duplication
is approved deliberately rather than unseen. It also shows the `plan-loop-check` verdict: `Unattended: NO` does not
block `ready`, but it tells you `/todo-loop` will stop before this item.

You can ready an item whose prerequisites have not landed yet, as long as each one is itself `ready` (or further along)
and earlier in the queue. This lets one `/todo-loop` run work through a whole dependency chain. The item still will
not dispatch until its prerequisites retire, and each prerequisite's checkpoint re-anchors its plan, dropping it back
to `planned` when the change touches approach, scope, Acceptance Criteria or Constraints. Any other unmet
prerequisite (missing, external, cyclic, not ready, or ordered later) still keeps it `planned`.

### `/todo-next [id]`

Runs the given eligible `ready` item, or the first eligible `ready` item in the table if no ID is provided.
Marks the item `in progress` in `.local/TODO.md` before dispatching, so a crashed or
abandoned run is visible.

**Claude models (haiku/sonnet/opus):** Constructs a prompt from the spec and plan, spawns a subagent at the specified
model, then — once it returns — verifies the bookkeeping, re-runs the tests itself, and
spawns a **second, separate** subagent to review what the first one wrote (sonnet for
`Light`/`Medium` Effort, opus for `Heavy`). It adjudicates those findings, records a
`reviewed:` SHA in the plan, and reports the review outcome alongside the synopsis. The
SHA comes from `git stash create` (an unreferenced commit object that leaves the tree,
index, refs and stash list untouched); if that prints nothing it comes from
`git rev-parse HEAD`, and if either command fails it is `reviewed: dirty`, never HEAD.
The snapshot excludes untracked files. `/todo-loop` permits exactly `git stash create`,
for this marker and for fresh-scratch-clone validation probes the item's spec and plan
explicitly require. The
implementer reuses existing code before adding, and may edit a file the plan does not name
when placement requires it, recording why in the plan's Placement table. The item you get back has already had its obvious defects
removed, rather than leaving them for a hand-run `/review` to find later.

**Who did the work:** the run records `implemented_by: <model ID>` in the plan, the model
that actually wrote the code, which can differ from the recommended `model:`. Unless every
ID starts with `claude-`, no `reviewed:` marker is written.

**Non-Claude models:** Writes the raw prompt to `.local/<id>.PROMPT.md` and stops. Copy that file into your
external model session. When it finishes, run `/todo-checkpoint <id>`.

### `/todo-checkpoint <id>`

Validates a completed item against the DoD. The ID is required — with no
argument it lists the `done` and `in progress` items and stops.

Codex (`$todo-checkpoint TODO=<ID>`) and Cline run this same command file
through thin skills, so the rules here hold for all three. A board-built item
is checked out in a worktree under `/tmp`, reviewed and fixed there, and its
cards are archived when it passes; see
[README.todo-board.md](README.todo-board.md#checkpoint).

**It reviews whatever `/todo-next` has not already reviewed.** The main review happens in
`/todo-next`, right after the implementer stops; this command reads the `reviewed:` SHA
from the plan and reviews only what changed since: `git diff <reviewed>` plus every
untracked file the item created, whether or not it changed since, because the snapshot
cannot show untracked content. It skips the review only when that diff succeeds and is
empty and the item has no untracked files. Fixes adjudicated before the marker was
written are not in the delta. If `git diff <reviewed>` fails (for example the unreferenced
snapshot was garbage-collected), it runs the full review and says why. The checkpoint
creates no live marker; its orchestrator may only repeat the plan's fresh-scratch
`git stash create` probes, and the reviewer never writes to Git. With no marker (an
item implemented by hand), or when `implemented_by:` is missing, `unknown` or names a
non-Claude model, it runs the full review itself, whatever `reviewed:` says. Either way
the review comes *before* the tests, because adjudicating a finding changes code and the
test run has to validate the tree that will actually be committed. If you already ran
`/review` by hand, the existing `.local/REVIEW.md` is used instead of spawning a pass.

Reviews run in a **new** subagent, never the one that wrote the code — an agent
re-reading its own work sees the intent it had while writing, not the sentence on the
page. And each command runs **one** round: every fix is new code, so "review until clean"
never terminates. Two rounds over shrinking surfaces, spread across the two commands, is
where the yield flattens.

The change set comes from the `baseline:` SHA `/todo-next` writes into the plan file at
dispatch, so it is the same whether you checkpoint before committing, after committing,
or halfway through. Without a baseline the checkpoint falls back to uncommitted work,
then to locating the item's commit, and only then to reading whole files — reporting
which it used rather than degrading silently.

An ordinary defect found here is fixed in place and does not fail the checkpoint — that
is the process working. A finding that reveals a violated Constraint or a missed
Acceptance Criterion is a FAIL. Every finding ends applied, dismissed with evidence, or —
when it lies outside anything the item touched — tracked as a new `raw` TODO; "residual" is
not an outcome. Every command the plan's DoD names is re-run, a command that matches
nothing fails its item, and validation that cannot run here is reported as "not run",
never as a pass.

**Hermes items** (the plan's `## Commands` names `hermes-send`) follow different rules,
because the checkpoint cannot edit Hermes's files and each fix costs a round. The full
review happens once. A FAIL records `checkpointed: <sha>` in the plan, and a retry
reviews only the open Corrections and what changed since. Only wrong behavior, a security
problem, a violated Constraint, a harmful instruction or undelivered work fails the item.
Everything else becomes one follow-up row and a WARN. Documentation criteria cover only
the lines the item changed or the spec or plan names. The checkpoint never sends a round
itself; `/todo-next` does.

**Core (always checked):**

- Code review findings adjudicated
- Tests pass (auto-detects `go test`, `make test`, `npm test`, `pytest`), plus any
  additional suite the plan names
- Every acceptance criterion in the spec met
- Relevant docs updated if behavior changed
- No untracked technical debt (`// TODO` without a `.local/TODO.md` entry)

**Optional (only items declared in the plan):**

- ADR created
- Migration notes
- API changelog
- Smoke tests

Reports `PASS`, `FAIL`, or `WARN` per criterion and an overall verdict. On
`FAIL` the item's status rolls back to `in progress` — the index never claims
success for work that failed its checkpoint — and a `## Corrections` section is written
into the plan file naming each thing that must become true. That section is the only
channel that reaches the retry: `/todo-next` builds its prompt from the spec and plan
and never sees the checkpoint report, so a correction recorded only in chat is one the
next run is guaranteed to miss. A passing checkpoint deletes the section.

On `PASS` the item is **retired**, not marked done: the row is removed from
`.local/TODO.md` and `<ID>.spec.md` / `<ID>.plan.md` move to `.local/completed/`. A
generated `<ID>.PROMPT.md` is deleted rather than archived, being derived from the two
files that were just kept. Other rows frequently cite a retired ID for context — those
references stay resolvable against `.local/completed/`, so do not rewrite them or clear
the directory to tidy up.

A `PASS` or `WARN` then **commits the item** with `git autocommit`, after
rewriting `.local/COMMIT-MSG.txt` to describe that item alone. Each retired
item becomes one commit, which is what makes chaining work:
`/todo-next` → `/todo-checkpoint` → `/todo-next` … always builds on a
committed tree.

- A `FAIL` never commits.
- Because the alias runs `git add -A`, the checkpoint first checks that
  `.local/` is ignored and that every dirty path is this item's work. If
  anything else is in the tree it skips the commit and reports a blocker.
  This matters when you run `/todo-checkpoint` by hand, outside
  `/todo-loop`'s clean-tree check.
- A clean tree reports `NOTHING TO COMMIT` (the work was already
  committed) and still fixes ahead.
- A failed or skipped commit is reported as a blocker, and fix-ahead is
  skipped, so a chain stops rather than stacking the next item onto
  uncommitted work. The item is already retired and
  `.local/COMMIT-MSG.txt` is left in place: fix the cause, then run
  `git autocommit` yourself.

After a pass it reassesses priorities/dependencies and reorders the remaining queue, then **fixes ahead**: it audits the spec and plan of the item `/todo-next` will
run next, plus any planned or ready item that depends on the one just retired, against the
repaired tree — drifted anchors, renamed symbols, helpers it should now reuse, broken
validation commands — and repairs them in place without executing anything. Mechanical
corrections keep a `ready` item ready; a change to approach, scope, Acceptance Criteria or
Constraints drops it back to `planned` so you re-approve it with `/todo-ready`.

### `/todo-loop [--max-items N] [--max-fails 2] [--stall-minutes 20] [--check]`

The unattended driver. For each eligible `ready` item in table order, it runs
`/todo-next` and then `/todo-checkpoint`, which commits, before it starts the next
item. Every item therefore starts from a clean, committed HEAD. A FAIL retries
the item once against its `## Corrections`, then stops. The loop never marks
anything `ready` and never commits on its own; the only commit is the one
`/todo-checkpoint` makes.

It exists because an overnight chain once stalled for seven hours. A background
implementer hit a permission prompt in `acceptEdits` mode, and the orchestrator
had ended its turn to wait for a completion notice that never came. So:

- **Preflight** reads the session's permission mode with
  `~/.claude/bin/claude-permission-mode` and refuses `default`, `acceptEdits` and
  `plan`. The helper reports the newest mode recorded in the transcript, not the
  live mode; a slash-command-only session has been seen to record none and reads `unknown`, which
  warns once per run and continues. The loop rechecks whenever a dispatch
  returns, and stops on a prompting mode there
  (`permission mode <mode> at resume`), preserving the item's actual `done` or
  `in progress` status.
  It also stops on other `CronCreate` jobs in the session, and on a dirty
  tree that is not the work of the single in-flight item.
- **Each command runs in a fresh subagent.** Every `/todo-next` and
  `/todo-checkpoint` is dispatched to a fresh foreground Opus subagent, so the
  loop's own context holds gates and result lines rather than about 47KB of
  command text plus each item's diffs and reviews. The subagent ends with one
  `LOOP-RESULT` line, and the loop checks every field against the tracker and
  git before acting; a missing, malformed or contradicted line is a stop. An
  item whose work was committed elsewhere and pulled, such as a Hermes sync,
  passes with nothing to commit, as long as every commit since its baseline is
  already on the upstream branch. Accepted residual risk: there is no watchdog
  (the operator's choice on 2026-11-11, mirroring `/refactor-loop`), so a nested
  implementer or reviewer stuck on a permission prompt goes undetected. Auto
  mode, the preflight mode check and `cron-auto-mode-gate.py` are the guard.
- **An item abandoned by an earlier run is recovered, not a stop.** A session
  that hits its usage limit mid-item leaves the row `in progress`. The next run
  checks with `~/.claude/bin/todo-agent-live` that no agent in any session is
  still writing for that item. It then runs `/todo-checkpoint` on whatever was
  left, which either commits the work or writes `## Corrections` for a retry.
  That recovery FAIL does not count toward `--max-fails`. `--stall-minutes`
  (default 20) is how long an agent's transcript must be silent before that
  check counts it as no longer live.
- **Hermes is the one live service it may use.** An item whose plan names
  `hermes-send` in `## Commands` runs its Hermes rounds without asking, and pulls
  the commits Hermes synced with `git pull --ff-only`. The loop prints each prompt
  and reply. A round or pull that cannot be finished stops the run.
- Every event is appended to `.local/TODO-LOOP.log`. Every stop names its
  evidence, leaves the tree untouched and sends a notification.
- **Every plan it will touch passes `plan-loop-check`**, at preflight and again
  when the item is selected. `--check` ends with one verdict:
  `READY TO SCHEDULE`, `NOT FULLY UNATTENDED — stops before <ID> after at most
  <K> items`, or `NOT READY`. Only the first means the run should finish
  unattended.

To schedule it, start the session in auto mode, run `/todo-loop --check`, and
then create a `CronCreate` one-shot whose prompt invokes the `todo-loop` skill.
The command file's Scheduling section has the exact steps.

## Keeping the project cohesive

An implementing agent sees the spec, the plan, and the files it opens, so it tends to put
new code next to its caller, copy the nearest similar code, and add one more entry to
whatever hand-maintained list it touches. Each choice is locally reasonable; across many
items they add up to a pile of near-duplicate functions. The suite pushes back at each
step:

- **`/todo-spec`** names the existing helpers the approach should build on, and keeps a
  Constraint that forces a copy only when it is genuinely required.
- **`/todo-plan`** decides placement before anything is written: search for an existing
  near-equivalent, put new code in the module that owns the concern, and apply a rule of
  three — any copy, "mirror", or third hand-maintained copy of a list or constant must
  extract the shared piece or record why not. Its verifier checks the placement.
- **`/todo-plan`'s report and `/todo-ready`** show you every copy the plan keeps.
- **`/todo-next`** has the agent reuse before adding, and lets it edit a shared file the
  plan did not name rather than copy code to stay inside the plan's files.
- **`/todo-checkpoint`** reviews placement, and turns a consolidation too large for the
  item into a new TODO instead of a silent copy.

There is no cohesion phase, because items are independent. Follow-up TODOs are the
signal: when several pile up around one area, that consolidation belongs on the refactor
track, whose cohesion pass reviews many changes together.

### `/todo-help`

Prints a condensed reference of this entire system in the terminal.

## Definition of Done

The DoD has two tiers. The core tier is always required. The optional tier is declared per-item during planning — only
items explicitly included in the plan's checklist are checked at checkpoint time.

The spec and plan process is where optional items get surfaced. If the work warrants an ADR,
`/todo-plan` includes it. If it does not, it does not appear on the checklist and is not checked.

## Migrating an existing TODO list

If your repo already has a narrative TODO list, convert it to the index table format with `Priority`
and `Effort` (use `—` for effort you cannot size at a glance and P2 for unknown urgency) and run `/todo-spec <id>` on each item. The skill will detect that
the existing description is detailed enough and seed the spec file from it rather than asking redundant questions, and
it fills in `Effort` as it specs each one.
