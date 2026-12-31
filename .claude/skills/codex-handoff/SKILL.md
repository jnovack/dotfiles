---
name: codex-handoff
description: Hand a TODO or refactor phase to Codex for its boundary review — $todo-design-review after /todo-plan, $todo-closeout after /todo-checkpoint, $refactor-handoff before /refactor-next — run through the `codex-run` script as a background command. Use whenever the user mentions Codex in the context of a TODO, a refactor phase or a handoff, for example "hand off to codex", "have codex prep it", "pass to codex", "let codex review it", "send it to codex", "codex closeout". Not for Codex requests unrelated to the todo or refactor workflow.
---

# Codex Handoff

The operator says "hand off to codex" instead of typing a `$skill` prompt. This
skill picks the Codex skill for the current boundary, builds its prompt, runs it
with `~/.claude/bin/codex-run` as a background command, verifies the result,
and reports. It never commits.

## Step 1: Pick the boundary

Use the conversation first: the todo or refactor command run most recently, and
the item or phase it acted on. Confirm against disk. An explicit ID, refactor
name or skill in the request overrides the inference, but not the disk check.

| Boundary | Signal | Codex skill |
| --- | --- | --- |
| Prep a TODO | Item's row in `.local/TODO.md` is `planned` (just ran `/todo-plan`) | `$todo-design-review` |
| Close out a TODO | `/todo-checkpoint` passed: row gone, `.local/completed/<ID>.spec.md` and `.plan.md` exist | `$todo-closeout` |
| Refactor boundary | `.local/REFACTOR.md` row `planning`/`active`, next phase `Not started` (before `/refactor-next`) | `$refactor-handoff` |

- **Prep:** a `ready` row is reviewed again only if the user asks for it. A row
  that is `raw` or `spec'd` needs `/todo-plan` first: say so and stop. An
  `in progress` or `done` row is not a prep target.
- **Prep called by `/todo-plan`:** its step 6b invokes this skill. Do not run
  `/todo-plan` again. Do Steps 2–5, then return the outcome to step 6b instead
  of naming a next command; where a step below says stop, return that reason.
  Step 6b owns the row's final status, since `ready` there also needs Claude's
  agreement. When the user asks for the handoff directly, the status Codex
  leaves stands.
- **Closeout:** a `done` row has not been checkpointed. Say `/todo-checkpoint`
  runs first, and stop. Closing out an unchecked item would review work that
  has not passed its Definition of Done.
- **Refactor:** read only the Phase Map
  (`sed -n '/^## Phase Map/,/^## /p' .local/REFACTOR.<kebab>.md`; the file is
  large). `PHASE` is the newest `Complete` phase and `NEXT_PHASE` the first
  `Not started` one. With no phase started, use `MODE=preflight` and pass only
  `NEXT_PHASE`. With every phase complete, use `MODE=final` and omit
  `NEXT_PHASE`. A retired refactor lives at
  `.local/completed/REFACTOR.<kebab>.completed.md`.

If more than one candidate fits and the conversation does not settle it, ask
one question naming the candidates. Do not guess: each Codex skill edits files.

## Step 2: Build the prompt

One line, written to a file in Step 3, so it needs no shell quoting. Every
prompt ends with the shared suffix.

```text
Prep:     $todo-design-review TODO=<ID> (tracker .local/TODO.md, spec .local/todos/<ID>.spec.md, plan .local/todos/<ID>.plan.md). <noninteractive> <suffix>
Cards:    $todo-design-review TODO=<ID> (tracker .local/TODO.md, spec .local/todos/<ID>.spec.md, plan .local/todos/<ID>.plan.md). <cards> <noninteractive> <suffix>
Closeout: $todo-closeout TODO=<ID>. A passing /todo-checkpoint already retired it: the row was removed from .local/TODO.md and its spec and plan moved to .local/completed/<ID>.spec.md and .local/completed/<ID>.plan.md. That move is this repository's completion marker. <suffix>
Refactor: $refactor-handoff [MODE=preflight|final] [PHASE=<n>] [NEXT_PHASE=<n+1>] refactor=<kebab> (tracking file <path>). <suffix>
```

`<suffix>`: `Do not ask questions mid-run. Do not run git add, git commit or
git push, or anything against a live service.`

