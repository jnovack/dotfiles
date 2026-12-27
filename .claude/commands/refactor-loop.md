---
description: Run the unattended refactor loop — checkpoint, Codex handoff, commit, next phase — until a phase limit or a stop condition
argument-hint: [<refactor>] [--through N] [--max-fails 2]
---

# /refactor-loop

Drive `/refactor-checkpoint`, the Codex `$refactor-handoff` skill, `git autocommit`
and `/refactor-next` in a cycle, phase after phase, with no operator in the loop. It
is built to run unattended (for example under `CronCreate`), so it never asks a
question: anything it cannot decide from this file is a **stop**, not a guess.

---

## Step 0 — Select the refactor and parse flags

`.local/REFACTOR.<kebab>.md` is a refactor's tracking file; `.local/REFACTOR.md` is
the **index**.

- **Kebab argument given** — use `.local/REFACTOR.<arg>.md`. If it does not exist,
  stop.
- **No kebab argument** — take the single index row whose Status is `planning` or
  `active`. None → "no refactor in progress"; more than one → list them and stop.
  An unattended run cannot answer "which one?", so it requires the argument.
- **Back-compat** — if `.local/REFACTOR.md` contains `## Phase Map` or `## Intent`,
  it is the old single-file format; stop and tell the user to migrate.

Flags:

- `--through N` — the last phase this run may execute. Default: the final phase
  minus one. The final phase runs only when `--through` names it and its
  `**Unattended:**` is `yes`; it defaults to `no`, so the loop stops at its gate.
- `--max-fails K` — consecutive checkpoint FAILs of one phase before stopping.
  Default `2`.

---

## Permission exception: `git autocommit`

Invoking `/refactor-loop` is the operator's grant to run `git autocommit` (the alias
`git add -A && git commit -F .local/COMMIT-MSG.txt && rm .local/COMMIT-MSG.txt`) at
step 5, and only there. It overrides the global "do not run `git add`/`git commit`"
rule for that one call and for nothing else: no other `git add`/`commit`/`amend`, no
`--no-verify`, never `git push`, never `make docker-push`, never Playwright
execution, never a write to a live service. Every subagent this command dispatches,
every agent those spawn, and every Skill they run keeps the global rule.

---

## Preflight

Run once, before the first cycle:

1. `git status --porcelain`. The tree must be clean, or dirty only with this
   refactor's own uncommitted phase work (files in the current phase's **Files to
   modify** plus `.local/COMMIT-MSG.txt`; for the dirty-tree checkpointed entry
   below, the current phase is the newest `Complete` one). Anything else → stop:
   `git autocommit` runs `git add -A` and would sweep unrelated operator edits into
   a phase commit.
2. The tracking file exists and has a `## Phase Map`.
3. `command -v codex` succeeds, and `codex exec --help` lists both `-s` and `-o`. If
   either is missing, stop rather than guess at flags.
4. Read the Phase Map and Test Command by marker, never the whole file — it grows
   to ~90KB:

   ```bash
   sed -n '/^## Phase Map/,/^## /p' .local/REFACTOR.<kebab>.md
   sed -n '/^## Test Command/,/^## /p' .local/REFACTOR.<kebab>.md
   ```

   No `## Test Command` → use `go test ./...`.
5. **Loop safety.** `test -x ~/.claude/bin/plan-loop-check` must succeed; if not,
   stop (a missing gate is not a pass). Then, with the Phase Map and the entry point
   below, build the list of phases this run may touch and gate each one (§Phase
   safety gate), without duplicates:
   - the **entry phase**: the phase whose checkpoint, handoff or repair work runs
     first, even when it is already `Complete` and only awaiting its checkpoint or
     handoff, or the `In progress` phase with Corrections (its `/refactor-next`
     retry runs first). The step-4 entry needs this: step 4 has no gate of its own,
     and that entry skips step 2's gate rerun;
   - then every incomplete phase this run may execute, up to `--through`.

   If the first phase in that list fails, stop and quote every `FAIL` line. If only
   a later phase fails, report its `FAIL` lines in the plan printout and let the loop
   finish the earlier safe phases; step 6 gates it again and stops there. A true
   no-work entry still stops, with no phase to gate. A legacy phase without the
   `**Unattended:**` field or a `### Commands` subsection fails with the checker's
   corrective message: the loop never adds the fields or guesses commands, and
   `--through` cannot override a `no`.
