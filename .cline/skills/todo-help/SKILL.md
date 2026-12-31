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

Status lives only in `.local/TODO.md`, with ID, Priority, Type, Status, Effort,
Prerequisite and Summary; row order is the queue. Active specs/plans live in
`.local/todos/`; passing checkpoint moves them to `.local/completed/` and
removes the row. `done` still needs checkpoint.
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
| `/todo-checkpoint ID` | Verify, review, fix and retire one item |
| `/todo-loop` | Direct you to Claude and stop, no writes |
| `/todo-help` | Display this reference |

Use the repository containing the intended `.local/TODO.md`. An isolated
Desktop worktree without that ignored directory stops at preflight. Opening
the original checkout is the simplest way to use its existing queue.

Example: `/todo-add fix search totals capped at 10000`, then use its generated
ID with spec, plan and ready. `/todo-next` takes only `ready` items whose plan
says `local: yes`, in table order; it does not take a plan with board cards.
Explicit IDs do not bypass readiness or
prerequisites. Priorities are P0 urgent, P1 high, P2 normal/default, P3 low;
hard prerequisites precede dependents. Effort is Light/Medium/Heavy,
independent of reasoning difficulty.

## Cline adaptation

- Installed as native Cline skills. In VS Code 4.1.28, use the workflow
  shortcuts with a `.md` suffix, such as `/todo-spec.md ID`; they load the
  same skills. The shortcut files live in `~/Documents/Cline/Workflows/`.
  Cline clients with native skill menus can use the names without `.md`.
- Uses Cline's selected model. New plans record `model: cline` plus reasoning
  difficulty. Claude `model:` tags don't switch Cline's provider; Cline takes
  only `local: yes` plans without board cards. No Claude CLI or helpers needed.
- Fresh read-only verification agents are used when available and authorized;
  otherwise direct review is disclosed. Claude's checkpoint reviews the full
  attributed change set, including untracked files, rather than trusting git
  snapshots.
- `/todo-checkpoint` follows Claude's checkpoint command and is the only Cline
  skill that commits, with `git autocommit`. `/todo-loop` only points to Claude
  and stops. No skill pushes.
- With a Kanban board, `/todo-plan` writes and pushes cards, `/todo-ready`
  releases them, and `/todo-checkpoint` certifies the built branch in a worktree
  under `/tmp` and archives the cards.
- In Cline, run `/todo-next` one item at a time, then `/todo-checkpoint <ID>`.
- Invoke in a repository with file-writing capability for tracking changes.
  If Cline's current mode blocks writes, switch to an appropriate mode before
  trying again; the skills do not change mode or permissions themselves.
