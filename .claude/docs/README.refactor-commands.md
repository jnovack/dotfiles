# Refactor Skill System

A set of Claude Code slash commands for lifecycle-managed refactoring. Works in any repo. A human-authored plan feeds
into a machine-maintained per-refactor tracking file; agents execute one phase at a time and must pass a validated
checkpoint before the next phase begins. `.local/REFACTOR.md` is an **index** of every refactor in the repo — the same
role `.local/TODO.md` plays for the todo system.

## Why this exists

Large refactors fail silently. Subagents lose context between sessions, skip Definition of Done criteria, and leave the
codebase in an ambiguous half-migrated state. This system provides a structured handoff protocol: every phase is
model-assigned, dependency-ordered, and checkpoint-gated before it can advance. And, like `/todo-*`, it retires its own
work — a finished refactor leaves the index and lands in `.local/completed/`, so the index always shows live work only.

## Lifecycle

```text
PLAN.md → /refactor-init → REFACTOR.<kebab>.md + index row
        → execute phases (/refactor-next + /refactor-checkpoint, one at a time)
        → final checkpoint passes → row removed, file archived to .local/completed/
        → /adr (if any phase required one)
```

| Index status | Meaning |
| --- | --- |
| `planning` | `/refactor-init` has written the tracking file and the index row; no phase has started |
| `active` | at least one phase has started |
| `blocked` | a phase failed its checkpoint (`/refactor-next` retries with the `### Corrections` section), or its implementer reported a blocker (resolve it first); resume with an explicit `/refactor-next <kebab>` |
| _(row removed)_ | the final phase passed; the tracking file is now `.local/completed/REFACTOR.<kebab>.completed.md` |

Per-phase status inside the tracking file is still `Not started` / `In progress` / `Complete`.

## File layout

```text
~/.claude/commands/          <- these skill files (global, works in any repo)
  refactor-init.md
  refactor-next.md
  refactor-checkpoint.md
  refactor-loop.md
  refactor-status.md
  refactor-help.md

<repo>/.local/
  PLAN.md                             <- human-authored plan (input to /refactor-init)
  REFACTOR.md                         <- INDEX: one row per refactor
  REFACTOR.<kebab>.md                 <- one per refactor: phases, steps, session log
  REFACTOR.<kebab>.RUNNOTES.md        <- optional operator sidecar
  CODEX-PROMPT.<kebab>.md             <- generated prompt for a Codex phase
  completed/
    REFACTOR.<kebab>.completed.md     <- retired refactors
  .gitignore                          <- auto-created; excludes .local/ from commits
```

## `.local/REFACTOR.md` (the index)

```text
# Refactors

| Refactor | Status | Phases | Summary |
| --- | --- | --- | --- |
| cardsphere-wants | active | 3 / 5 | #wants page + POST /api/check-wants |
```

Maintained by the skills. `/refactor-init` adds the row, `/refactor-next` bumps `Status`/`Phases` and sets `blocked`
on an implementer-reported blocker, `/refactor-checkpoint` sets `blocked` on failure and **removes the row** when the
last phase passes. Do not edit it by
hand.

## `.local/REFACTOR.<kebab>.md` structure

```text
# Refactor: [Title]

## Intent           <- what is being built and why (marker-delimited)
## Hard Constraints <- must-not-change rules and API contract guards (marker-delimited)
## Model and Effort Guide
## Definition of Done  (marker-delimited)
## Design Map       <- modules, single sources of truth, placement table, follow-ups (marker-delimited)
## Session Handoff Protocol
## Orchestral Operation
## Test Command
## Phase Map        <- one row per phase: title, status, deps, model
## Session Log      <- append-only history

## Phase 1 — [Title]        (marker-delimited)
  **Baseline:** / **Reviewed:**   <- commit SHAs the checkpoint diffs and delta-reviews against
  **Unattended:** yes | no — <reason>   <- may /refactor-loop run this phase?
  Standard Preamble
  Step Index        <- status table for each sub-step
  Step 1.a ...
  ### Commands      <- exact shell commands the steps, DoD and checkpoint validation need
  ### Corrections   <- written by a failed checkpoint; mandatory scope on the retry
  Definition of Done

## Phase K — Cohesion pass  <- added by /refactor-init before the final validation/ADR phase
```

## Unattended phases and the phase gate

`/refactor-loop` runs with no operator, so a phase that reaches a denied or prompting command stops the loop mid-run.
Each phase therefore declares whether it may run unattended and lists the commands it needs:

````text
**Unattended:** yes
...
### Commands

```bash
go test ./...
git diff --check
```
````