6. Print the plan — refactor, phase range to run, `--through`, `--max-fails`, test
   command, entry point (below), and the preflight safety results — and start. Do
   not wait for confirmation.

### Phase safety gate

Run it as one line from the repo root:

```bash
~/.claude/bin/plan-loop-check --phase <N> .local/REFACTOR.<kebab>.md
```

Exit 0 (`PASS  <kebab>#<N>`) lets the call proceed. Anything else is a stop that
quotes the checker's `FAIL` lines verbatim. The gate is a policy lint of the phase's
shell fences against the deny and ask rules; passing it does not authorize a denied
or live operation. The loop never edits a phase's `**Unattended:**` field, its
`### Commands` section or its Corrections to get past the gate. When the refactor
has retired, the file is `.local/completed/REFACTOR.<kebab>.completed.md`, and there
is no successor to gate.

### Checkpoint verdict row

A **checkpoint verdict row** for phase N is a Session Log row with Status `Review`
and phase cell exactly `Phase <N> — checkpoint`, whose Notes cell, with its
leading and trailing padding trimmed, matches `^(PASS|WARN)[;.:, ]`. Its verdict
is that word. Trim both sides: the cell's trailing pad would otherwise let a bare
`| PASS |` pass as `PASS` plus a space.
Matching is case-sensitive; a separator is required, and a tab is not a space.
After dispatch, require this verdict to equal `overall=`. At entry, read the
verdict from disk; there is no previous result line to require or invent.
The unfilled template `PASS/WARN`, `PASSED` and `WARNING` are not verdict rows.
`/refactor-checkpoint` prescribes `PASS;` or `WARN;`, but on 2026-11-16 two
checkpoint subagents in a row wrote `PASS.`, and a `;`-only match stopped the
loop after each one. The separator carries nothing: Status and the phase cell
identify the row, and the word carries the verdict. Do not narrow the separator
set again.

### Entry point

| State at start | Begin at |
| --- | --- |
| Every phase up to `--through` is `Complete`, the `--through` phase has a checkpoint verdict row (§Checkpoint verdict row) in the Session Log, and the tree is clean | Stop: nothing to do |
| No phase `Complete` yet | Step 6 |
| A phase `In progress` with a `### Corrections` section | Dispatch `/refactor-next <kebab>` (§Dispatching checkpoint and next; see §Around every `/refactor-next`; it executes the Corrections), then step 2. The FAIL count starts at 0: it counts only failures observed inside this loop, never one inherited from before it started |
| The newest `Complete` phase already has a checkpoint verdict row (§Checkpoint verdict row), the tree is clean, and the next phase is `Not started` | Step 6 — its handoff was already committed |
| The newest `Complete` phase has a checkpoint verdict row (§Checkpoint verdict row) after its latest execution row; that execution is also the latest execution in the Session Log (ignoring `Review` and `Checkpoint failed` rows) and is `Complete`; its Phase Map row and every Step Index row are `Complete`; it has no `### Corrections`; its live index row is `active`; the next phase is `Not started`; and the tree is dirty | `.local/COMMIT-MSG.txt` present → step 4 with `PHASE` = that phase, `retired=no` and the FAIL count at 0. Absent → stop: a dirty tree with no commit message, as at step 5 |
| Anything else | Step 2 |

At entry, a phase whose latest execution row (ignoring `Review` and
`Checkpoint failed` rows) is `Partial` is an unresolved implementer blocker or
partial run: stop, even when the phase has Corrections. Only an ordinary checkpoint
failure with Corrections keeps the retry in the table above.

The dirty-tree checkpointed row is the state a stop between steps 2 and 4 leaves
behind. It begins at step 4, not step 2, because a second checkpoint would repeat
the Opus review and the next-phase plan audit to no purpose. It does not begin at
step 5, because `$refactor-handoff` leaves no mark on disk, and
`.local/COMMIT-MSG.txt` was written earlier by `/refactor-next`. Nothing proves
the handoff ran, and in the usual case it did not. Entering at step 5 would commit
the phase with no handoff review. If an operator already ran the handoff by hand,
it runs again: one extra Codex job, and no review is skipped without evidence. A
`Partial` latest execution row still stops, per the paragraph above.
The row also repeats the after-dispatch `overall=PASS|WARN` disk checks (Phase
Map and Step Index `Complete`, no Corrections, active index row) and requires the
verdict row to follow the latest execution, so a surviving old review row cannot
vouch for a later execution or for contradictory bookkeeping.

