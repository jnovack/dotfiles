# TODO Kanban Board

On a machine with a [Hermes](https://github.com/NousResearch/hermes-agent)
Kanban board, a `local: yes` plan that has cards is built there by a local
model, one card at a time, with each card judged against the size budgets on its
own. Claude plans and checkpoints; the board does the building.

The board is optional. Without `~/.config/todo-board.json`, the `/todo`
commands work as [README.todo-commands.md](README.todo-commands.md) describes
and open no connection. All board work goes through
`~/.claude/bin/todo-board`, which is offline until a config lists the repo.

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

`ssh` and `repos` are required. `hermes` (default `~/.local/bin/hermes`) is
the CLI's path on the host.

```sh
~/.claude/bin/todo-board status
```

It prints `board: on`, `board: off (reason)` or `board: broken (reason)`.
Anything but `board: on` means: follow the ordinary `/todo` flow.

## Flow

| Step | Command | Row status | Cards on the board |
| --- | --- | --- | --- |
| Plan | `/todo-plan` | `planned` | `ready`, no assignee |
| Approve | `/todo-ready` | `ready` | card 1 assigned |
| Build | the gate, on the host | `ready` | one at a time, then `review` |
| Certify | `/todo-checkpoint` | removed on PASS | `done` |

Hermes does not run a card with no assignee, so assigning is the approval.
`/todo-ready` in Codex is `$todo-ready`.

`<ID>.board.json` in `.local/todos/` records an item's cards. Its presence is
what marks an item as the board's.

## Cards

A card is one deliverable with one check, small enough for a local model to
finish without compacting. A card fits [`/todo-plan`](../commands/todo-plan.md)
step 3e's budgets: about 200 authored lines and 2,000 lines to read. Each card
runs in the same directory, after the cards before it, so a later card may build
on an earlier one. Cline does not build a plan that has cards.

The worker sees a copy of `HEAD` and the card text. It does not see
`.local/`, so no spec or plan: put everything it needs on the card.

```markdown
## Cards

Python 3 standard library only. Match the style of `scripts/eevee.py`.

### Card 1: parse durations

- model: qwen/qwen4-35b-a3b@lmstudio
- verify: `python3 -B -m unittest tests.test_duration -v`
- expect: `^Ran [1-9]`

Add `parse_duration(text)` to `demo/duration.py`: `"1h30m"` returns 5400, a
negative or unknown unit raises `ValueError`. Add `tests/test_duration.py`
with those cases.
```

- Text before the first `### Card` goes on every card.
- Cards are numbered 1, 2, 3 and built in that order.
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
~/.claude/bin/todo-board push <ID>
```

It refuses a released item: [drop](#drop) it first. A push that fails archives
the cards it created, except one whose `create` failed twice after storing it:
look for an unassigned card with the item's ID in its title, and archive it by
hand. If the reply is lost, the next push or drop archives them. Run it again
after a failure.

## Release

`/todo-ready` runs this. It copies `HEAD` to the host, starts the gate and
assigns card 1, pushing first when the plan's cards changed. A card is never
assigned without a gate.

```sh
~/.claude/bin/todo-board release <ID>
```

- Release only an item whose prerequisites are all retired: the copy of
  `HEAD` would otherwise lack their work. Run `/todo-ready <ID>` again after
  they retire.
- Exit 2 is a refusal, such as an uncommitted tree. The row stays `ready`;
  clear what it names and run `/todo-ready <ID>` again. Never commit or stash
  to clear it.
- Exit 1 is a failure (host unreachable, Hermes error). Report its line.
- A failure that says the release may have reached the host (a dropped
  connection), or that card 1 may be assigned, leaves the board file at
  `released: true`, so nothing tears up a live chain. `todo-board results <ID>` shows what happened. To start over, run
  `todo-board drop <ID>`, then `todo-board release <ID>`.

## Gate

The gate runs on the host, so the workstation can sleep. After each card it
runs that card's `verify` itself. Only a pass releases the next card: a card
marked done without working code stops the chain. A Hermes call that fails or
takes over 2 minutes is retried. A pass is recorded only once the next card is
assigned; a failed verify is recorded even if its comment cannot be posted.

```sh
~/.claude/bin/todo-board results <ID>
```

| `chain:` | Meaning |
| --- | --- |
| `running` | Still building |
| `passed` | Every card's verify passed: ready for `/todo-checkpoint` |
| `failed` | A card claims done but its verify fails |
| `blocked` | The worker gave up and said why on the card |
| `stopped`, `timeout`, `error` | Archived card, over 6 hours, or the gate hit an error 5 times or is not running |

## Checkpoint

`/todo-checkpoint <ID>` follows this when `.local/todos/<ID>.board.json`
exists. Its ordinary steps still apply; this adds to them.

**Row `ready`, `released` true** in the board file (before step 1's status
check):

1. Run `todo-board results <ID>`.
2. `chain: running`: report it and stop. Nothing has changed.
3. Any other chain but `passed`: report the output. Nothing was pulled, the
   row stays `ready` and nothing is validated. Offer the choice of
   [drop](#drop) followed by `/todo-plan <ID>` or `/todo-next <ID>`. Stop.
4. `chain: passed`: run `todo-board pull <ID>`. On a refusal, report it and
   stop.
5. In the plan's frontmatter, set `baseline:` to the SHA `pull` printed (only
   if absent) and `implemented_by:` to the `model=` values from `results`,
   comma-separated, or `unknown` when it shows `-`.
6. Set the row to `done` and carry on from step 1. The implementer is not
   Claude, so the review is a full one.

**Row `done` or `in progress`**: the files are already here. Skip the list
above.

**Row `ready`, `released` false**: the board built nothing. Report the status
and stop, unless the item was built by hand.

**Outcome:**

- PASS or WARN: run `todo-board close <ID>` in step 5 before archiving the
  sidecars. It stops the gate and marks the cards `done`; only a checkpoint
  does.
- FAIL: leave the cards. The retry is `/todo-next <ID>`, which reads
  `## Corrections`.
- A `close` that fails does not fail the checkpoint. Report it, and leave the
  board file where it is so the command can be run again.

## Drop

```sh
~/.claude/bin/todo-board drop <ID>
```

It stops the gate, archives the cards, removes the host's copy and deletes
the board file. Work not yet pulled is lost. Use it to take an item back from
the board. `/todo-plan` runs it before planning a board item again.

## Dispatch

`/todo-next` and `/todo-loop` leave the board's items alone:

- Default selection skips a `ready` row that has a board file, and reports
  that it waits on the board.
- `/todo-next <ID>` for such a row: when `released` is true, stop and name
  `todo-board drop <ID>` as the way to take it back. When false, run
  `todo-board drop <ID>` and dispatch as usual.
- An `in progress` retry dispatches as usual, board file or not.
