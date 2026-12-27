---
id: intent-capture
scope: global
requires: [change-sizing, documentation-style]
order: 24
---

## Intent Capture

Claude writes the code and its tests, so Claude records the *why* of any
intentional or non-obvious behavior in the same change, unprompted. Change
Sizing can only respect intent that was written down.

- **Inline at the code point, as current state.** A comment says what the code
  does now and why it must: the constraint, the invariant, or what breaks
  under the obvious alternative ("a .env line wins over the Vaultwarden
  field"). A reason on the changed lines survives refactors; one in chat or a
  distant file does not.
- **No history in code, comments or docs.** Never write how the code got
  here: what it was renamed from, used to be, replaced or "once" did; who
  decided it or when; dates, ticket or TODO IDs of finished work; "no longer",
  "any more", "keep X so it never comes back". That story belongs in the
  commit message (and a changelog or ADR, where the repo keeps one). Test each
  comment: does it read true to someone who never saw the old code? If not,
  restate it as present fact or delete it.
- **Behavior gets a guard test, not prose.** If it is observable at runtime, add
  a named test that states the decision and fails when it is reverted.
- **Decisions reached in conversation go to persistent memory.** Reserve
  numbered ADRs for architecture forks with live alternatives; implementation
  choices go inline or in a guard test.