- `**Unattended:**` is `yes` or `no — <reason>`, in the phase header, once.
- `### Commands` lists every shell command the phase's steps, its applicable Definition of Done and its checkpoint
  validation need, including the shared Test Command and its conditional validation rules. Lines are self-contained, name
  their working directory, and scratch work goes under `/tmp/<kebab>-phase-<N>/` in a fresh directory. The section runs to
  the next heading of level 1 to 3; level 4 and deeper headings stay inside it.
- The **actual last phase** defaults to `no — final phase needs the operator`. A cohesion phase is last only when it is
  appended last; `/refactor-init` normally places it before the final validation or release phase, where it gets the
  ordinary evidence-based yes or no.

`~/.claude/bin/plan-loop-check --phase N .local/REFACTOR.<kebab>.md` checks one phase (the block between its
`<!-- phase:N:start -->` and `<!-- phase:N:end -->` markers, outside code fences). It fails on ambiguous or missing
markers, a missing, duplicate, `no` or invalid `**Unattended:**` field, a missing, duplicate or empty `### Commands`,
and any shell command in any fence of the phase (steps, Corrections and Notes included) that a Bash deny or ask rule
matches. Neighbouring phases are never read. It is a policy lint only: a PASS does not authorize a denied or live
operation, and it cannot tell whether the prose steps name every command they need.

**No migration.** Existing tracking files are not rewritten. A legacy phase without the field or the section fails
the gate with a message naming what to add; add it yourself, or run that phase by hand with `/refactor-next`. The
same route handles a phase marked `no`: the loop will not run it, and `--through` does not override the field.

## Keeping the project cohesive

Every phase agent sees its own files and little else, so each one tends to put new code next to where it is used,
copy the nearest template, and add one more entry to whatever hand-maintained list it touches. Each choice is locally
reasonable; across many phases they add up to a pile of near-duplicate functions. Three mechanisms push back:

- **Design Map** — `/refactor-init` decides placement once, with the whole project in view: the modules involved, the
  single sources of truth, and where every new symbol lives. A "rule of three" forces an extract-or-justify decision on
  any step that says "mirror"/"copy" or adds a third hand-maintained copy. The map is pasted into every phase prompt.
- **Placement over file lists** — `/refactor-next` agents search for an existing near-equivalent before adding code,
  and may change a file outside **Files to modify** when correct placement needs it, recording why. The checkpoint
  treats a recorded placement edit as a WARN that widens the list, not a FAIL.
- **Cohesion pass** — an Opus phase near the end reviews the whole refactor's diff, and its only job is subtraction:
  parallel code paths, copied lists and constants, misplaced helpers, indirection that does not pay for itself.

The Phase Map and Step Index are maintained by the skills. Do not edit status values by hand.

## Model assignments

`/refactor-init` assigns a model to each phase during setup:

| Model | Work type |
| --- | --- |
| Haiku | Test-only phases, mechanical lookups |
| Sonnet | Implementation with any judgment, component architecture, test design |
| Opus | Central contracts that cascade into multiple later phases (use sparingly) |
| Codex | Fully-specified mechanical phases with no design decisions left to the agent |

## Commands

### `/refactor-init [plan-path]`

Converts a plan (`.local/PLAN.md` by default, or the path given) into
`.local/REFACTOR.<kebab-title>.md` and adds a row to the `.local/REFACTOR.md` index. Runs on **Opus** — the only point
where design judgment is applied to the whole plan.

Before writing anything, Opus reviews the plan for risks, gaps, and ambiguities, then asks clarifying questions. It
assigns a model to each phase, builds the Design Map and placement decisions, adds the cohesion phase, and checks for
spec completeness, weak Definitions of Done, dependency ordering issues, and parallel-safety conflicts. Answers are
incorporated before the file is written.

After writing, a **second, fresh Opus subagent** reviews the tracking file against the repository itself: it verifies
the plan's claims about current code, runs every mechanical DoD check to see whether it can pass within the phase's
scope, searches for references a rename would miss, and checks repo conventions, behavior parity, safety guards and
test-first coverage. The init agent adjudicates the report, asks the user any decisions it raises, and applies the
fixes. One round, logged as a `Review` row in the Session Log. The first review only checks the plan against itself;
this one catches what is only visible from the code, before any phase agent inherits it.

```text
/refactor-init
→ Derives the kebab title from the "# Plan: [Title]" heading
→ Reviews the plan, asks clarifying questions
→ Writes .local/REFACTOR.<kebab>.md with all phases, model assignments, and DoD
→ Creates .local/REFACTOR.md (if absent) and appends the refactor's row
→ Fresh Opus subagent reviews the file against the repo; findings adjudicated, decisions asked, fixes applied
→ Next: /refactor-status to confirm, then /refactor-next to start
```

### `/refactor-status [<refactor>]`

Read-only. Haiku.

- **No argument** — a dashboard of every refactor in the index: status, `N / M` phases, next eligible phase, last
  session-log row.