---

## Dispatching checkpoint and next

Every `/refactor-checkpoint` and `/refactor-next` this loop runs (the Entry point
Corrections row and steps 2, 3 and 6) is dispatched to a fresh subagent, never run
in this session. Inline runs reload about 55KB of command text per cycle and pile
diffs and review reports into the loop's context (about 126k tokens by phase 5 on
2026-11-09), which degrades late-run judgment. A fresh subagent per command keeps
this session to gates, result lines and commits.

### Before each dispatch: target and baseline

1. Run the gates first: the §Phase safety gate before every dispatch, plus both
   "Before" checks of §Around every `/refactor-next` for a `/refactor-next`.
   Prepare nothing below until they pass.
2. Select `EXPECTED_PHASE` from disk with the invoked command's own rules.
   - Checkpoint: the phase of the latest Session Log row whose Status is `Complete`
     or `Partial`, ignoring `Review` and `Checkpoint failed` rows. A Corrections
     retry leaves its phase `In progress` behind an older `Complete` execution row,
     so never select this target from Phase Map status alone.
   - Next: the first Phase Map row that is not `Complete` and whose dependencies
     are all `Complete`, which is the `In progress` phase at the Corrections entry
     and the step 3 retry.
3. Record the Session Log baseline. Save its data rows to a scratch file for the
   unchanged-prefix check and keep their count as `BASE`. A first execution can
   legitimately start with zero rows: `grep` then matches nothing and exits 1
   (`grep -c` prints `0`), which is a valid, empty baseline. A missing tracking file
   or `## Session Log` heading is an extraction failure and stops.
4. Before a `/refactor-next` dispatch whose `EXPECTED_PHASE` has Model `Codex` in
   the Phase Map, move any existing `.local/CODEX-PROMPT.<kebab>.md` to a uniquely
   named scratch backup (never delete it), then require the canonical path absent.
   An older prompt must not satisfy the freshness check below.

`<sp>` is the session scratchpad, as in step 4. Substitute every placeholder before
running; `<BASE>` and `<BASE+1>` are computed integers, not shell syntax:

```bash
# Baseline (before dispatch)
sed -n '/^## Session Log/,/^## /p' .local/REFACTOR.<kebab>.md | grep '^| [0-9]' > <sp>/session-log-base.<kebab>.txt
sed -n '/^## Session Log/,/^## /p' .local/REFACTOR.<kebab>.md | grep -c '^| [0-9]'
mv -n .local/CODEX-PROMPT.<kebab>.md <sp>/CODEX-PROMPT.<kebab>.<YYYYmmddHHMMSS>.md
test ! -e .local/CODEX-PROMPT.<kebab>.md

# After dispatch: old rows unchanged (exit 0), then the new rows
sed -n '/^## Session Log/,/^## /p' .local/REFACTOR.<kebab>.md | grep '^| [0-9]' | head -n <BASE> | diff <sp>/session-log-base.<kebab>.txt -
sed -n '/^## Session Log/,/^## /p' .local/REFACTOR.<kebab>.md | grep '^| [0-9]' | tail -n +<BASE+1>

# The same two reads against the archive once the tracking file is gone
sed -n '/^## Session Log/,/^## /p' .local/completed/REFACTOR.<kebab>.completed.md | grep '^| [0-9]' | head -n <BASE> | diff <sp>/session-log-base.<kebab>.txt -
sed -n '/^## Session Log/,/^## /p' .local/completed/REFACTOR.<kebab>.completed.md | grep '^| [0-9]' | tail -n +<BASE+1>

# Disk checks named in the table below
test -f .local/CODEX-PROMPT.<kebab>.md
test -f .local/completed/REFACTOR.<kebab>.completed.md
sed -n '/^## Phase Map/,/^## /p' .local/REFACTOR.<kebab>.md
```

Run the `mv` and the `test ! -e` only for the Codex case in item 4, and the `mv`
only when the prompt file exists.

### Dispatch

Use the Agent tool with `subagent_type: general-purpose` and `model: opus`, in the
foreground. Never use the `fork` subagent type, and never run either command with
the Skill tool in this session. Pass this prompt, verbatim except the placeholders:

