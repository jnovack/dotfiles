---
name: todo-add
description: Capture a raw work item in the repository's ordered .local/TODO.md queue. Use /todo-add with a description, or when asked to record deferred work with a durable TODO ID.
---

# Add a TODO

Usage: `/todo-add <description>`.

Before writing, run this read-only check from the session's existing working
directory. It returns the repository root, the `tracker` path (whether or not
it exists yet) and the `policy` path; do not search for them.

```sh
python3 ~/.cline/skills/todo-help/scripts/preflight.py --allow-missing-tracker
```

A nonzero exit stops without changes. Read the returned `policy` file before
writing.

1. Read the description from the user's request. If missing, ask for it and
   change nothing. This command captures work; it does not implement it.
2. Choose the category from the change: tests → TEST; refactoring → REFACTOR;
   CI/build/Docker → CI; observability → LOG; bugs → FIX; new capabilities →
   FEAT; documentation → DOCS; API → API; database → DB; UI → WEB; otherwise
   TASK. Generate a unique stable ID using the shared policy's scan of active
   and completed IDs.
3. Ensure `.local/` is ignored and `.local/todos/` exists. Create the tracker
   with the shared schema if absent; migrate old columns in place if necessary.
4. Assess Type and Priority independently. Insert a `raw` row with Effort `—`,
   a concise summary and the assessed queue position. Preserve essential
   details, options for open decisions and dependency notes even if they need
   a separate note below the table. Escape literal pipes in Markdown cells.
5. Re-read before writing; preserve unrelated rows. Maintain queue order and
   report ID, Type, Priority, Order, reasons and any queue changes.

Confirm the tracker path and suggest `/todo-spec <ID>`. Do not create a spec or
plan in this command.