- **A kebab title** — the phase-by-phase view of that one refactor.

```text
═══════════════════════════════════════
 Refactor — [Title]
═══════════════════════════════════════

Phase 1 — [name]                        COMPLETE
  ✓ 1.a  [step description]             Sonnet
Phase 2 — [name]                        IN PROGRESS
  ✓ 2.a  [step description]             Sonnet
  → 2.b  [step description]             Sonnet
Phase 3 — [name]                        NOT STARTED — waiting on Phase 2

───────────────────────────────────────
 Next phase:  2 — [name]   Model: Sonnet
 Run:         /refactor-next [<kebab>]
═══════════════════════════════════════
```

### `/refactor-next [<refactor>]`

Runs the next incomplete phase whose dependencies are all complete. One phase per invocation — does not chain.

- **No argument** — the single index row with status `planning` or `active`; errors and lists them if 0 or >1.
- **A kebab title** — that refactor.

Records the phase's baseline commit, constructs a prompt from the shared sections (including the Design Map), the
Standard Preamble, phase steps, and closing instructions, then spawns a subagent at the assigned model. The prompt
carries the phase's full header (including **Unattended:**) and its `### Commands`, and tells the implementer to run
commands as listed: a needed command that is missing from the list, or one that is denied, is a blocker (partial path),
not something to improvise around. The Codex prompt gets the same content and rule.

**Claude models (Haiku / Sonnet / Opus):** foreground subagent. When it returns, it first classifies the result: blocked
or partial work stays open (Phase Map `In progress`, a `Partial` Session Log row, index `blocked` when blocked) and skips
the review. Otherwise it verifies the bookkeeping, re-runs the phase's tests, then spawns a **second, separate** Opus subagent to review what the first one wrote, adjudicates the
findings, records a `**Reviewed:**` SHA in the phase header, and bumps the index row. Reports the synopsis and review
outcome, and reminds you to run `/refactor-checkpoint` before the next phase.

**Codex:** cannot be auto-spawned. Writes the full prompt to `.local/CODEX-PROMPT.<kebab>.md` for the user to paste into
their Codex session.

When re-running a phase that failed its checkpoint, the subagent is instructed to skip steps already marked `Complete`
and to treat the phase's `### Corrections` section as mandatory scope — authoritative even over `Complete` marks.

### `/refactor-checkpoint [<refactor>] [phase]`

Validates the most recently completed phase against its Definition of Done, fixing every in-scope defect rather than
reporting it, then **fixes ahead**: audits the next phase's plan against the repaired tree and corrects it in place
without executing it. Run this after every phase.

- First argument is a kebab title → that refactor; a following number is the phase.
- First argument is a bare number, or none → the single active refactor from the index; the number is the phase.

Checks: **code review** (delta since the `**Reviewed:**` SHA, adjudicated before the tests), **tests**, **diff review**
(scope / fidelity / Hard Constraints), **code quality**, **technical debt**, **documentation**, **test coverage**,
**ADRs**, and the **DoD checklist** — every command a DoD item names is re-run, and validation that cannot run here is
reported as "not run", never as a pass. A finding ends applied, dismissed with evidence, or out of scope with a scope
reason; "residual" is not an outcome for a gap in code the phase touched.

```text
═══════════════════════════════════════
 Checkpoint — <kebab> — Phase N — [name]
═══════════════════════════════════════
 Code review      PASS — 3 findings: 3 applied, 0 dismissed
 Tests            PASS
 Diff review      PASS — scope | fidelity | constraints
 ...
 DoD checklist    PASS — 4 of 4 items met
 Next-phase plan  REPAIRED — 3 corrections
───────────────────────────────────────
 Overall:  PASS — phase is complete
═══════════════════════════════════════
```

On **FAIL**: the phase rolls back (`In progress` in the Phase Map, `blocked` in the index), a `### Corrections` section
is written into the phase, and the report lists exactly what must be fixed. `/refactor-next <kebab>` re-runs it.

On **WARN**: phase can advance; flags what to revisit.

On **PASS**:

- **more phases remain** — Step Index and Phase Map are confirmed `Complete`, the index `Phases` count is bumped, the
  next phase's plan is audited and repaired (it stays `Not started`), and you are told to run `/refactor-next`. The
  audit also reconciles the next phase's `### Commands` with its steps, DoD and Test Command, then reports the
  `plan-loop-check --phase` output. If operator work or unavailable validation prevents unattended execution it records
  `no — <reason>`; that is a legitimate plan outcome, not a checkpoint failure.
- **this was the last phase** — the refactor is **retired**: the index row is removed, and
  `.local/REFACTOR.<kebab>.md` (plus any `.RUNNOTES.md`) moves to `.local/completed/REFACTOR.<kebab>.completed.md`. If
  any phase's DoD required an ADR, you are reminded to run `/adr`.

