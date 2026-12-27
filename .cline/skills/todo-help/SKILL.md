---
name: todo-help
description: Explain the eight Cline TODO slash commands, lifecycle, files, queue rules and differences from Claude's command system. Use /todo-help or ask how to use the tracked TODO workflow.
---

# Cline TODO reference

Display the following reference concisely. Read
the shared policy (`cat ~/.cline/skills/todo-help/references/queue-policy.md`)
when explaining queue semantics and
the templates (`cat ~/.cline/skills/todo-help/references/templates.md`)
when describing sidecar format. This command is read-only and does not start
another command.

## Lifecycle and files

```text
raw → spec'd → planned → ready → in progress → done → retired
```

Status lives only in `.local/TODO.md`, with Order, Priority, ID, Type, Effort and
Summary. Active specs/plans live in `.local/todos/`; passing checkpoint moves
them to `.local/completed/` and removes the row. `done` still needs checkpoint.
Failed checkpoint returns to `in progress` with plan Corrections for a retry.
The tracker and handoff files are ignored, per-repository state shared with
Claude's TODO commands, not a new Cline-only queue.

## Commands

| Command | Result |
| --- | --- |
| `/todo-add DESCRIPTION` | Capture a raw item |
| `/todo-spec ID` | Ground and specify one item |
| `/todo-plan ID` | Write its implementation plan |
| `/todo-ready ID` | Approve readiness after dependency checks |
| `/todo-next [ID]` | Implement one eligible item |
| `/todo-checkpoint ID` | Review, validate and retire passing work |
| `/todo-loop [OPTIONS]` | Run approved items serially |
| `/todo-help` | Display this reference |

Loop options: `--check` (read-only), `--max-items N`, and `--max-fails K`.
The default failure limit is 2. Checkpoint's guarded commit and fix-ahead
behavior is specified in its skill; none of these commands bypasses its gates.

Use the repository containing the intended `.local/TODO.md`. An isolated
Desktop worktree without that ignored directory stops at preflight. Opening
the original checkout is the simplest way to use its existing queue.

Example: `/todo-add fix search totals capped at 10000`, then use its generated
ID with spec, plan and ready. `/todo-next` chooses the smallest-Order eligible
ready item. Explicit IDs do not bypass readiness or prerequisites. Priorities
are P0 urgent, P1 high, P2 normal/default, P3 low; hard prerequisites precede
dependents. Effort is Light/Medium/Heavy, independent of reasoning difficulty.

## Cline adaptation

- Installed as native Cline skills. In VS Code 4.1.28, use the workflow
  shortcuts with a `.md` suffix, such as `/todo-spec.md ID`; they load the
  same skills. The shortcut files live in `~/Documents/Cline/Workflows/`.
  Cline clients with native skill menus can use the names without `.md`.
- Uses Cline's selected model. New plans record `model: cline` plus reasoning
  difficulty; legacy Claude/non-Claude tags are recommendations unless the
  plan explicitly requires another executor. No Claude CLI or helpers needed.
- Fresh read-only verification agents are used when available and authorized;
  otherwise direct review is disclosed. Checkpoint reviews the full attributed
  change set, including untracked files, rather than trusting git snapshots.
- Checkpoint runs `git autocommit` only when repository rules permit, `.local/`
  is ignored, the alias is verified and every dirty path belongs to the item.
  Otherwise it reports the commit blocker and preserves the handoff. Loop
  stops after a skipped/failed commit. No skill pushes.
- `/todo-loop --check` is read-only. Unknown Cline approval settings stop
  unattended execution; the skills never change them. The loop does not
  schedule jobs, use Claude cron/notifications, infer abandoned-agent liveness,
  or support Claude's `--stall-minutes` option.
- Invoke in a repository with file-writing capability for tracking changes.
  If Cline's current mode blocks writes, switch to an appropriate mode before
  trying again; the skills do not change mode or permissions themselves.
