# Run todo-spec

This is a compatibility shortcut for Cline VS Code's workflow menu.
The existing skill is the authoritative procedure.

1. Load the `todo-spec` skill with Cline's skill tool if available.
   Otherwise read this file in full before taking any TODO action:

   `cat ~/.cline/skills/todo-spec/SKILL.md`

2. Treat invoking `/todo-spec.md` as invoking `/todo-spec`. Preserve
   every trailing argument, including TODO IDs and flags. If required
   arguments are missing, follow the skill's missing-input behavior.
3. Follow the skill, including its linked shared policy, gates, scope
   and stopping rules. Resolve relative links from the skill's own
   directory, not from this workflow directory.

Do not invent a replacement procedure or run a later lifecycle step
just because this shortcut was used.
