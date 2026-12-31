---
description: Print the reference guide for the todo skill system
model: haiku
---

# /todo-help

Display the reference guide for the todo skill system.

## What to do

Print the following verbatim:

---

```text
════════════════════════════════════════════════════
 TODO Skill System — Reference Guide
════════════════════════════════════════════════════

LIFECYCLE
─────────
Every TODO item moves through six statuses:

  raw → spec'd → planned → ready → in progress → done → (retired)

  raw          Captured. No spec yet.
  spec'd       Clarified. Acceptance criteria written.
  planned      Implementation steps and DoD defined.
  ready        Plan reviewed. Cleared for execution.
  in progress  Execution started, or checkpoint failed.
  done         Implementer finished. Awaiting a checkpoint.
               A passing checkpoint removes the row and moves the
               spec/plan to .local/completed/ — the index holds
               live work only.

FILES
─────
  .local/TODO.md                Index table (machine-maintained;
                                the only place status lives)
  .local/todos/<ID>.spec.md     What and why, acceptance criteria
  .local/todos/<ID>.plan.md     How, model tag, DoD checklist
  .local/<ID>.PROMPT.md         Generated prompt for non-Claude models
  .local/TODO-LOOP.log          /todo-loop event log (one line per event)

.local/TODO.md FORMAT
──────────────────────
  | ID | Priority | Type | Status | Effort | Prerequisite | Summary |
  | --- | --- | --- | --- | --- | --- | --- |
  | FEAT-REGISTRY-01 | P1 | refactor | ready | Medium | — | Migrate service to RegistryRunner |

  Prerequisite: immediate (direct, not transitive) prerequisite IDs,
  comma-separated, or —. Tracker IDs only; external blockers stay in
  Ordering notes. Mirrors the spec's Dependencies; checkpoint drops
  retired IDs. Full rule: ../docs/README.todo-commands.md#prerequisite

TYPE
────
  bug       Existing behavior is wrong; restore the intended behavior.
  feat      New capability or deliberate visible behavior change.
  refactor  Restructure without behavior change.
  test      Test-only: guards, coverage, fixtures, test infra.
  docs      Documentation or comments only.
  task      Everything else: chores, lint, CI/build, measurement, ops.

  Set by /todo-add, corrected by /todo-spec. Independent of the ID
  prefix (IDs never change) and of Priority.

PRIORITY AND ORDER
──────────────────
  Priority: P0 urgent, P1 high, P2 normal (default), P3 low.
  Assess impact and urgency, not effort or status; preserve operator choices.
  Queue order is row order. Dependencies precede dependents;
  independent work follows priority, with stable ties and blocker notes.
  Every lifecycle update reassesses priority/dependencies and row order.
  Retirement removes the row and refreshes blockers without promoting items.
  Live work only: notes state the present (no history, no DONE rows);
  finished items move to .local/completed/<ID>.retired.md; another repo's
  work goes to that repo's tracker.
  Full rule: ../docs/README.todo-commands.md#live-work-only
  /todo-next picks the first ready item with satisfied prerequisites.
  Explicit IDs override queue position, not readiness or blockers.
  Full shared policy: ../docs/README.todo-commands.md#priority-and-order

EFFORT
──────
  How much code, time, and token budget executing the item takes —
  NOT how hard the reasoning is (that is the model tag). Set by
  /todo-spec once the item is grounded in the tree; revised by
  /todo-plan if the steps change the picture.

  Light   A few lines across one or two files. Doc/config fixes,
          a targeted change on an established pattern, dead-code
          deletion. Quick, cheap.
  Medium  A non-trivial change across several files or one whole
          component. Some design work.
  Heavy   Lots of code and lots of thinking — cross-cutting,
          multi-component, a migration/reindex, or cross-repo
          work. Often better on the refactor track — see /refactor-help.
  —       Not yet sized (raw items).

ID FORMAT
─────────
  CATEGORY-DESCRIPTOR-## (e.g. TEST-SMOKE-03, FEAT-REGISTRY-01)

  Categories: TEST REFACTOR CI LOG FIX FEAT DOCS API DB WEB TASK

COMMANDS
────────
  /todo-add <text>
    Capture a raw want, assess priority and insert into the ordered queue.
    Next: /todo-spec <id>

  /todo-spec <id>
    Ask clarifying questions, write <id>.spec.md, bump to spec'd,
    set the Effort column (Light/Medium/Heavy), confirm Type.
    Skips questions if the existing description is already detailed.
    Next: /todo-plan <id>

  /todo-plan <id> [--no-review]
    Read the spec, write <id>.plan.md with implementation steps,
    planned tests (cases, expected outcomes, mutations; not test
    code), placement decisions (reuse before adding; rule of three
    on copies), model recommendation, and DoD checklist. Bump to
    planned.
    Revise Effort if the steps change the picture. Lists every shell
    command in ## Commands and declares unattended: yes | no — reason,
    checked by ~/.claude/bin/plan-loop-check against deny/ask rules.
    Also declares local: yes | no — basis (whether Qwen4 may implement
    it, card by card on the Kanban board, or in Cline for a plan
    without cards).
    Then runs a Codex design review. Passed and Claude agrees: bump
    to ready, under /todo-ready's rules. Anything else (Codex
    unavailable, failed, blocked, or Claude disagrees): stays
    planned, with the reason. "no review" in any clear wording
    skips Codex and just plans.
    Next: /todo-next <id> if ready; if planned, review the plan,
    then /todo-ready <id>

  /todo-ready <id>
    Confirm plan file exists, bump to ready. Shows any copies the
    plan keeps and the Unattended verdict, since this is the human
    gate. Unattended: NO means /todo-loop will stop before the item.
    Only needed for items /todo-plan or a checkpoint left planned.
    Next: /todo-next
    With a Kanban board (~/.config/todo-board.json lists the repo), a
    local: yes plan may carry cards; this releases them and the board
    builds the item as a pull request. See docs/README.todo-board.md.

  /todo-next [id]
    Run the given eligible ready item (or the first eligible one if no ID).
    Marks it in progress, then spawns a subagent (Claude models)
    or writes .local/<id>.PROMPT.md (non-Claude models). The agent
    reuses existing code before adding, and may edit a file the plan
    does not name when placement requires it, recording why. The plan
    records implemented_by: <model ID>, the model that did the work.
    With an ID, also re-runs an in progress item whose plan carries
    a ## Corrections section from a failed checkpoint.
    Next: /todo-checkpoint <id>

  /todo-checkpoint <id>
    Review whatever /todo-next did not already review (everything,
    unless implemented_by: is a Claude model), and adjudicate
    every finding FIRST — fixes land before the tests, so the tree
    that gets tested is the tree that gets committed. In-scope findings
    are fixed; out-of-scope ones become new raw TODOs. Then run tests,
    re-run every DoD command, and check acceptance criteria, docs,
    technical debt, and any optional DoD items declared in the plan.
    Report PASS/FAIL/WARN.
    A board-built item is checked out in a worktree under /tmp (the
    main checkout is never switched); on PASS or WARN its cards are
    archived. Codex ($todo-checkpoint) and Cline run the same steps.
    Items whose plan names hermes-send get one full review; retries
    check only the Corrections and what changed since, and wording
    goes to one follow-up TODO (WARN) instead of failing the item.
    On FAIL the item rolls back to in progress and a ## Corrections
    section is written into the plan for the retry to pick up.
    On PASS the row is REMOVED from .local/TODO.md and the spec/plan
    move to .local/completed/. A PASS or WARN then commits the item
    with git autocommit, unless the tree also holds work that is not
    this item's (blocker) or is already clean (NOTHING TO COMMIT); a
    FAIL never commits. Reassess/reorder the queue, then repair the next
    ready item's plan (and dependents') against the tree, without
    running it; a change beyond mechanical fixes drops that item back
    to planned for re-approval.
    Next: /todo-next (on pass), or /todo-ready <id> if fix-ahead
    moved the next item back to planned

  /todo-loop [--max-items N] [--max-fails 2] [--stall-minutes 20] [--check]
    Unattended driver. Runs /todo-next → /todo-checkpoint (which
    commits) for each eligible ready item in table order, one at a time,
    each on a clean committed HEAD. A FAIL retries once on the
    Corrections. Preflight refuses a prompting permission mode
    (run in auto), other scheduled jobs and a foreign dirty tree,
    and runs plan-loop-check on every plan it will touch. Each
    /todo-next and /todo-checkpoint runs in a fresh subagent
    whose result line is checked against the tracker and git.
    Logs to .local/TODO-LOOP.log. Never marks items ready, never
    pushes. Uses no live service except Hermes, and only for an item
    whose plan names hermes-send.
    Run --check first; only READY TO SCHEDULE means it should
    finish unattended. Then fire once via CronCreate.

  /todo-help
    Print this guide.

DEFINITION OF DONE
──────────────────
  Core (always):
    • Code review findings adjudicated
    • Tests pass
    • Every acceptance criterion in the spec met
    • Relevant docs updated if behavior changed
    • No untracked technical debt (new // TODO without a .local/TODO.md entry)

  Optional (declared per-item during planning):
    • ADR created
    • Migration notes
    • API changelog
    • Smoke tests

MODEL TAGS
──────────
  haiku   Mechanical work — cleanup, config, simple tests
  sonnet  Standard implementation — features, refactors
  opus    High complexity — architecture, deep analysis
  <other> Non-Claude — prompt written to <id>.PROMPT.md for manual run

════════════════════════════════════════════════════
```