```text
Invoke the Skill tool with skill "<refactor-checkpoint|refactor-next>" and args "<kebab>", and follow that command to its end in this repository.
- You run inside /refactor-loop with no operator. Never ask a question; if the command would need an answer, stop and report it in the result line.
- The command spawns its own subagents (reviewer, implementer). If you cannot spawn one, stop and report it. Never review or implement inline yourself.
- Do not run git add, git commit, git autocommit, git push, codex, or anything against a live service.
- Ignore the command's closing advice to the operator (which command to run next, pasting a Codex prompt). Do not act on it.
- Return at most ten summary lines, including blockers and material next-plan repairs; omit raw diffs and review reports.
- End your reply with exactly one line in this grammar, as the last line:
  LOOP-RESULT checkpoint phase=<N> overall=<PASS|WARN|FAIL> retired=<yes|no>
  LOOP-RESULT next phase=<N> outcome=<complete|partial|blocked|no-execution|codex-prompt>
  LOOP-RESULT stop reason=<one line>
```

The subagent's summary and result line are the only command output this session
sees; no later step relies on the command's own text.

### After each dispatch: verify on disk, then act

The tracking file is `.local/REFACTOR.<kebab>.md`, or
`.local/completed/REFACTOR.<kebab>.completed.md` once a checkpoint has retired it;
the index cannot confirm retirement alone, because retirement removes its row.

1. Parse the last non-empty line of the reply. It must match one of the three
   `LOOP-RESULT` forms exactly, its form must be the dispatched command's
   (`checkpoint` or `next`) or `stop`, and a checkpoint line with `overall=FAIL`
   must say `retired=no`. Anything else stops.
2. Require the old rows to remain an unchanged prefix (the `diff` above exits 0)
   and the returned `phase` to equal `EXPECTED_PHASE`. Otherwise stop.
3. Read the new rows (`tail -n +<BASE+1>`) and apply the table. Match the phase
   cell on the exact `Phase <N> —` prefix, so `Phase 1` never matches `Phase 10`,
   and inspect cell values, not these words elsewhere in Notes. Only rows after
   `BASE` count as fresh evidence; an older row never satisfies a check.

| Result line | Required on disk | Then |
| --- | --- | --- |
| `checkpoint … overall=PASS\|WARN` | A fresh checkpoint verdict row for phase `<N>` (§Checkpoint verdict row) whose verdict equals `overall=`. Review adjudication and next-plan audit rows cannot satisfy this. The Phase Map row and every Step Index row of the phase are `Complete` and its `### Corrections` is gone. `retired=yes` also requires the live tracking file absent, the archive present, every Phase Map row `Complete` and the index row absent; `retired=no` requires the live tracking file and an active index row | Step 4 |
| `checkpoint … overall=FAIL retired=no` | A fresh row whose phase cell starts `Phase <N> —` with Status exactly `Checkpoint failed`; the phase `In progress` in the Phase Map, a `### Corrections` section present and the index row `blocked` | Step 3 |
| `next … outcome=complete` | The latest fresh execution row for the phase (ignore `Review` and `Checkpoint failed`) is `Complete`, so a later `Partial` fails this check. The Phase Map row and every Step Index row are `Complete`, the index row is active with a Phases count equal to the completed Phase Map rows, and the summary reports no blocker | Step 2 |
| `next … outcome=codex-prompt` | The phase's Model is `Codex`; the canonical prompt was absent before dispatch and now exists and contains the selected phase's full `## Phase <N> — <title>` header line, matched as a whole line (`grep -Fx`) so `Phase 1` never matches `Phase 10`. No execution row is required yet. Keep `BASE` for the post-Codex execution checks | Step 6: run Codex. Entry or step 3 retry: stop with the prompt path |
| `next … outcome=partial\|blocked\|no-execution` | Inspect any fresh rows, the summary and the index for the stop reason; missing bookkeeping never permits continuing | Stop |
| `stop …`, or no parseable `LOOP-RESULT` last line | — | Stop, quoting the line or the subagent's last paragraph |

Missing or contradictory required evidence stops the loop. The loop never repairs
the command's bookkeeping to make a check pass and never invents an execution row.
Set `PHASE` only after confirming the preselected target. The commands' own
skip-review paths stay valid: an inability to spawn stops only when a spawn was
required, not when the command legitimately skips it.

---

## The cycle

1. **(Entry only — see above.)**

