---
name: todo-spec
description: Turn a raw tracked TODO into a repository-grounded specification with observable acceptance criteria. Use /todo-spec followed by a TODO ID; does not implement the work.
---

# Specify a TODO

Usage: `/todo-spec <ID>`. Missing ID stops without changes.

## Establish the target before exploring

Run this read-only check from the session's existing working directory:

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --id <ID>
```

A nonzero exit stops this invocation. Report its error without searching
other checkouts or session histories. On success, state the returned root,
canonical ID, status and exact row summary. A unique case-insensitive ID
match only corrects spelling; it does not select a different item. For a
status other than `raw`, obtain explicit re-specification authorization.

Read the shared policy (`cat ~/.cline/skills/todo-help/references/queue-policy.md`),
the returned `policy` file, then follow the procedure below. Any seed spec is
at the returned `sidecars.spec.path`. Keep that target throughout the task.
After compaction, revalidate it using the original invocation; if that
invocation is unavailable or conflicts with a summary, stop and ask the user
to restate the target.

## Specify this item

1. Read the tracker row, any seed `.local/todos/<ID>.spec.md`, project
   conventions and relevant repository files. Treat the row's diagnosis as a
   hypothesis. Verify root causes, symbols, caller counts and historical claims
   before writing them; ask the user only what the tree cannot answer.
2. If current failure, done conditions, dependencies and constraints are already
   clear, infer and state them. Otherwise ask all unresolved questions together:
   what is missing, what observable result means done, hard prerequisites and
   scope/compatibility constraints. Wait for required answers before drafting.
3. Write `.local/todos/<ID>.spec.md` using
   the specification template (`cat ~/.cline/skills/todo-help/references/templates.md`).
   Identify existing helpers to build on. Explain constraints that prohibit
   changing a shared helper so they do not accidentally force duplication.
4. Verify the draft in one report-only pass under the shared review policy.
   Check every factual repository claim and each unstated precondition the
   approach requires: fixtures, endpoints, helpers, fields, flags and test
   harness capabilities. Report false/unverifiable claims and prerequisites
   that do not hold. An empty report is valid. Adjudicate against the tree and
   correct the spec. Product-scope changes require the user's decision.
5. Estimate Light/Medium/Heavy Effort from the grounded work; confirm Type
   without renaming the ID. Change only this item's lifecycle status to
   `spec'd`, update Type/Effort and reassess Priority/Order under shared policy.

Report the specification path, inferences, verification findings and whether
review was independent, Type/Effort/Priority/Order and queue changes. Suggest
`/todo-plan <ID>`. Do not write implementation code or mark the item ready.

Start with the selected row, seed spec, provided template and files relevant
to the row's actual claim. Read an unrelated spec or whole manual only when
a specific requirement needs it. A floating tag does not by itself prove an
action is unmaintained; do not introduce new platform or tooling scope
without evidence and a user decision. Re-read the selected row before editing.
Do not append unrelated findings as new TODOs during this specification;
report verified out-of-scope findings for a separate capture request.
