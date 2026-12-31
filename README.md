# dotfiles

This repo now serves two jobs:

- bootstrap a new macOS workstation
- keep shared shell and git configuration synchronized with local escape hatches

The current system is built around three commands:

- `install.sh` for first-run setup
- `sync.sh` for canonical dotfile linking
- `audit.sh` for migration guidance on existing machines

## Bootstrap

Run this on a new Mac:

```sh
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/jnovack/dotfiles/HEAD/install.sh)"
```

The installer will:

- ensure Xcode Command Line Tools and Homebrew are available
- clone or refresh the repo in `~/Source/dotfiles`
- prompt for a machine role
- install baseline apps and tools
- install `oh-my-zsh` and `powerlevel10k`
- install Meslo Nerd Font for `powerlevel10k` terminal glyphs
- sync canonical `.zshrc`, `.gitconfig`, `.p10k.zsh`, and `.tmux.conf`,
  plus the `~/.claude` directory links (see Sync Model)

## Sync Model

The repo owns the canonical shared files:

- `.zshrc`
- `.gitconfig`
- `.p10k.zsh`
- `.tmux.conf`

They are symlinked into `$HOME` by `sync.sh`.

Machine-local additions live outside the repo:

- `~/.zshrc.local`
- `~/.gitconfig.local`
- `~/.p10k.local.zsh`
- `~/.tmux.conf.local`

The canonical files load those local companions natively, so there is no
generated merged file to maintain.

`sync.sh` also links five directories under `~/.claude` into this repo:

- `~/.claude/bin` -> `.claude/bin`
- `~/.claude/commands` -> `.claude/commands`
- `~/.claude/hooks` -> `.claude/hooks`
- `~/.claude/skills` -> `.claude/skills`
- `~/.claude/output-styles` -> `.claude/output-styles`

`.claude/skills/synced/` is written by Claude Code's account skill sync, holds
organization-internal skills, and is gitignored so it never reaches this
repo's history.

It creates `~/.claude` first. A link that already points at the canonical
directory is reported as such and left alone. A real file or directory, a
symlink to anywhere else, or a dangling symlink at one of those paths is
refused and left untouched; `sync.sh` names it, keeps processing the remaining
links, and exits nonzero. The same applies, for files and directories alike,
when the canonical source itself is missing from the checkout: nothing is
linked to it. `~/.claude/CLAUDE.md` is not linked because
`claude-templates assemble` generates it. `.claude/docs` and `.claude/templates`
are not linked because nothing loads them from `~/.claude`.

Hooks the repo does not ship live in `~/.claude/hooks.local/`, which `sync.sh`
never touches. That covers machine- or employer-specific hooks, such as an
Azure CLI gate whose test cases name real resources. Reference them from
`settings.json` as `$HOME/.claude/hooks.local/<file>`. They cannot live in
`~/.claude/hooks`: the repo is public, and `~/.claude/hooks` is a link into it,
so anything placed there lands in the checkout.

The repo hooks run only once `settings.json` wires them. These are the `hooks`
entries to merge into `~/.claude/settings.json` with `/update-config`, next to
any entries already there:

```json
{
  "PreToolUse": [
    {
      "matcher": "Bash",
      "hooks": [
        {
          "type": "command",
          "command": "python3 \"$HOME/.claude/hooks/rm-memory-guard.py\"",
          "timeout": 10
        }
      ]
    },
    {
      "matcher": "Grep|Glob|Bash",
      "hooks": [
        {
          "type": "command",
          "command": "python3 \"$HOME/.claude/hooks/graph-first-gate.py\" check",
          "timeout": 10
        }
      ]
    },
    {
      "matcher": "CronCreate",
      "hooks": [
        {
          "type": "command",
          "command": "python3 \"$HOME/.claude/hooks/cron-auto-mode-gate.py\"",
          "timeout": 10
        }
      ]
    }
  ],
  "PostToolUse": [
    {
      "matcher": "Write|Edit",
      "hooks": [
        {
          "type": "command",
          "command": "python3 \"$HOME/.claude/hooks/markdown-lint-gate.py\"",
          "timeout": 60
        }
      ]
    },
    {
      "matcher": "mcp__code-review-graph__.*",
      "hooks": [
        {
          "type": "command",
          "command": "python3 \"$HOME/.claude/hooks/graph-first-gate.py\" mark",
          "timeout": 5
        }
      ]
    }
  ],
  "Stop": [
    {
      "hooks": [
        {
          "type": "command",
          "command": "python3 \"$HOME/.claude/hooks/followup-todo-gate.py\"",
          "timeout": 10
        },
        {
          "type": "command",
          "command": "python3 \"$HOME/.claude/hooks/intent-capture-nudge.py\"",
          "timeout": 10
        },
        {
          "type": "command",
          "command": "\"$HOME/.claude/hooks/tmux-bell.sh\"",
          "timeout": 5
        }
      ]
    }
  ],
  "Notification": [
    {
      "hooks": [
        {
          "type": "command",
          "command": "\"$HOME/.claude/hooks/tmux-bell.sh\"",
          "timeout": 5
        }
      ]
    }
  ]
}
```