2. **Checkpoint.** First rerun the §Phase safety gate on the phase the checkpoint will
   validate (the newest `Complete` or `Partial` phase): its Test Command, DoD and
   repair commands are part of the Commands inventory, and Corrections, operator edits
   or an earlier handoff's plan repairs may have changed them since preflight. A
   failure stops the loop with the `FAIL` lines. Then dispatch
   `/refactor-checkpoint <kebab>` (§Dispatching checkpoint and next). Take `PHASE`,
   its Overall result, and whether it retired the refactor from the verified result
   line. It also catches a phase whose agent was interrupted mid-run.

3. **On FAIL** — no Codex, no commit: the phase has not passed, and committing it
   would freeze unvalidated work into the next phase's baseline. Increment the FAIL
   count for `PHASE`. If it has reached `--max-fails`, stop. Otherwise dispatch
   `/refactor-next <kebab>` (§Dispatching checkpoint and next; see §Around every
   `/refactor-next`; it executes the `### Corrections` section), then go to step 2.

4. **On PASS or WARN** — reset the FAIL count. If the checkpoint retired the
   refactor, the tracking file now lives at
   `.local/completed/REFACTOR.<kebab>.completed.md`: use that path as the tracking
   file below and omit `NEXT_PHASE` (there is no successor). Codex still runs, then
   step 5 verifies and commits, then stop.

   If Codex is already marked out of usage for this run (§When Codex is out of
   usage), skip the handoff and go to step 5.

   Snapshot `git status --porcelain`, `git diff --stat` and, unless the refactor
   retired, `grep '^\*\*Unattended:\*\*' .local/REFACTOR.<kebab>.md` (keep the
   output in context), then run the handoff per §Running Codex (Handoff line), with
   `<handoff prompt>` = `'$refactor-handoff PHASE=<PHASE> NEXT_PHASE=<PHASE+1>
   refactor=<kebab> (tracking file <tracking file>). Run unattended; do
   not ask questions, do not change any phase's **Unattended:** field, and do not
   run git add/commit/push or any live service.'`,
   where `<tracking file>` is `.local/REFACTOR.<kebab>.md`, or the archive path above
   after a retirement.
   `<sp>` is the session scratchpad directory from the system prompt (`.local/` if
   the session lists none; never `/tmp`). Each Codex job gets its own `<job>`
   directory under it, per §Running Codex.

   Omit `NEXT_PHASE=…` when `PHASE` equals `--through` or is the final phase. Wait
   for the subagent; start nothing else meanwhile, because Codex is editing the
   working tree.

5. **Verify, then commit.** Codex's summary is a claim, not evidence.
   - Classify the job yourself per §Running Codex (`codex-job-status <job>`).
     `failed` → stop. `unavailable` → §When Codex is out of usage, which skips the
     next bullet. `ok` → inspect ERROR lines and blockers; never accept only the
     subagent's claim. When the handoff was skipped, skip this bullet and the next.
   - Read `<job>/codex-last.txt`. A reported blocker, or a phase-gate refusal → stop.
   - Compare `git status --porcelain` and `git diff --stat` with the snapshot. Every
     file Codex changed must belong to `PHASE` (its **Files to modify**, its tests
     and docs, or a recorded `placement:` edit). The next phase's Phase Map row must
     still be `Not started`. Otherwise → stop.
   - Rerun the `grep` for `**Unattended:**` and compare it with the snapshot.
     Any difference → stop. The tracking file is gitignored, so `git status`
     cannot show Codex turning a `no` into a `yes`, and the safety gate only
     reads the current value.
   - Run the Test Command yourself. Not green → stop.
   - `.local/COMMIT-MSG.txt` exists → `git autocommit`. A failed commit (for example
     a hook rejection) → stop. Tree clean and no message → nothing to commit;
     continue. Tree dirty and no message → stop: advancing would fold this phase's
     work into the next phase's baseline.

   The commit lands here — after Codex, because the handoff legitimately changes
   code, and before the next phase, so that phase's **Baseline** is a clean HEAD
   and its checkpoint diff holds only its own work.