`<noninteractive>`, for prep only: `You run under codex exec and cannot
receive answers mid-run. Where Pass 1 needs a user decision, do not guess:
record it as an open question in the spec, leave the tracker status unchanged,
and end your final message with a numbered QUESTIONS: list, each giving your
recommendation and the alternatives.`

**Cards** replaces Prep when `/todo-plan` step 1b calls, for cards a re-audit
wrote. Run it on Sol: add `--model gpt-6.2-sol` to the Step 3 command, and to
every resume in Step 5. Every other boundary takes the model from Codex's
config, unless the user names one.

`<cards>`: `The plan's ## Cards are new and no review has seen them. Review the
cards; change the spec or the rest of the plan only where a card defect needs
it. A card's worker sees only the shared preamble and that card, not the plan,
the spec or another card. Check each card against the code and fix any that
needs text it does not have, has a verify and expect that pass before its work
or on an empty run, cannot pass its verify at its place in the order, states a
wrong expected value, or leaves an acceptance criterion it covers unasserted.`

`<noninteractive>` applies to Cards too.

Why prep gets this: `$todo-design-review`'s Pass 1 is interactive, and under
`codex exec` nobody can answer. Without it Codex either stalls on a question or
invents the product decision the skill forbids it to invent.

## Step 3: Run it

Follow the global Running Codex rule: `codex exec` runs only through
`~/.claude/bin/codex-run`, as a background Bash command.

1. `mktemp -d "<scratchpad>/codex.XXXXXX"` gives `<job>`, a fresh directory
   per run (`.local/` if the session lists no scratchpad; never `/tmp`).
2. Snapshot `git status --porcelain` and `git diff --stat`. For prep, also copy
   the tracker, spec and plan into `<job>/before/`: `.local/` is gitignored, so
   git shows none of Codex's edits to them.
3. Write the Step 2 prompt to `<job>/prompt.txt` with the Write tool.
4. From `<repo>`, run this as a Bash command with `run_in_background` set to
   true:

   ```bash
   ~/.claude/bin/codex-run <job> <job>/prompt.txt
   ```

   `codex-run` feeds the prompt to Codex on stdin, writes the job's evidence
   files and prints the result in a few lines. Its header describes the
   output.

Wait for the completion notice. Do not poll, tail the output or arm a
Monitor: the notice arrives when Codex exits. Start no other work in the
tree, since Codex is editing it.

## Step 4: Verify and report

1. Read `codex-run`'s `status:` line (exit code 0 ok, 1 failed, 2
   unavailable). `failed: …` → report it and stop. `unavailable: …` → Codex
   is out of usage: say so, and that nothing was reviewed. Output with a
   `job:` line but no `status:` line means the script was stopped while Codex
   ran, and Codex may still be live: report `<job>` and start nothing over it.
2. Read Codex's last message, printed after `--- last message ---`, and diff
   `git status --porcelain` and
   `git diff --stat` against the snapshot. For prep, also diff the three files
   against `<job>/before/`; after a resume (Step 5), use the first job's copies,
   so the diff covers every round.
3. Check scope. Prep may change only the item's spec, plan and tracker row.
   Closeout may change only files tied to the item. Refactor may change only
   files that belong to `PHASE` plus the tracking file, and `NEXT_PHASE` must
   still be `Not started`. Report anything outside that as a finding. Do not
   revert it: the operator decides.
4. If Codex changed tracked files, update `.local/COMMIT-MSG.txt` so it
   describes the whole uncommitted set.
5. Report briefly: the boundary and Codex skill, Codex's findings and fixes,
   the files it changed, blockers, and the next command (`/todo-next`,
   `/refactor-next`, or nothing after a closeout).

## Step 5: Prep questions

When a prep run ends with a `QUESTIONS:` list, show the questions to the user,
with Codex's recommendation for each. Use AskUserQuestion when there are four
or fewer and each has a few distinct options; otherwise list them in text. Do
not answer them yourself.

With the answers, resume the same Codex session in a new `<job>` (Step 3).
Write this prompt to `<job>/prompt.txt`:

```text
<answers>. Continue the design review from where you stopped. <noninteractive> <suffix>
```

Then run this in place of the Step 3 command:

```bash
~/.claude/bin/codex-run <job> <job>/prompt.txt --resume <session-id>
```

`<session-id>` is the `session:` line of the earlier run's output (the UUID
on the `session id:` line of its `codex-out.txt`). Repeat until Codex marks the item `ready` or reports a blocker.
