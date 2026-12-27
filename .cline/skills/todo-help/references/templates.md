# TODO sidecar templates

Use these templates for new Cline TODOs. Preserve existing compatible fields.
Do not add lifecycle status, priority, order, effort or type to frontmatter;
those live only in `.local/TODO.md`.

## Specification

```markdown
---
id: <ID>
summary: <one-line summary>
created: <YYYY-MM-DD>
---

## What

<Concrete change, grounded in the current repository.>

## Why

<Current failure or missing capability and its impact.>

## Acceptance Criteria

- <Observable, verifiable result.>

## Dependencies

<Hard prerequisite IDs and external requirements, or None.>

## Constraints

<Compatibility, performance and scope requirements with reasons, or None.>
```

## Implementation plan

````markdown
---
id: <ID>
model: cline
reasoning: <mechanical|standard|complex>
created: <YYYY-MM-DD>
unattended: <yes or quoted "no — reason">
---

## Overview

<Approach in one to three sentences.>

## Steps

1. <Concrete step with verified paths and durable symbol names.>

## Placement

| New or moved | Lives in | Reuses / extends | Shared or copy reason |
| --- | --- | --- | --- |
| <symbol or file> | <path> | <existing helper> | <reason> |

<Use None — modifies existing code only when appropriate.>

## Commands

<Every implementation/validation shell action, one self-contained line each.
Steps and DoD cite these commands. Replace examples with the project's commands.>

```bash
go test ./...
go test -race ./...
```

## DoD Checklist

### Core

- [ ] Review findings adjudicated; review independence stated accurately
- [ ] Required checks pass and exercise the intended behavior
- [ ] Every acceptance criterion met
- [ ] Relevant documentation updated
- [ ] New technical debt has a tracked TODO ID

### Optional

- [ ] <Include only requirements justified by this spec, such as ADR or
  migration notes.>
````

Do not set `baseline:` during planning. Execution records HEAD once, preserving
it on retries. Checkpoint uses it to include committed, staged and unstaged work;
new untracked files must be read separately. Existing `reviewed:` fields from
Claude are hints only: this Cline port performs its checkpoint review over the
full attributed change set instead of writing git snapshot objects.
