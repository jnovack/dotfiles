# TODO Kanban Board

On a machine with a [Hermes](https://github.com/NousResearch/hermes-agent)
Kanban board, a `local: yes` plan that has cards is built there by a local
model, one card at a time, with each card judged against the size budgets on its
own. The board works in a clone on the Hermes host, commits each card on branch
`todo/<ID>` and ends in a pull request. Claude plans and checkpoints; the board
does the building.

The board is optional. It is on only for a repo that
`~/.config/todo-board.json` lists and whose `origin` is on `github.com` under
`jnovack/` or `ticklemeozmo/`. For any other repo the `/todo` commands work as
[README.todo-commands.md](README.todo-commands.md) describes and open no
connection. All board work goes through [`todo-board`](../../bin/todo-board).

## Config

`~/.config/todo-board.json` is per machine and belongs in no repo:

```json
{
  "ssh": "user@hermes-host",
  "repos": ["~/src/demo"],
  "assignee": "default",
  "default_model": "qwen/qwen4-35b-a3b",
  "default_provider": "lmstudio"
}
```

`ssh` and `repos` are required. `ssh` is the Hermes user: it owns the skills,
the GitHub App token and the clones. `hermes` (default `~/.local/bin/hermes`)
is the CLI's path on the host.

Commits, pushes and pull requests go through the host's installed
`~/.hermes/skills/github-pr/scripts/gh-pr`, which decides which repos it
serves. A repo it refuses fails at [release](#release).

```sh
~/Source/dotfiles/bin/todo-board status
```

It prints `board: on`, `board: off (reason)` or `board: broken (reason)`.
Anything but `board: on` means: follow the ordinary `/todo` flow.

## Flow

| Step | Command | Who runs it | Row status | Cards on the board |
| --- | --- | --- | --- | --- |
| Spec | `/todo-spec` | Claude, Cline, Codex | `spec'd` | none |
| Plan | `/todo-plan` | Claude, Cline, Codex | `planned` | `ready`, no assignee |
| Design review (optional) | `$todo-design-review` | Codex | `planned` | unchanged |
| Approve | `/todo-ready` | Claude, Cline, Codex | `ready` | card 1 assigned |
| Build | the gate: a commit per card on `todo/<ID>`, then a PR | Hermes host | `ready` | one at a time, then `review` |
| Certify | `/todo-checkpoint` | Claude, Cline, Codex | removed on PASS | `done`, then archived |

Codex spells each command `$todo-<name> TODO=<ID>`. Hermes does not run a card
with no assignee, so assigning is the approval.

`<ID>.board.json` in `.local/todos/` records an item's cards. Its presence is
what marks an item as the board's.

## Cards

A card is one deliverable with one check, small enough for a local model to
finish without compacting. A card fits [`/todo-plan`](../commands/todo-plan.md)
step 3e's budgets: 200 authored lines at most and 2,000 lines to read, with a
new test harness on a card of its own. Each card
runs in the same directory, after the cards before it, so a later card may build
on an earlier one. Cline does not build a plan that has cards.

The worker sees `origin`'s default branch, the cards built before its own and
the card text. It does not see `.local/`, so no spec or plan: put everything it
needs on the card.

```markdown
## Cards

Python 3 standard library only. Match the style of `scripts/eevee.py`.

### Card 1: feat: parse durations

- model: qwen/qwen4-35b-a3b@lmstudio
- verify: `python3 -B -m unittest tests.test_duration -v`
- expect: `^Ran [1-9]`

Add `parse_duration(text)` to `demo/duration.py`: `"1h30m"` returns 5400, a
negative or unknown unit raises `ValueError`. Add `tests/test_duration.py`
with those cases.
```

- Text before the first `### Card` goes on every card.
- Cards are numbered 1, 2, 3 and built in that order.
- A title is a Conventional Commits subject (`feat`, `fix`, `docs`, `refactor`,
  `test`, `chore` or `ci`). It becomes the card's commit subject, and the last
  card's title becomes the PR title. `push` refuses any other title.
- Every card must change a file. What a worker leaves unignored is committed,
  and the worker runs `verify` too, so a `verify` that writes files must write
  ignored ones or remove them. Only what the gate's own `verify` run writes is
  taken out.
- `gh-pr` refuses a branch that touches `.github/`, or `templates/` in
  terraform. Work there gets no cards.
- `model`, `verify` and `expect` are read only from the list directly under
  the card heading, with no blank line between its items. A repeated key is
  refused. Anywhere else such a line is ordinary card text.
- `verify` and `expect` are required. A card passes when the command exits 0
  and its output matches the `expect` regex. Write `expect` so that a run of
  zero tests does not match.
- `verify` runs on the Hermes host: Linux, a bare `PATH`, no network. A repo
  whose checks need a toolchain the host lacks gets no cards.
- `model` is optional (`key@provider`). Without it the config's defaults
  apply.

## Push

`/todo-plan` runs this once the plan is settled. It creates or replaces the
cards, all unassigned.

```sh
~/Source/dotfiles/bin/todo-board push <ID>
```

It refuses a released item: [drop](#drop) it first. A push that fails archives
the cards it created, except one whose `create` failed twice after storing it:
look for an unassigned card with the item's ID in its title, and archive it by
hand. If the reply is lost, the next push or drop archives them. Run it again
after a failure.

## Release

`/todo-ready` runs this. It pushes the cards first when the plan's cards
changed, clones the repo from GitHub to `~/todo-board/<key>/<repo>` on the host,
starts branch `todo/<ID>` there, starts the gate and assigns card 1. Each chain
gets a fresh clone. A card is never assigned without a gate.

```sh
~/Source/dotfiles/bin/todo-board release <ID>
```

- Release only an item whose prerequisites are all retired and merged: the
  clone would otherwise lack their work. Run `/todo-ready <ID>` again after
  that.
- Exit 2 is a refusal: an uncommitted tree, a `HEAD` that is not the tip of
  `origin`'s default branch, or a `todo/<ID>` that already exists on `origin`.
  The row stays `ready`; the operator clears what it names and runs
  `/todo-ready <ID>` again. Never commit, stash, push or delete a branch to
  clear it.
- Exit 1 is a failure (host unreachable, clone failed, repo refused by `gh-pr`,
  Hermes error). Report its line. No card is assigned unless the line says one
  may be.
- A failure that says the release may have reached the host (a dropped
  connection), or that card 1 may be assigned, leaves the board file at
  `released: true`, so nothing tears up a live chain. `todo-board results <ID>`
  shows what happened. To start over, run `todo-board drop <ID>`, then
  `todo-board release <ID>`.

## Gate

The gate runs on the host, so the workstation can sleep. After each card it
stages the worker's files, runs that card's `verify` itself, ends any process
`verify` left running and removes whatever it wrote. A pass becomes one commit, and only then is the next
card assigned: a card marked done without working code stops the chain. After
the last card the gate pushes `todo/<ID>` and opens the pull request, whose body
lists each card and its `verify` command.

One run of a card is capped at 90 minutes, and Hermes blocks a card after two
failed runs. The gate allows a chain both runs and one 15 minute `verify` for
every card, then ends it as `timeout`.

When a card hits its cap, read the worker's transcripts before changing
anything:

- Different steps, mostly exiting 0, with long gaps between them: slow
  generation, not a loop. Split the card, or raise `CARD_MINUTES` in
  `todo-board`. Running it again unchanged hits the same cap.
- The same command or error repeating: a loop. Fix the card's text.

To run the item again, [drop](#drop) it, then `/todo-plan <ID>` and
`/todo-ready <ID>`.

A Hermes call that fails or takes over 2 minutes is retried. A pass is recorded
with its commit, before the next card is assigned; a failed verify is recorded
even if its comment cannot be posted. Staging and verifying a card, a commit, a
push and a pull request are each tried once. One that fails ends the chain, and
so does one whose outcome is unknown, because repeating it could do it twice or
commit what `verify` left behind.

```sh
~/Source/dotfiles/bin/todo-board results <ID>
```

It prints the chain, each card, the branch, the clone's path, and `pr:` once the
pull request exists. When a chain ended early, `github:` says what it left, or
may have left, on GitHub.

| `chain:` | Meaning |
| --- | --- |
| `running` | Still building |
| `passed` | Every card is committed and the PR was opened: ready for `/todo-checkpoint` |
| `failed` | A card's verify fails, it left nothing to commit, or a worker or `verify` committed or switched branch |
| `blocked` | The worker gave up and said why on the card |
| `error` | Staging, a commit, push or PR failed or its outcome is unknown, the gate hit another error 5 times, or it is not running |
| `stopped`, `timeout` | Archived card, or over the chain's time limit |

The commits stay in the clone until `close` or `drop`. `passed` says the PR was
opened, not that it is still open.

## Checkpoint

`/todo-checkpoint <ID>` follows this when `.local/todos/<ID>.board.json`
exists. Its ordinary steps still apply; this adds to them. The checkpoint
commits its fixes; the operator pushes them and merges the PR.

`<PR URL>` is the `pr:` line of `todo-board results <ID>`. Its state decides the
path:

```sh
gh pr view <PR URL> --json state,mergeCommit
```

`OPEN` is the path below, `MERGED` is the [merged path](#merged-path). For
`CLOSED`, any other state, a failed query or no `pr:` line: report it and stop
without edits.

### Worktree

With the PR open, the built branch is checked out in a worktree under `/tmp`
and the main checkout is never switched, so it need not be clean.

```sh
~/Source/dotfiles/bin/todo-board worktree <ID> <tip>
```

`<tip>` is the `tip:` line of `todo-board changes <ID>`. It prints
`worktree: <path>`. A worktree that already holds the branch is reused, and then
no `<tip>` is needed.

| In the worktree | In the main checkout |
| --- | --- |
| Reading the built code, `git diff`, tests, every fix, `git autocommit` and its `.local/COMMIT-MSG.txt` | `.local/TODO.md`, specs, plans, `.local/completed/`, `.local/REVIEW.md` |

Name a file in the worktree by its full path, and run each git or test command
inside it. It holds only committed files: a check that needs an ignored file it
lacks, such as credentials or installed dependencies, is "not run: <reason>".
Never copy secrets into it. A reboot can clear `/tmp`: commits are safe in the
repo, uncommitted fixes are not.

### First pass

For a row at `ready` with `released` true in the board file. Do this before
step 1's status check:

1. Run `todo-board results <ID>`. `chain: running`: report it and stop. Any
   other chain but `passed`: report the output and leave the row `ready`. Offer
   [drop](#drop), then `/todo-plan <ID>` or `/todo-next <ID>`. Stop.
2. Look up the PR's state, as above.
3. Run `todo-board changes <ID>`. It fetches the branch and lists every path it
   changed since release. On a refusal (a path under `.local/`, which would pass
   for the tracker, a branch missing on `origin`, or a different local
   `todo/<ID>`), report its line and stop.
4. An `approve:` line names agent or tool config, which takes effect as soon as
   it is checked out. If there is one, stop and name every such file. Go on only
   once the operator approves them. The approval covers the `tip:` commit only.
5. Run `todo-board worktree <ID> <tip>`. After waiting for an approval, run
   `changes` again first. A different `tip:` needs its own screening and
   approval.
6. In the plan's frontmatter, set `baseline:` to the `baseline:` that `changes`
   printed. If the plan already has a different one, stop and report both. Set
   `implemented_by:` to the `model=` values from `results`, comma-separated, or
   `unknown` when it shows `-`. Set the row to `done` and carry on from step 1.
   Review the whole diff from the baseline: the implementer is not Claude.

A row at `ready` with `released` false: the board built nothing. Report the
status and stop, unless the item was built by hand.

### Retry

For a row at `done` or `in progress`, look up the PR's state first. When it is
`OPEN`, run `todo-board worktree <ID>`. When it says there is no worktree, do
steps 3 to 5 above. The worktree may hold the item's own uncommitted work.

### Outcome with the PR open

PASS or WARN, in this order:

1. Record the PR and hold the dependents. Add the line `Unmerged PR: <PR URL>`
   to `.local/completed/<ID>.retired.md`, with or without dependents. For every
   row whose `Prerequisite` cell or spec
   **Dependencies** names the ID, add the ordering note
   ``- `<dependent>`: waits for <PR URL> (<ID>) to merge.`` and set a `ready` row
   back to `planned`. Leave every other status as it is.
   [Prerequisite](README.todo-commands.md#prerequisite) says what clears it.
2. Commit the fixes in the worktree with step 5's guarded `git autocommit`. With
   no fixes, make no commit. Never push. If the commit fails or its guard blocks
   it, stop there: no `close`.
3. Run `todo-board close <ID>`. It stops the gate, marks the cards `done`,
   archives them, and removes the host clone and the worktree. The local
   `todo/<ID>` branch keeps the commits. A worktree with uncommitted or
   untracked files is kept and named: report it. If `close` fails, do not fail
   the checkpoint: report the line, keep the board file and give the operator
   `todo-board close <ID>` to run again by hand, because the retired row cannot
   be checkpointed again.
4. Fix ahead in the main checkout, which lacks the item's work until the merge.

End the report with a runbook for the operator: `git push origin todo/<ID>`,
only if the checkpoint committed, then merge the PR.

When the commit failed or its guard blocked it, the runbook is instead, in this
order: fix the cause, `git autocommit` in the worktree,
`git push origin todo/<ID>`, `todo-board close <ID>`, and only then merge the
PR. Merged earlier, the PR would lack the checkpoint's fixes. The retired row
cannot be checkpointed again.

FAIL: commit nothing, keep the worktree and name its path. Leave the cards and
the board file. The retry is `/todo-next <ID>`, which works in that worktree.

### Merged path

The PR merged before the item was certified, so the work is on the default
branch and `todo/<ID>` may be gone. No fetch, `changes` or new worktree is
needed. If an earlier checkpoint left a worktree with uncommitted fixes, name it
in the report: they are not on the default branch.

1. Require all of these, or stop without edits and ask the operator to update
   the default branch and run the checkpoint again:
   - a clean tree;
   - the current branch is `origin`'s default branch;
   - `mergeCommit.oid` is not empty, and
     `git merge-base --is-ancestor <oid> HEAD` exits 0. A commit missing locally
     is a failed check.
2. For a row at `ready`, set `baseline:` (from the board file), `implemented_by:`
   and the row's status as in step 6 of the first pass.
3. Review the item's own work: the diff from the baseline to the merge commit,
   plus any repair made here. Attribute other changes on the default branch by
   the ordinary rules, and leave them out. Test the current default branch.

PASS or WARN: commit the fixes on the default branch with the guarded
`git autocommit`; with none, make no commit. Then run `todo-board close <ID>` as
above. Hold no dependent. If the checkpoint committed, the report ends with
`git push origin <default>` for the operator. A commit that fails or is blocked
stops before `close` and fix ahead. The runbook is then, in this order: fix the
cause, `git autocommit`, `git push origin <default>`, `todo-board close <ID>`.

FAIL: commit nothing and keep the local fixes. Write the Corrections, then run
`todo-board drop <ID>`. After it succeeds, the retry is an ordinary
`/todo-next <ID>` on the default branch. If it fails, report it as a blocker to
the retry and leave the board file.

## Drop

```sh
~/Source/dotfiles/bin/todo-board drop <ID>
```

It stops the gate, archives the cards, removes the clone and deletes the board
file. A checkpoint worktree goes too, unless it holds uncommitted work. Commits
not yet pushed from the host are lost. A branch or PR already on GitHub stays,
and the output says so. When a push or PR had no clear outcome, it says to check
there. `release` refuses while `todo/<ID>` is on `origin`, so the operator
deletes that branch before the item is released again.

Use it to take an item back from the board. `/todo-plan` runs it before planning
a board item again in full; re-auditing an unreleased item keeps its cards.

## Dispatch

`/todo-next` and `/todo-loop` leave the board's items alone:

- Default selection skips a `ready` row that has a board file, and reports
  that it waits on the board.
- `/todo-next <ID>` for such a row: when `released` is true, stop and name
  `todo-board drop <ID>` as the way to take it back. When false, run
  `todo-board drop <ID>` and dispatch as usual.
- An `in progress` retry of an item with a board file first looks up the PR as
  [Checkpoint](#checkpoint) does: when it is `MERGED`, build nothing, and say to
  update the default branch and run `/todo-checkpoint <ID>` there. When it is
  `OPEN`, get the [worktree](#worktree) as the checkpoint's [Retry](#retry)
  does, and make every edit and run every test and git command there. The
  tracker and sidecars stay in the main checkout.
- While the repo is on `todo/<other>`, `/todo-next` builds no other item: the
  work would be committed to `<other>`'s pull request.
- `/todo-loop` neither builds, retries nor checkpoints an item with a board
  file. Where it would, it stops and names the item.