6. **Next phase.** Find the next eligible phase in the Phase Map (first non-`Complete`
   row whose dependencies are all `Complete`).
   - It is past `--through` → stop: limit reached.
   - None eligible (dependencies incomplete) → stop: blocked.

   Dispatch `/refactor-next <kebab>` (§Dispatching checkpoint and next; see §Around
   every `/refactor-next`). For a Claude-model execution, apply its return checks and
   then go to step 2. If the phase's Model is `Codex`, `/refactor-next` writes
   `.local/CODEX-PROMPT.<kebab>.md` instead
   of spawning an agent: this session launches the Codex subagent itself per
   §Running Codex (Codex phase line), or the Claude stand-in when Codex is out of
   usage (§When Codex is out of usage); the dispatch subagent never runs Codex. Take a new
   pre-launch snapshot of `git status --porcelain`, `git diff --stat` and the
   `**Unattended:**` lines for this
   execution phase (never reuse step 4's), apply step 5's exit, scope and test checks
   to it against that snapshot and the selected execution phase, and do not
   commit before step 2's checkpoint has passed. Step 5's successor-Not-started
   check belongs to the handoff only: it must not reject the executed phase
   becoming `Complete`. Writing the prompt file is not phase
   execution: also run the §Around every `/refactor-next` return check after the
   Codex subagent returns and its current-job exit file is valid, before going to
   step 2 or any commit, with the retained prompt-dispatch `BASE`. Those checks, and the
   `next … outcome=complete` disk requirements, use the `BASE` recorded before the
   dispatch, so the Codex run must append a fresh `Complete` row for the phase.

### Around every `/refactor-next`

Every `/refactor-next <kebab>` this loop runs (Entry point, step 3 and step 6) is
wrapped by these checks.

- **Before: phase safety.** Run the §Phase safety gate on the phase `/refactor-next`
  will select (same selection), on every invocation: the Corrections entry row, the
  step 3 FAIL retry (Corrections written by the checkpoint just now may add commands)
  and the step 6 next phase, Codex-assigned phases included. A failure stops the
  loop, quoting the `FAIL` lines, before anything launches, so an unsafe retry
  cannot run, be checkpointed or be committed.
- **Before: Blocking Questions.** Extract the phase block that `/refactor-next` will
  select (`EXPECTED_PHASE`, §Dispatching checkpoint and next), by its markers
  (`sed -n '/phase:N:start/,/phase:N:end/p'`), and check the output is non-empty; a
  tracking file without phase markers extracts nothing and stops. If it
  has a heading whose text is `Blocking Questions` (any level, outside fenced code
  blocks), and any question under it has no answer or resolution recorded beneath it →
  stop, quoting the question. Never ask it: `/refactor-next` run directly would ask, and
  this loop cannot. A phase with no such heading is unaffected.
- **Codex prompt dispatch.** At step 6, successful generation of the selected
  phase's Codex prompt is pending execution, not an unexecuted failure or a
  completed phase. Defer both execution-return checks below until that branch's
  Codex run has finished (§Running Codex: exit file valid and current-job last
  message present). A failure to generate the required prompt still
  stops. The Corrections entry and step 3 retry do not acquire a new Codex launch
  path: if they return only a manual Codex prompt, stop and report its path for
  the operator rather than checkpointing an older execution.
- **After: blocked or partial execution.** Inspect the actual run's report (the
  dispatched subagent's `LOOP-RESULT` line and summary), the latest
  execution Session Log row for that phase (ignoring `Review`, `Checkpoint failed` and
  older attempt rows, so a successful retry supersedes an old `Partial` row) and the
  index. A blocked or partial result stops before checkpoint, handoff, commit or
  another phase, even when the validated current-job Codex exit file reads 0. At step 6's Codex branch, these
  checks run on the Codex execution result, not on prompt-file generation.
- **After: no execution.** `/refactor-next` also stops before launching anything:
  missing prompt content, a Phase Map/Step Index inconsistency, no eligible phase. That
  leaves no new execution row for the target phase, so the check above sees the previous
  phase's `Complete` row. If no execution row for the target phase appeared after the
  dispatch baseline (`BASE`, §Dispatching checkpoint and next), stop. Continuing would
  re-checkpoint and re-commit the previous phase instead.

### Running Codex

The global Running Codex rule (`~/.claude/CLAUDE.md`) runs every `codex exec` inside
a subagent, so the UI counts it as an agent instead of showing an idle "0 agents"
session. Steps 4 and 6 launch Codex only this way, never as Bash in this session.

**Prepare each job in the orchestrator.** Take `<sp>`, the session scratchpad root
as step 4 defines it (`.local/` fallback, never `/tmp`), create a unique child with
`mktemp -d "<sp>/codex.XXXXXX"` and keep that absolute path as `<job>` for this
job. Never rebind `<sp>` itself: §Dispatching checkpoint and next keeps the Session
Log baseline at `<sp>/session-log-base.<kebab>.txt`, and step 6 reads it back after
the Codex job. Stop before dispatch if the creation fails. No previous run may still
be live. Never reuse an earlier directory, even after a successful job. Snapshot
`git status --porcelain` and `git diff --stat` immediately before **each** launch,
step 6 included.

**Command lines.** Expand the placeholders with shell quoting, including paths and
prompt text containing spaces or apostrophes; JSON encoding is not shell quoting.
Use the repository root as cwd and an absolute input-prompt path at step 6 (`<repo>`
is the repository root). After a retirement, the step 4 handoff prompt names the
archive path, not the missing live tracking file. Each expanded line is a single
line starting with bare `codex` (no wrapper, prefix or line continuation), so it
runs as written. These are command shapes, not blindly substituted shell text:

```text
Handoff (step 4):   codex exec -s workspace-write -o <job>/codex-last.txt '<handoff prompt>' < /dev/null > <job>/codex-out.txt 2>&1; echo $? > <job>/codex-exit.txt
Codex phase (step 6): codex exec -s workspace-write -o <job>/codex-last.txt - < <repo>/.local/CODEX-PROMPT.<kebab>.md > <job>/codex-out.txt 2>&1; echo $? > <job>/codex-exit.txt
```

Every line gives Codex a stdin that ends. Given a prompt argument and a stdin that
is not a terminal, `codex exec` appends stdin to the prompt and waits for it to end
(`Reading additional input from stdin...`). A background launch can inherit a stdin
that never ends, so the handoff line reads `< /dev/null`; the step 6 line reads its
prompt from the file on stdin (`-`).

**Dispatch.** Use the Agent tool with `subagent_type: general-purpose` and
`model: haiku`, in the foreground, with this prompt (placeholders expanded):

```text
Run one Codex job and report its result. Do not interpret or act on what Codex says.
1. Verify the new job directory has no codex-exit.txt, codex-last.txt or codex-out.txt. If any exists, stop without launching. Load Monitor with ToolSearch query "select:Monitor" before launch; if unavailable, stop.
2. Run this exact line with the Bash tool and run_in_background set to true:
   <command line>
3. Use Monitor with timeout_ms 1800000 to wait until <job>/codex-exit.txt is nonempty (until test -s <job>/codex-exit.txt; do sleep 15; done). A Monitor expires after at most 30 minutes; if it expires and the file is still empty, arm the same Monitor again, and keep doing so. Do not end your turn before the file is nonempty, however long Codex runs. The one exception: if the background command's completion notice arrives and the file is still empty or missing, stop waiting and report that the exit file was never written. Send no interim reports while waiting.
4. Reply with: the contents of <job>/codex-exit.txt, the full contents of <job>/codex-last.txt, and every line of <job>/codex-out.txt that contains "ERROR:".
```

The `codex-handoff` skill (`.claude/skills/codex-handoff/`) runs attended
handoffs with this same dispatch prompt; change the two together. Monitor's
`timeout_ms` defaults to 5 minutes and is capped at 30, so item 3 sets the cap and
re-arms on expiry; without both, the runner can stop waiting while Codex still runs.

**The exit file is the evidence.** The subagent's reply is a convenience: a probe on
2026-11-09 showed a haiku subagent returning before its Monitor wait finished. The
orchestrator classifies the current-job files itself, never paths named only in the
reply, with one line from the repo root:

```bash
~/.claude/bin/codex-job-status <job>
```

It prints `ok` (exit 0), `failed: <reason>` (exit 1) or `unavailable: <ERROR line>`
(exit 2). It accepts only one decimal exit code in 0-255 (optional final newline);
`ok` also requires a nonempty last-message file, and the orchestrator still inspects
the log's ERROR lines. `failed` stops; `unavailable` follows §When Codex is out of
usage. A read or permission failure stops. A missing completion artifact means Codex
may still be live: report the `<job>` path and start no other working-tree work and
no retry over it. Fresh directories keep a stale exit or last message from an
earlier job from satisfying these checks. A subagent whose background command
exited without writing the exit file reports so (prompt item 3) instead of waiting
forever; that missing evidence stops the loop.

### When Codex is out of usage

A Codex account out of usage (plan limit, API quota, credits, spend cap, or HTTP 429 past
Codex's own retries) says nothing about the phase, and stopping on it wasted the
rest of an unattended run. The loop fails open on that one case and keeps every
other Codex failure a stop:

1. **Qualify.** Both must hold: `codex-job-status <job>` prints `unavailable: …`,
   and `git status --porcelain` and `git diff --stat` equal the pre-launch
   snapshot. A changed tree means Codex hit the limit mid-edit; that is partial
   work, so stop as for any other Codex failure.
2. **Latch.** Mark Codex out of usage for the rest of this run and launch no
   further Codex job: usage does not come back mid-run. Keep the `unavailable:`
   line for the report.
3. **Handoff (step 4).** Skip it and continue with step 5 without its two Codex
   bullets: the scope check, the Test Command and the commit all still run. The
   checkpoint that just passed already reviewed the phase in an Opus subagent and
   repaired the next phase's plan; the handoff is a second review, not a gate.
   Before ending, file one TODO per skipped handoff via `todo-add`: "Phase `<N>`
   of `<kebab>` committed without the Codex `$refactor-handoff` review (Codex out
   of usage); review commit `<sha>`."
4. **Codex phase (step 6).** Run the same prompt with a Claude stand-in. Take a
   fresh pre-launch snapshot, then dispatch the Agent tool with
   `subagent_type: general-purpose` and `model: sonnet`, in the foreground, with
   this prompt (placeholders expanded):

   ```text
   Read <repo>/.local/CODEX-PROMPT.<kebab>.md and carry out that phase exactly as it instructs, including its Step Index, Phase Map and Session Log bookkeeping. It was written for Codex; Codex is out of usage, so you run it instead.
   - You run inside /refactor-loop with no operator. Never ask a question; if the phase would need an answer, record it as the prompt says to record a blocker, and stop.
   - Do not run git add, git commit, git autocommit, git push, codex, or anything against a live service.
   - Return at most ten summary lines, including blockers; omit raw diffs.
   ```

   The stand-in's return takes the place of a valid exit file; every other check
   step 6 applies to a Codex run applies unchanged: step 5's scope and test checks
   against the new snapshot, then §Around every `/refactor-next` with the retained
   `BASE`, which needs a fresh `Complete` execution row for the phase. The prompt
   file is the same constructed prompt `/refactor-next` gives a Claude implementer,
   so the plan's commands and gates are unchanged. Sonnet, because `/refactor-init`
   assigns Codex only to fully specified mechanical phases.

The Corrections entry and step 3 retry still stop on a manual Codex prompt; this
section adds no Codex launch path there. A missing `codex` binary or changed flags
remain preflight stops: those are setup faults, not usage.

---

## Stop conditions

Stop on any of: `--through` reached; `--max-fails` consecutive FAILs of one phase;
Codex missing, malformed or nonzero completion evidence (except Codex out of
usage with an unchanged tree, §When Codex is out of usage), blocker or scope
violation; tests red after the handoff or a Codex phase; a
failed commit; a phase failing `plan-loop-check --phase` (preflight, before a
checkpoint or before any `/refactor-next`) or the checker missing; an unanswered
Blocking Question; a blocked, partial or unexecuted
`/refactor-next` result; next phase blocked on an unmet dependency;
`codex` missing or its flags changed; a preflight failure; the refactor retired; a
dispatched subagent's `LOOP-RESULT stop`, missing or unparseable result line, result
for the wrong command or a phase other than the preselected one, changed Session Log
rows before `BASE`, or result whose required fresh disk evidence is missing or
contradictory; or any step
that would need an action this file does not list. Never improvise past a
stop.

Before ending, file every deferred item and open decision in `.local/TODO.md` via
the `todo-add` skill, then report:

```text
═══════════════════════════════════════
 Refactor loop — <kebab>
═══════════════════════════════════════
 Phases completed this run   <list, with commit SHAs>
 Last checkpoint             Phase N — PASS / WARN / FAIL
 Stop reason                 <condition, with the evidence>
 Codex out of usage          no / yes — <unavailable: line>; handoffs skipped
                             for phases <list>; phases <list> run by Sonnet
 Tree                        clean / dirty — <what is uncommitted>
 TODO IDs filed              <ids, or none>
 Next                        <command for the operator>
═══════════════════════════════════════
```

---

## Scheduling

To fire it once at a chosen time, use `CronCreate` with `recurring: false`, a cron
pinned to that minute, hour, day and month, and this prompt:

```text
/refactor-loop <kebab> --through <N>
```

The job is session-only (gone when Claude exits) and fires only while the REPL is
idle, so leave the session open and idle.