What each hook enforces:

- `markdown-lint-gate.py`: lints each `.md` file Claude writes and reports
  failures. It gets 60 s because its `npx` fallback is slow on first use.
- `graph-first-gate.py`: makes Claude query the knowledge graph before text
  search; `check` gates the search, `mark` records a graph call.
- `rm-memory-guard.py`: denies a delete of a file that memory for the same
  repo, or memory naming that repo, references. It hands the matching lines
  back, so Claude must ask before retrying. Regenerated `.local/` review
  reports are exempt.
- `cron-auto-mode-gate.py`: refuses `CronCreate` unless the session is in
  `auto` or `bypassPermissions` mode; a payload with no mode is refused.
- `followup-todo-gate.py`: blocks a final response that defers work without a
  TODO ID.
- `intent-capture-nudge.py`: nudges intent capture when a session left source
  changes.
- `tmux-bell.sh`: rings the terminal bell so tmux flags the pane when Claude
  is waiting for you.

Hooks start firing in the next session, or after `/hooks`, not reliably in the
session that edits `settings.json`.

`sync.sh` never edits `~/.claude/settings.json`. The loop helpers need five
machine-local allow rules, which you add on each new machine from an attended
Claude Code session with the `update-config` skill (`/update-config`), once
each, preserving every other setting:

```text
Bash(~/.claude/bin/agent-watchdog *)
Bash(~/.claude/bin/todo-agent-live *)
Bash(~/.claude/bin/claude-permission-mode *)
Bash(~/.claude/bin/plan-loop-check *)
Bash(~/.claude/bin/codex-job-status *)
```

These rules match the literal `~/.claude/bin/<helper>` invocation prefix the
todo and refactor loop commands use. They do not cover other spellings of the
path, and they do not change what the helpers or hooks do.

## Codex Skills

Shared personal skills live in `.codex/skills/`:

- `refactor-handoff`
- `todo-checkpoint`
- `todo-closeout`
- `todo-design-review`
- `todo-plan`
- `todo-ready`
- `todo-spec`

`$todo-ready TODO=<ID>` is Codex's form of `/todo-ready`: your approval of a
plan, which also releases the item's cards on a machine with a
[TODO Kanban board](.claude/docs/README.todo-board.md). The board builds the
cards in a clone on the Hermes host, one commit each, and opens a pull request.
The script is `bin/todo-board`.

`$todo-spec`, `$todo-plan` and `$todo-checkpoint` run Claude's command files, so
an item can go through the whole board flow from Codex. The checkpoint tests and
fixes the built branch in a worktree under `/tmp` and archives the item's cards.