### `/refactor-loop [<refactor>] [--through N] [--max-fails 2]`

Runs the checkpoint → handoff → commit → next-phase cycle unattended, so phases advance without an operator at each
step. The kebab title resolves as in `/refactor-next`.

```text
/refactor-checkpoint <kebab>        (fresh Opus subagent)
  FAIL       → /refactor-next <kebab> (fresh Opus subagent) (executes ### Corrections); no Codex, no commit; back to checkpoint
  PASS/WARN  → codex-run <job> <job>/prompt.txt  ($refactor-handoff PHASE=<n> NEXT_PHASE=<n+1> ...; background Bash)
             → verify the exit file, diff scope and the Test Command itself
             → git autocommit (only if .local/COMMIT-MSG.txt exists)
             → /refactor-next <kebab> (fresh Opus subagent); back to checkpoint
```

- `--through N` — last phase it may run. Default: every phase except the final one, which needs the operator.
- `--max-fails K` — consecutive checkpoint FAILs of one phase before it stops. Default `2`.

For a Codex phase at step 6, prompt generation is pending execution: the loop
runs that prompt before applying its execution-return guards or checkpointing.
A Corrections entry or FAIL retry that returns only a manual Codex prompt
stops with its path for the operator; it does not checkpoint the previous run.

Each checkpoint and `/refactor-next` runs in a fresh `general-purpose` Opus subagent that returns a `LOOP-RESULT`
line. The loop confirms it against new Session Log evidence before acting (prompt generation is verified by its fresh
file), and keeps the gates, Codex handoff, commit and FAIL count itself. This keeps a long run's context from growing
by about 55KB of command text per cycle.

Every launch is gated with `plan-loop-check --phase N`. Preflight checks the entry phase (even one already `Complete`
and awaiting its checkpoint) and each incomplete phase through `--through`: a failing first phase stops the run, a later
failure is reported and the loop finishes the earlier safe phases. It is rerun before the checkpoint of the target
phase and before **every** `/refactor-next`: the Corrections entry row, the FAIL retry and the next phase, Codex
phases included, since Corrections, operator edits or a handoff's plan repairs can change commands after preflight. A
failure stops with the checker's `FAIL` lines; the loop never edits a plan to get past its own gate. A missing checker
also stops it.

When Codex is out of usage (plan limit, quota, credits, spend cap or a 429 past its retries, classified by
`~/.claude/bin/codex-job-status`) and left the tree untouched, the loop fails open instead of stopping: it skips that
and every later handoff (the checkpoint already reviewed the phase), runs Codex phases with a Sonnet stand-in on the
same prompt, and files a TODO per unreviewed phase.

It stops on the limit, the fail cap, any other Codex failure or out-of-scope edit, red tests, a failed commit, an unanswered
Blocking Question in the next phase, a phase failing the gate above, a blocked, partial or unexecuted `/refactor-next` result (Claude or Codex), a phase blocked
on dependencies, or a missing `codex` binary, and ends with a report plus any TODO IDs filed.
Invoking it grants `git autocommit` at that one step only; it never pushes, deploys, executes Playwright or writes to a
live service. To fire it once later, use `CronCreate` (one-shot, session-only, fires only while the REPL is idle) with
the prompt `/refactor-loop <kebab> --through <N>`.

### `/refactor-help`

Prints the reference guide (lifecycle, files, index format, command sequence, model tags).

## Typical session

```text
/refactor-init            <- convert PLAN.md, assign models, ask questions, add index row
/refactor-status          <- confirm the generated plan looks right
/refactor-next            <- execute Phase 1
/refactor-checkpoint      <- validate Phase 1 before advancing
/refactor-next            <- execute Phase 2
/refactor-checkpoint      <- validate Phase 2
...
/refactor-checkpoint      <- last phase passes: refactor retired, file archived
/adr                      <- if a phase DoD required one
```

With more than one refactor live at once, pass the kebab title to `/refactor-next`, `/refactor-checkpoint`, and
`/refactor-status`.

## Codex workflow

For phases assigned Codex, `/refactor-next` writes the full prompt to `.local/CODEX-PROMPT.<kebab>.md`. Paste it into
your Codex session. When Codex finishes:

1. Confirm tests pass.
2. Confirm the Step Index and Phase Map rows in `.local/REFACTOR.<kebab>.md` are marked `Complete`.
3. Run `/refactor-checkpoint <kebab>` to validate the Definition of Done.

## Relationship to `/audit-*`

`architecture-audit-init` and `/audit-next` are a **separate** system for architecture audits. They use a root-level
`REFACTOR.md` with a different layout and deliberately avoid the `/refactor-*` namespace. Don't cross the two.
