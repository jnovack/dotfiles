---
name: todo-plan
description: Create a concrete implementation plan and Definition of Done for a specified TODO. Use /todo-plan with an ID after todo-spec; does not execute the plan or approve readiness.
---

# Plan a TODO

Usage: `/todo-plan <ID>`. Missing ID stops without changes.

## Establish the target before exploring

Run this read-only check from the session's existing working directory. Do
not search for the tracker, spec or policy: this check returns their paths.

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

A nonzero exit stops this invocation. Report its error without searching
other checkouts or session histories. On success, state the returned root,
canonical ID, status, exact row summary and `sidecars` paths. Read the
returned `policy` file and the spec at `sidecars.spec.path`. Keep that target
throughout the task; after compaction, re-run this check with the original ID.

Require the row and its spec (`sidecars.spec.exists`). `raw` needs
`/todo-spec`; `spec'd` proceeds. For later statuses, or when
`sidecars.plan.exists` is already true, obtain explicit re-plan authorization
before replacing the plan. Missing/invalid input changes nothing.

1. Read the spec and relevant code/conventions fully. Resolve every path,
   signature and symbol before citing it. Use symbol names alongside line
   numbers. Map every Acceptance Criterion to implementation and validation.
2. Recommend `reasoning: mechanical|standard|complex`; write `model: cline` for
   the active Cline model. Reasoning difficulty is independent of Effort. Keep
   existing explicit model/executor requirements and report mismatches rather
   than silently rerouting them.
3. Decide placement for every added/moved function, type, constant, file or
   maintained list. Search for near-equivalents by behavior and reuse/extend
   them. Put code in the module owning the concern. A third maintained copy
   requires extraction or an explicit reason and an alignment test. A spec
   constraint that prevents correct placement needs a decision, not a hidden
   duplicate. Track an extraction too large for this scope as a separate TODO.
4. List every implementation/validation shell action in `## Commands`, including
   build, tests, lint, scratch setup and probes. Each line must work in a fresh
   shell; dependent operations belong on the same line. Use project tools and
   avoid commands whose availability or permissions are only assumed. Name
   external services, credentials and operator decisions explicitly.
5. Write `.local/todos/<ID>.plan.md` using
   the plan template (`cat ~/.cline/skills/todo-help/references/templates.md`),
   the returned `templates` file. Declare `unattended: yes` only when all
   steps are concretely specified and require no unresolved human/external
   prerequisite; otherwise quote `no — reason`.
   Current Cline approval settings still need separate preflight verification.
   Include only optional DoD items warranted by the spec. Leave baseline unset.
6. Perform one report-only verification pass under shared policy: resolve
   anchors, check step ordering and prerequisites, criterion coverage, placement,
   command completeness and unattended claims. Where safe, use non-mutating
   dry-runs to ensure a validation command matches actual targets. Confirm
   findings before repairing. If the spec's approach cannot work, send it back
   to `/todo-spec` rather than quietly redesigning it. Do not use Claude's
   `plan-loop-check` to claim Cline permissions were verified.
7. Reassess Effort from concrete steps. Change this item's status to `planned`,
   maintain Priority/Order and preserve unrelated lifecycle states.

## Board cards

Do this before step 6, so the verification pass covers the cards. Run:

```sh
~/Source/dotfiles/bin/todo-board status
```

Unless it prints `board: on`, skip this section: write no cards and no `local:`
field. Otherwise read steps 3e, 3f and 3g of Claude's planner, and only those:

```sh
cat ~/Source/dotfiles/.claude/commands/todo-plan.md
```

Follow them: add `## Tests`, write `## Cards` where they allow it, run
`~/.claude/bin/plan-loop-check` on the plan, and set `local:` in its
frontmatter. After step 7, when the plan has cards, push them:

```sh
~/Source/dotfiles/bin/todo-board push <ID>
```

It opens an SSH connection, so request approval for it. If approval is refused,
give the user the command and stop. A plan that already has a board file needs
`todo-board drop <ID>` before it is planned again; ask first when it was
released. Never run `release` here.

Report reasoning recommendation, Effort changes, optional DoD, placement/copies,
verification independence and results, queue assessment and `Unattended: yes`
or `NO — reason`. With cards, list each card's number, title and ID
from `push`. Suggest reviewing the plan then `/todo-ready <ID>`. Do not
implement or approve readiness.