You don't type `todo-closeout`, `todo-design-review` or `refactor-handoff` by
hand. `/todo-plan` ends with a
`$todo-design-review` run unless you say "no review". The Claude skill
`codex-handoff` triggers when you mention Codex alongside a TODO, a refactor
phase or a handoff ("hand off to codex", "have codex prep it", "pass to
codex"). It picks the skill for the current boundary: `$todo-design-review`
after `/todo-plan`, `$todo-closeout` after a passing `/todo-checkpoint`, or
`$refactor-handoff` before `/refactor-next`. Then it runs `codex exec` through
`~/.claude/bin/codex-run` as a background command and verifies the result.
Design-review questions come back to you, and your answers resume the same
Codex session.

`sync.sh` also runs `sync-skills.sh`, which links each skill into
`${CODEX_HOME:-$HOME/.codex}/skills` (override with `DOTFILES_SKILLS_DIR`). It
leaves built-in skills and other local skills alone. Identical existing copies
are backed up outside the skills directory before linking; differing copies or
other symlinks are left untouched and reported for manual reconciliation. The
same script links the [Cline TODO port](#cline-todo-port).

After committing and pushing these files, run this on each other machine:

```sh
cd ~/Source/dotfiles
git pull --ff-only
./sync-skills.sh
```

Edit the tracked files in `.codex/skills/` to share future changes. Existing links
pick up changes after a pull; rerun the sync command when adding new skills.
Restart Codex if an updated skill does not appear.

For setups using another discovery directory, set `DOTFILES_SKILLS_DIR` when
running either sync command, for example:

```sh
DOTFILES_SKILLS_DIR="$HOME/.agents/skills" ./sync-skills.sh
```

## Cline TODO Port

The Cline version of the TODO commands is eight skills and eight workflow shims
(`todo-add`, `todo-checkpoint`, `todo-help`, `todo-loop`, `todo-next`,
`todo-plan`, `todo-ready` and `todo-spec`). `sync-skills.sh` links each one
separately:

- `.cline/skills/<name>/` is linked into `~/.cline/skills/`
  (override: `DOTFILES_CLINE_SKILLS_DIR`).
- `.cline/workflows/<name>.md` is linked into `~/Documents/Cline/Workflows/`
  (override: `DOTFILES_CLINE_WORKFLOWS_DIR`).

Other local skills and workflows are left alone. An identical existing copy is
moved to a `skill-backup.*` directory beside the destination directory, then
linked. A differing copy, a file where a directory belongs (or the reverse), and
a foreign or dangling symlink are refused and kept; the other entries still link
and the script exits nonzero.

The overrides only change where the links go. The skills and shims refer to each
other under `~/.cline/skills`, as `cat` and `python3` commands so that the shell
expands `~`.

The Claude skill `cline-handoff` starts this port from Claude: say "send it
to Cline" and it runs Cline's `/todo-next` headless on a ready `local: yes`
item without board cards, with every tool call auto-approved. The script runs
as a background command and leaves the checkpoint to Claude.

The originals that this port replaced were moved once, by hand, to
`~/.cline/todo-port-backup` on the machine that held them.

## Release Tagging

`.gitconfig` provides `git release major|minor|patch|vX.Y.Z`, which tags a
version and pushes it. The version comes from the newest tag — never from a
manifest edited by hand.

If a repo has an executable `.githooks/version`, `git release` calls
`.githooks/version write <x.y.z>` before tagging and commits the result as
`chore(release): vX.Y.Z`, so `package.json`, `Cargo.toml`, or whatever else
records the version follows the tag automatically. Repos without that file are
untouched.

Typical flow: `git autocommit` then `git release minor`.

See [docs/git-release.md](docs/git-release.md) for the contract, per-ecosystem
opt-in skeletons, and the `pre-push` guard.

## Commit Signing over SSH

`pinentry-mac` needs a window server, which an SSH session does not have, so GPG
commit signing that works at the console fails or hangs over SSH. The fix pairs
a pinentry dispatcher — GUI at the console, curses over SSH — with a LaunchAgent
that primes gpg-agent from the login keychain at console login, so SSH sessions
inherit a warm cache and never prompt.

See [docs/gpg-signing-over-ssh.md](docs/gpg-signing-over-ssh.md) for the scripts,
the `gpg-agent.conf` settings, and the cache-lifetime gotchas.

## SSH Host Keys

After a rebuild changes host keys, `hostkeys` removes every saved key for a host
or a whole cluster from `~/.ssh/known_hosts` and fetches the current ones:

```sh
hostkeys swarm               # every member, the VIP and all aliases
hostkeys kibana              # a CNAME: refreshes the group it points at
hostkeys elasticsearch-02    # one rebuilt host
hostkeys -n swarm            # show what would change, write nothing
```

Group members come from the SRV record `<name>._tcp.<domain>`, or from numbered
names (`<name>-01`, `<name>-02`, up to `-20`) when there is none. CNAMEs are
followed first. Entries are matched by name, short name, IP, any saved name with
its own DNS record for the group, and the old key itself. A name that only a
wildcard record answers for is left alone unless it holds one of those old keys.
A VIP is saved with every member's keys so a failover does not bring the warning
back.

Each stage is printed as it runs, with the reason for every removed line.

New keys are trusted as the network offers them, so run it when you expect a
change. The previous file is kept as `known_hosts.old`. `.zshrc` puts `bin/` on
`PATH`. Run `hostkeys -h` for the matching rules and exit codes.

## Audit

Use `./audit.sh` on existing machines before syncing. It will review:

- package drift against the registry in `packages/`
- `.zshrc` drift versus the canonical repo file
- `.gitconfig` drift versus the canonical repo file
- presence of local companion files
- shell tooling like `oh-my-zsh`, `powerlevel10k`, and the current login shell

## Package Maintenance

The package registry is intentionally simple:

- shared formulas: `packages/formulas.txt`
- shared casks: `packages/casks.txt`
- role-based additions: `packages/roles/*.txt`
- custom installers: `hooks/*.sh`

Routine changes should mostly mean editing those files, not rewriting the installer.
