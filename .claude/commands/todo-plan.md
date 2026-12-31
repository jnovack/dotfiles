---
description: Turn a spec'd TODO item into an implementation plan with a model tag and DoD checklist, then have Codex review it (skip with "no review") and mark it ready if the review passes and Claude agrees
argument-hint: <id> [--no-review]
---

# /todo-plan

Turn a spec'd TODO item into an implementation plan with a model tag and DoD checklist,
then have Codex review it.

Before any successful tracker update or default queue selection, read and apply
[Priority and order](../docs/README.todo-commands.md#priority-and-order).
It defines the table schema, priority assessment, dependency checks, stable
ordering and reporting. Invalid invocations that stop at a gate stay read-only.

## What to do

### 1 — Load the spec

The ID is the `CATEGORY-DESCRIPTOR-##` token, wherever it sits in the arguments. If
the other words clearly ask for no review (`--no-review`, `no review`, `skip review`,
`without review`, `just plan` or similar), skip step 6b and nothing else: step 5 still
runs. Judge only the words outside the ID, so `FEAT-REVIEW-01` alone is no opt-out.

Read `.local/todos/<id>.spec.md`.

- If the file does not exist: report "No spec found for <id>. Run `/todo-spec <id>` first." and stop.

Apply [step 1a](#1a--gate-on-an-unmerged-prerequisite) next: it can stop the command,
and nothing below may change anything first.

Read `.local/TODO.md` and check the item's status:

- `raw`: suggest running `/todo-spec <id>` first and stop.
- `planned` or `ready`, with a plan file and no released board chain: [re-audit](#1b--re-audit-an-existing-plan)
  instead of planning again.
- any other `planned` or `ready` item, `in progress` or `done`: report the current status and ask if the user wants to re-plan. If no, stop.
- `spec'd`: proceed, unless the item is all operator work. That gets no plan
  ([One item, one plan](../docs/README.todo-commands.md#one-item-one-plan)): say the item
  waits on the operator, and stop.

**An item on the board.** When `.local/todos/<id>.board.json` exists and the item is going
to be planned again, first run `~/Source/dotfiles/bin/todo-board drop <id>`
([Drop](../docs/README.todo-board.md#drop)): its cards belong to the old plan, and a
released chain refuses the push in step 6c. Dropping a released chain loses commits not
yet pushed, so ask before it does, in the re-plan question when there is one. If `drop` fails
or refuses, report its line and stop with the plan unchanged.

### 1a — Gate on an unmerged prerequisite

Work built on the board reaches the default branch only when its pull request merges, so
a plan written before then is anchored on code that is not there. Check each ID in the
row's `Prerequisite` cell and the spec's **Dependencies**. Stop, changing nothing, when
one of these holds:

- It still has a row and is built on the board: `.local/todos/<prerequisite>.board.json`
  exists, or its plan has `## Cards`.
- It still has a row and no plan, it is not all operator work, and
  `~/Source/dotfiles/bin/todo-board status` prints `board: on`: where it gets built is not yet
  decided.
- Its pull request is not merged and pulled, by the check in
  [Prerequisite](../docs/README.todo-commands.md#prerequisite).

Report the prerequisite, what it waits on (its plan, its checkpoint, or merging and
pulling its PR) and that `/todo-plan <id>` runs once that is done. A prerequisite built
without the board does not stop the plan: the checkpoint's fix ahead re-anchors it.

### 1b — Re-audit an existing plan

An existing plan usually needs only to catch up with the tree, at a fraction of a full
run. Apply [`/todo-checkpoint`](todo-checkpoint.md) step 6, items 1–5, to this item, and
cover its `## Cards` the same way, re-checking step 3e's budgets and `local:`. Do the
audit yourself: it runs no subagent and no Codex review unless it writes new cards.

A plan with no `## Cards` section, in a repo where `~/Source/dotfiles/bin/todo-board status`
prints `board: on`, gets steps 3g and 3e, which write cards and a new `local:` verdict
where the plan allows.

**New cards** are a new `## Cards` section, or a card added or split into an existing
one; repairing an anchor, command or name in a card is not. No review has seen them, so:

1. Set a `ready` row to `planned` as soon as they are written: its approval did not cover
   them. A verdict that then removes every new card restores the status and ends this list.
2. Run step 5's subagent for jobs 8 and 9, adjudicate its report, then run step 5b.
3. Run step 6b as written, with `codex-handoff`'s Cards prompt, which reviews the cards
   on Sol. Only the opt-out found in step 1 skips it.

Then run step 6c if the plan has cards, and report what changed, the row's status and,
when the audit wrote new cards, step 7's `Codex review:` line.

Plan in full instead, from step 2 and after the board rule below, when the user asks for
that ("from scratch", "full re-plan"), or when the audit finds that the plan no longer
covers the spec or that the plan's approach no longer works, and say which. A *spec*
approach that no longer works goes back to `/todo-spec`, as step 6 item 4 says.

### 2 — Recommend a model

Choose based on the complexity described in the spec:

| Complexity | Model |
| --- | --- |
| Mechanical — doc updates, renaming, cleanup, config, simple test additions | haiku |
| Standard implementation — new features, refactors, multi-file changes | sonnet |
| High complexity — cross-cutting architectural changes, ambiguous requirements, deep analysis | opus |

Record this as the `model:` field. The user can edit the plan file to override, including setting a non-Claude model (e.g. `codex`, `gemini`).

**Model is not Effort.** Model is how hard the reasoning is; the `Effort` column
in `.local/TODO.md` (set by `/todo-spec`) is how much code, time, and token
budget the work takes. They often align but not always — a big mechanical rename
is `haiku` + `Heavy`; a one-line concurrency fix is `opus` + `Light`. Do not
copy one from the other.

### 3 — Anchor the steps in the current tree

Steps are executed later, by an agent that trusts them. Every file path, symbol
name, type signature, and line number you write is an instruction it will
follow without checking. Open each file you cite and confirm the anchor before
writing the step. Cite symbol names alongside line numbers — a line number is a
snapshot and the symbol is the durable reference.

Where the spec's approach depends on something existing (a helper, a fixture, a
field, an interface), name it in the step with its actual location, not as a
description the executing agent has to resolve on its own.

### 3b — Decide placement for the project, not the neighborhood

The implementing agent sees the spec, the plan and the files it opens. Left to itself
it puts new code next to its caller, copies the nearest similar code, and adds one more
entry to whatever hand-maintained list it touches. Each choice is locally reasonable;
across many items they produce a project of near-duplicate functions with no coherent
shape. The plan is the cheapest place to decide where code belongs.

For each function, type, constant, file or list entry the Steps will add or move:

1. **Search for an existing near-equivalent first** — the code graph's semantic search
   where the repo has one, then grep by behavior rather than by name. If one exists, the
   step extends or reuses it.
2. **Place it in the module that owns the concern**, per the conventions file's
   architecture rules and the modules around it. A helper whose siblings live in a
   shared package goes there, even when only one caller exists today.
3. **Apply the rule of three.** A step that copies an existing block, "mirrors" another
   component, or adds the third or later hand-maintained copy of a list, constant or
   mapping must either extract the shared piece (as an earlier step) or record why the
   copy stays, plus the test that keeps the copies aligned. "The original is unexported"
   or "lives in another package" is not a reason by itself — exporting or moving it is
   usually the smaller long-term change. If a spec **Constraint** forbids touching the
   original, ask the user rather than defaulting to the copy.

Record the decisions in the plan's `## Placement` section. An extraction larger than
the item can absorb is a new TODO (`/todo-add`), named in the report, not a silent copy.

### 3c — Make it runnable unattended, or say it is not

Every plan is written to run under `/todo-loop` with nobody at the keyboard. An agent
that meets a prose instruction ("in a disposable scratch copy", "confirm against the
cluster") picks a command for itself. If that command is denied or prompts, the run
stops. On 2026-10-30 an overnight loop stopped at its first checkpoint because a plan
said "scratch copy" without naming a command, and the agent chose `rsync`, which the
global deny list blocks in every permission mode.

- **Name every shell command** the implementer or checkpoint must run in a
  `## Commands` section, as a `bash` fence: build, test, race, lint, Docker/E2E, scratch
  copies, mutation checks, cleanup. A Step or DoD row that needs a shell action cites
  the command from that section, and never describes the action only in prose.
- **Each line runs on its own in a fresh shell.** Shell variables do not survive between
  tool calls, so a line must not depend on a variable an earlier line set. Join dependent
  commands with `&&` on one line.
- **Scratch work goes under `/tmp/<id>/`** (lowercase ID), created with `mkdir -p` and
  copied into with `cp -R . /tmp/<id>/<name>/`. The path is fixed, so the implementer,
  the checkpoint and a retry all find the same place. Run commands inside it in a
  subshell, `(cd /tmp/<id>/<name> && …)`, so the session's working directory never
  moves into the copy. Mutations inside the copy are made with the Edit tool, never
  with `sed -i`, which prompted unattended on 2026-10-21. Never delete the copy:
  `rm -rf /tmp/…` matches the `rm -rf /*` deny rule, and the next `cp -R` overwrites
  the copy anyway.
- **Use only commands the permission settings allow.** `~/.claude/bin/plan-loop-check`
  (step 5b) checks every shell fence against the Bash `deny` and `ask` rules. Choose a
  permitted equivalent; never plan around a denial.
- **Declare the result** in the frontmatter: `unattended: yes`, or
  `unattended: no — <reason>` when a step inside this plan needs the operator (work
  that comes after it is a split, step 3d). That includes live or
  external services, credentials, a privileged or destructive action, a judgment call,
  or a command with no permitted equivalent. `no` is a legitimate answer. An item that
  cannot run unattended must say so here, where the operator sees it in step 7's report
  and at `/todo-ready`, rather than at 3am.
- **Sending to Hermes is not a reason for `no`** (operator, 2026-12-24). A plan that
  briefs Hermes through the `hermes` skill's scripts needs no approval, although Hermes
  is a live service with its own key. Name the `hermes-send` commands in
  `## Commands`. The other reasons above still apply to the rest of the plan.

### 3d — One item, one plan

Apply [One item, one plan](../docs/README.todo-commands.md#one-item-one-plan): the
implementer must be able to meet every Acceptance Criterion by finishing the Steps,
before it reports `done`. `/todo-spec` splits such work, but some of it only shows once the
steps are written. For criteria that need a later step or the operator:

1. Move them out of this spec into a new spec with the next number in the group, and
   add its row: `spec'd`, with this ID as `Prerequisite`.
2. Point rows that need the later work at the new number.
3. Plan only what is left. Never write a "part B", an operator section after the Steps,
   or a DoD box the implementer can't tick.

### 3e — Decide whether Qwen4 may implement it (local:)

Write `local: yes — <basis>` or `local: no — <first failing rule>` in the plan's
frontmatter; a missing field means `no`. The test is how much the implementer
must write and read, never how many files it touches: one line in each of five
files is easier than one 150-line test class. In TEST-TODOEVAL-02 shipped size
did not predict success, and what Qwen4 had to read did: a 10-file, 688-line
item succeeded while a 5-file, 287-line item looped re-reading its files.

Write this verdict after steps 3f and 3g, because with cards the size budgets
judge each card. `yes` means Qwen4 may build the plan: on the board card by card
when it has cards, otherwise in Cline in one session.

**Eligibility: every `yes` needs all of these.** The two size budgets apply to
each card, and to the whole plan when it has no cards. Every other eligibility
rule judges the whole plan.

- `unattended: yes`, and `plan-loop-check` passes.
- **About 200 authored lines or fewer, tests included.** Authored means code the
  implementer composes from the plan's description: new logic, new tests, a
  rewritten function. Edits that apply decided text cost nothing, in any number
  of files: a value or short block the plan gives literally, a block moved or
  deleted by its exact text, a rename. Estimate the authored lines from the
  Steps and `## Tests` and put the estimate in the basis. With cards, the basis
  gives the largest authored and read estimates with their card numbers (they
  may be different cards). All 6 items within about 215 shipped lines were
  usable in TEST-TODOEVAL-01. A docs-only card or plan has no authored-line
  limit, only the read budget.
- **On a card, 200 is a ceiling, and a new test harness is its own card.** A
  card estimated over 200 is split, however close. The card that creates a new
  test file carries one test, the one that shows the harness runs; the rest
  start in the next card. A later card may extend the stubs or fixtures and add
  its tests, under the same ceiling. A card runs against a time cap,
  and a local model spends it mostly generating: a harness and its tests
  together can use it all before a line is written.
- **2,000 lines to read or fewer**, counted with `wc -l`. A card counts
  its delivered text (shared preamble, body, appended Verify line and fixed
  worker rules) plus each file or line range it names; the worker never sees the
  spec or plan. A file an earlier card creates or grows counts at its estimated
  size when this card reads it. A plan with no cards counts the spec, the plan,
  and each file or line range the Steps have the implementer read or edit. The
  limit is fixed, not derived from the loaded window, and leaves room for
  re-reads, edits and command output. The TEST-TODOEVAL-02 failures were reads
  that overflowed the window. Put the count in the basis.
- A card over either budget is split. When it cannot be, the verdict names the
  card and the budget, in this form, and the cards are removed (step 3g):
  `no — card <N> over the <authored|read> budget`
- None of: `model: opus`; live or external services, deploys, credentials, or
  network or web lookups during the run; new dependencies; delivered changes
  outside the repo tree; `hermes-send` in `## Commands` (the hermes skill is
  Claude-only); an open design choice left to the implementer.

`model: haiku` is a strong signal, not a requirement: 7 of 7 haiku plans Qwen4
ran in Cline passed checkpoint. A `sonnet` plan within both budgets, with its
design decided, is eligible too.

Disposable work in `/tmp/<id>/` or other scratch locations is allowed for a
`yes` plan, mutation copies included; only delivered changes must stay in the
repo (operator, 2026-12-27).

**Shape rules: a `yes` plan meets all eight.**

1. **The fix is decided.** Steps state the change and name any helper to reuse.
   Left an open problem, Qwen4 rebuilds what already exists.
2. **Every edit is anchored.** Each step names the file and the exact text, task
   or function it changes or follows. Give text literally only where it is short
   and already decided: a value, a `when:`, a comment or doc line the spec words.
   Describe authored code by its behavior, the names and signatures it uses, and
   the helpers it reuses. Writing the implementation into the plan, inline or as
   a `.patch`, does the work at plan time and saves nothing, so it never earns a
   `yes`.
3. **What to read is bounded.** List the files; any over about 800 lines gets
   line ranges or function names. Whole-file reads overflowed or looped. The
   list is what the read budget counts.
4. **Every check states its pass condition**, and limits suite output to
   failures where the runner allows. Cases with a verify command passed it.
5. **New tests are specified in `## Tests`** (step 3f), each with the
   `/tmp/<id>/` mutation that must fail it. Qwen4 has written vacuous tests.
6. **External facts are settled** under "Known, don't research". Qwen4 writes
   unchecked API forms as fact, or burns turns researching them.
7. **Stops are mechanical**, tied to a command result, never to time or effort.
   Qwen4 ignores prose stop rules.
8. **Literals stand alone**, with no example or aside on the same line. Qwen4
   copies prompt text literally.

With cards, the shape rules apply to each card's own text. The worker sees no
plan heading, so the card or the shared preamble carries the test cases (rule 5)
and the settled facts (rule 6). The mutations stay in `## Tests` for the
checkpoint.

Where the rules don't settle it, decide, and say why in the basis. A `yes` plan
meets the shape rules in its own Steps and Commands, or in its cards; one that
can't is `no — <rule>`. Claude's `/todo-next` and `/todo-loop` ignore the field;
Cline's `/todo-next` takes only `yes` plans without cards.

Cost is never a reason for `no`, however small the item. Qwen4's tokens are
free, and a handoff through `cline-run` costs Claude one extra cached turn and
a few thousand new tokens. The Claude implementer it replaces writes about 45k
tokens fresh before its first tool call.

### 3f — Specify the tests

The implementer writes both the code and its tests, so a misreading of the spec
goes into both and the test passes anyway. The plan fixes what each test expects,
written by someone who read the spec and the tree and is not writing the code.
Every plan gets a `## Tests` section, whatever its `model:` or `local:`:

- **Where**: the test file and the class or function it goes in.
- **What it proves**: the Acceptance Criterion or Constraint it guards, in one line.
- **Cases**: the inputs or fixtures, and each case's expected outcome as a
  concrete value or condition taken from the spec or the tree, never from
  running the new code. Include the negative cases the change can meet: invalid
  or missing input, permission denied, partial failure, and the defect the item
  exists to remove.
- **Mutation**: the edit in `/tmp/<id>/` that must fail it, and the expected
  failure (an assertion failure, not an import error or a skip).
- **Reuse**: the existing helpers, fixtures and test classes it builds on.

Flesh the tests out; do not write them. The cases and expected outcomes belong to
the plan, and the test code belongs to the implementer. An entry is complete when
any two implementers' tests would pass and fail on the same changes. The
implementer must not change a planned expectation to make its code pass: where
one looks wrong, it stops and reports. A plan with no testable behavior, such as
docs only, says so in one line with the reason.

### 3g — Write cards for the board

Do this before writing the step 3e verdict. Skip it when a whole-plan rule of
step 3e already rules the plan out.

Run `~/Source/dotfiles/bin/todo-board status`. Write no `## Cards` section unless it
prints `board: on`, and none when the plan's checks cannot run on the Hermes
host (the `verify` rules in [Cards](../docs/README.todo-board.md#cards)), or when it
changes `.github/` (or `templates/` in terraform), which `gh-pr` refuses. A plan
without cards is judged as a whole, and skips step 6c.

Otherwise add a `## Cards` section before `## DoD Checklist`, in the format and
under the rules of [Cards](../docs/README.todo-board.md#cards). The cards carry
the Steps and `## Tests` to a worker that cannot read this plan, so each card
stands alone. The worker sees `origin`'s default branch, not this working tree. Each
card becomes one commit, so its title is a Conventional Commits subject and it must
change a file. Pick each card's model.

Split until every card fits step 3e's budgets and shape rules. The plan's total
size does not count against a carded plan.

A final verdict other than `yes` has no `## Cards` section, including stale
sections on a re-plan and whenever step 5, 5b or 6b turns it to `no`: step 6c
and `/todo-ready` push and release any plan that has one. Removing the section
never calls `drop` or edits a board sidecar.

### 4 — Write the plan file

Write `.local/todos/<id>.plan.md`:

````markdown
---
id: <ID>
model: <haiku|sonnet|opus>
created: <YYYY-MM-DD>
unattended: <yes | no — reason>
local: <yes — basis | no — rule>
---
<!-- Status lives in .local/TODO.md only — never here. -->
<!-- /todo-next adds `baseline: <sha>` to the frontmatter when it dispatches;
     /todo-checkpoint reads it to find this item's change set. Do not set it here.
     The run also adds `implemented_by: <model ID>`, the model that did the work;
     `model:` above is only the recommendation. -->

## Overview

<1–3 sentence summary of the approach.>

## Steps

<Numbered implementation steps. Specific enough that a subagent can execute without inventing
type signatures, method names, or file paths.>

## Tests

<From step 3f. One entry per test: where it goes, what it proves, its cases with expected
outcomes (negative cases included), the mutation that must fail it, and what it reuses.
The implementer writes the test code and must not change an expected outcome.>

## Placement

<From step 3b. "None — modifies existing code only." when nothing is added or moved.>

| New or moved | Lives in | Reuses / extends | Why not shared (or: shared) |
| --- | --- | --- | --- |
| `<symbol or file>` | `<path>` | `<existing helper>` | <reason> |

<The implementer appends a row for anything it adds that this table did not anticipate,
and for any file it changed outside the Steps for placement.>

## Commands

<From step 3c. Every shell command the implementer and checkpoint run, verbatim, one
self-contained line each. Steps and DoD rows cite these rather than restating them.>

```bash
go test ./...
go test -race ./...
```

## DoD Checklist

### Core (always required)
- [ ] Tests pass
- [ ] Relevant docs updated if behavior changed (README, API docs, doc.go, etc.)
- [ ] No untracked technical debt — no new `// TODO` or `// FIXME` without a corresponding .local/TODO.md entry

### Optional (delete any that do not apply to this item)
- [ ] ADR created in docs/decisions/
- [ ] Migration notes written
- [ ] API changelog updated
- [ ] Smoke tests added or updated
````

Remove the optional items that are not relevant. Include only those that the spec's scope warrants.

### 5 — Verify the plan against the tree

The plan is where a spec's approach becomes concrete enough to be wrong in
mechanical ways: an anchor that has drifted, a symbol that was renamed, a
signature that does not match, a step whose prerequisite the previous step never
produces. `/todo-next` dispatches this file verbatim, so an error here is an
error the implementing agent inherits as instruction.

Spawn **one `general-purpose` subagent on `model: sonnet`, in the foreground**,
report-only. This pass is never skipped or replaced by the planner's own testing.
Give it the plan file, the spec file, and the repo root, with these jobs:

1. **Resolve every anchor.** For each file path, symbol, signature, and line
   number cited in the Steps: does it exist, and does it say what the step
   assumes? Report **VERIFIED**, **DRIFTED** (exists, different location or
   shape — give the current one), or **MISSING**.

2. **Check each step is executable in order.** Does any step depend on a state
   no earlier step establishes? Does any step prescribe an API, helper, or test
   harness that cannot do what the step needs? Does every validation or DoD command
   work as written and match something (dry-run it where that is non-mutating:
   `make -n`, `go test -list`, a grep)? Name the step number.

3. **Check the plan covers the spec's Acceptance Criteria.** Every criterion
   should be met by the time the implementer finishes the Steps. Report any criterion
   no step produces, any that waits on a later deploy or the
   operator (step 3d), and any step that goes beyond the spec's scope.

4. **Check placement.** For each Placement row and each step that adds code: does an
   existing near-equivalent already do the job (search by behavior, not name)? Is the
   location the module that owns the concern? Report every copy, "mirror" or
   third-copy step without a recorded decision, and every copy justified only by
   visibility ("unexported", "other package").

5. **Check it runs unattended.** Report every shell action a Step or DoD row
   describes in prose without a matching line in `## Commands`. Report every
   `## Commands` line that depends on a variable or `cd` from an earlier line, and
   every step that needs a human, a live or external service, or credentials while
   the frontmatter says `unattended: yes`.

6. **Review any code the plan supplies.** A patch, or a code block the implementer
   is told to copy, is an implementation: review it as one, against the Acceptance
   Criteria and Constraints. Check that each guard test fails when the behavior it
   names is reverted, that comments and docs claim only what is true, and that no
   existing reason was dropped. The implementer will apply it without judging it.
   (Seen 2026-12-23: the planner tested its own patch and skipped this pass, and
   the checkpoint found six defects, five of them entirely the patch's.)

7. **Check the tests.** For each `## Tests` entry: is each expected outcome
   concrete and taken from the spec or the tree? Would the test as described
   fail on its mutation, and does that mutation break the behavior the entry
   names? Report every Acceptance Criterion, Constraint or obvious negative case
   no entry covers (step 3f).

8. **Check the `local:` verdict.** For a `local: yes` plan, report each
   eligibility rule (step 3e) it breaks and each shape rule it misses. Recount
   the authored lines and the read budget for every card when the plan has
   cards, and for the whole plan otherwise. Check shape against each card's
   delivered text, or the Steps and Commands without cards; the other
   eligibility rules stay whole-plan. A miss is fixed in the plan (an oversized
   card is split) or turns the field to `no — <rule>`, which removes the
   `## Cards` section.

9. **Check the cards**, when the plan has `## Cards`. A worker sees only the
   shared preamble and its own card: report any card that depends on the plan,
   the spec or another card's text. Report any `verify` and `expect` pair that
   an empty run can pass, such as zero tests collected, or a check that already
   holds before the card's work is done.

Tell it that an empty report is an acceptable outcome, that it must not edit any
file, and that it must not propose a different approach — the approach was
settled in the spec. Placement is not approach: where code lives is in scope, what
it does is not. It reports mechanical defects in the plan, not opinions about it.

**Then adjudicate the report yourself**, confirming each finding against the
tree before correcting the plan. A finding that reveals the *spec's* approach
cannot work is not a plan fix: say so and send the item back to `/todo-spec`
rather than quietly redesigning it here.

One verification round. Do not re-spawn over your own corrections.

### 5b — Run the loop-safety check

```bash
~/.claude/bin/plan-loop-check .local/todos/<id>.plan.md
```

`PASS` → continue. On a `FAIL` naming a denied or ask-rule command, replace it with a
permitted equivalent that does the same job and run the check again. If no permitted
equivalent exists, set `unattended: no — <the command and why>`, and turn a
`local: yes` into `local: no — unattended` and delete any `## Cards` section.
Neither `plan-loop-check` nor Cline's preflight reads `unattended:`, so a stale
`yes` would let Cline select the item.
The check then fails for that reason, which is the honest result: the item is still
plannable, but it cannot run in the loop. Never edit settings to make a plan pass. A missing helper
(not executable) is reported in step 7, not skipped silently.

### 6 — Update .local/TODO.md

Change the item's status from `spec'd` to `planned`. When re-planning a `ready`
item, set `planned` too: the approval was for the old plan. Reassess priority and
queue position from the concrete plan, dependencies and any newly verified impact.
Maintain the queue under the shared policy, preserving explicit
operator assignments and all unrelated lifecycle statuses.

Re-check the `Prerequisite` column against the plan. If the Steps depend on
another tracker item the spec did not name, or drop one it did, correct the
spec's **Dependencies**, then the cell (immediate IDs only), and say so in the
report.

Re-check the `Effort` column against the enumerated Steps. `/todo-spec` set it
from the grounded spec; if writing the concrete steps revealed the item is
larger or smaller than it read (more files touched than expected, a migration
the spec did not call out, or conversely a change that collapsed to a few
lines), update the value. Note the change in the report if you make one.

### 6b — Codex design review

Skip this step if step 1 found an opt-out. The row stays `planned`.

Start only after step 5's subagent has returned and you have adjudicated its report:
Codex edits the same spec and plan files.

Invoke the `codex-handoff` skill for this ID at its prep boundary, including its
question round. It owns the prompt, the dispatch and the checks on the job. **This step
owns the row's final status**: Codex may write `ready` itself, but here its pass is only
half of the decision.

If the skill reports that Codex may still be running, edit nothing more. Go to step 7
and warn that Codex can still change the spec, plan and row. Otherwise:

1. If Codex wrote `ready`, set the row back to `planned` before judging anything. An
   interrupted session then cannot leave an unjudged `ready` for `/todo-loop` to run.
2. If Codex changed the plan, run step 5b again, re-check `local:` against step 3e
   (per card when the plan has cards; a verdict that turns `no` deletes the
   `## Cards` section), and re-check the `Prerequisite` and `Effort` columns as in
   step 6, whatever the outcome. Do not repeat step 5.
3. Decide:
   - **No pass** — Codex did not start, was unavailable or out of usage, failed,
     reported a blocker, or left a question the user has not answered. The row stays
     `planned`. Codex may have stopped mid-edit, so report any spec or plan changes it
     left; do not revert them.
   - **Pass** — Codex finished the review with no blocker and no open question. It also
     counts as a pass when an unmet prerequisite is the only thing Codex held back
     `ready` for: Codex wants every prerequisite satisfied, while `/todo-ready` accepts
     a pending one, and its rule decides below. Read every change Codex made to the
     spec, plan and row. Agree only if each claim is true in the tree, the spec still
     asks for what the user asked for, nothing was added that its goal does not need,
     and Codex edited nothing else.
     - **You agree, and the plan has `## Cards`:** the row stays `planned`. The
       operator's `/todo-ready` releases the cards, so nothing else may set `ready`.
     - **You agree:** apply steps 2–4 of [`/todo-ready`](todo-ready.md), which set
       `ready` or name the blocker that keeps the row `planned`. Apply them here rather
       than invoking the command, so step 7 stays the one report.
     - **You disagree:** the row stays `planned`. Do not rework Codex's edits until you
       agree with them: that would mark ready a plan nobody else reviewed.

### 6c — Push the cards

Only for a plan with a `## Cards` section. Once nothing else will edit the
plan, whatever step 6b decided or skipped:

```bash
~/Source/dotfiles/bin/todo-board push <id>
```

If it fails or refuses, report its line; `/todo-ready` pushes again. Never run
`release` here.

### 7 — Report

- Confirm the plan was written. Report Priority, queue position, queue changes and the next eligible ready item or preparation step.
- Name any number split off in step 3d, and what it waits on.
- State the recommended model and briefly explain why.
- State the Effort value, and whether the plan revised it from `/todo-spec`'s estimate.
- List which optional DoD items were included and why.
- State the placement decisions: what reuses existing code, what is extracted, what
  stays a copy and why, and any follow-up TODOs added.
- State how many tests `## Tests` plans and which criteria they cover, or why it plans none.
- State what the verification pass found — anchors corrected, steps reordered,
  or "clean" — and name anything left as a known risk.
- State the loop-safety result on its own line: `Unattended: yes`, or
  `Unattended: NO — <reason> — /todo-loop will stop before this item`.
- State `Local: <value>` on its own line.
- State the Codex review outcome on its own line, then summarize what Codex changed:
  - `Codex review: passed, Claude agrees — ready`
  - `Codex review: passed, Claude agrees — planned — cards wait for /todo-ready`
  - `Codex review: passed, Claude disagrees — planned — <what you disagree with>`
  - `Codex review: passed, Claude agrees — planned — <blocker from /todo-ready step 4>`
  - `Codex review: not passed — planned — <reason>`
  - `Codex review: skipped on request — planned`
- When the row is `ready`, add the `Pending` line from `/todo-ready` step 5. The operator
  may never run that command for this item, so this report is where they see it, the
  copies kept and the `Unattended` verdict.
- With `## Cards`, list each card's number, title, model and card ID from `push`.
- Suggest the next step:
  - `planned` with cards and nothing else in the way: read the cards on the board,
    then `/todo-ready <id>`.
  - `ready`: `/todo-next <id>`, once any pending prerequisites retire.
  - `planned` after a skipped review, or one that never started: read the plan and run
    `/todo-ready <id>` when satisfied, or ask for a Codex review of `<id>` to retry.
  - `planned` for any other reason: resolve what the review line names (fix the plan,
    answer the question, clear the blocker), then `/todo-ready <id>`.
