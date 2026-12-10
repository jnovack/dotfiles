---
name: clean-writeup
description: Write a final-state technical how-to, setup guide, or README from a conversation, showing only the working solution and omitting the debugging journey; and give each easy-to-forget convenience setting (a toggle, escape hatch or tuned value on a box or network) its own short user-facing page. Use whenever the user asks to "write this up," "document what we did," "turn this into a guide/README," or similar, after a session that involved any troubleshooting, false starts, or iteration. Also use, in a private devops repo that configures boxes over SSH or the user's own network, whenever a session adds or changes such a setting, even if no write-up was asked for.
---

# Clean Writeup

Turn a conversation that solved a problem into documentation for someone who
wasn't there and doesn't need to be walked through how you got there — only how
it works now.

## Why this needs a deliberate step

A conversation is written in chronological order, and a lot of that order is
failed attempts, wrong turns, and things that got reverted. Left to the natural
reading of the transcript, the instinct is to narrate it like a story: "first we
tried X, that didn't work because Y, so we switched to Z." That's a fine story
for a retro, but it's the wrong artifact for a setup guide — a reader following
the doc doesn't want the history, they want the steps that get them from zero to
working. Treat the chat log as scratch material to mine for the final state, not
as an outline to summarize.

## Steps

1. **Determine public or private documentation**  Ask the user whether or not
   this is for public consumption (where you are to use generic variables,
   hostname, ip addresses, etc) or for internal private documentation (where you
   can list all private infomation as necessary), or both (in which case you
   produce two documents).
2. **Determine the actual final state, not the last thing said about it.** Read
   the real, current files/config/commands — don't trust chat messages
   describing what they contain, since those can be stale by the time
   troubleshooting moved on. If you have file access, check it directly. If you
   don't (pure conversation, no repo), reconstruct the final state by working
   backward from the last successful version of each piece, discarding anything
   that was later changed or abandoned.
3. **Throw out everything that didn't survive.** Any command, config value, code
   snippet, or approach that was tried and later replaced does not belong in the
   output at all — not as a mention, not as a "note: we initially tried X." If
   it's not part of the working solution, it doesn't exist for this doc.
4. **Identify the audience and their starting point.** Assume a third party with
   no context on the conversation: what do they need already installed or
   already know before step 1? That's the prerequisites section.
5. **Write it as an ordered procedure, not a narrative.** Steps a reader
   executes in sequence, each one an action ("Install X", "Set the following
   environment variable", "Run this command"), not a description of a decision
   process.
6. **Use runnable code blocks for every command, config file, or snippet**, with
   a language tag, so they can be copy-pasted directly.

## Failure modes to catch before finalizing

- **Chronological bias**: if a sentence in your draft would only make sense to
  someone who watched the conversation happen ("now that we've fixed the port
  conflict...", "as mentioned earlier..."), cut it. The doc has no "earlier."
- **The diff trap**: this is not a changelog. Don't describe what changed from a
  previous state — describe what *is*, as if it were built this way from
  scratch. No "we switched from A to B" — just document B.
- **Contamination from failed attempts**: if the conversation had many wrong
  turns and one success, most of the raw material is noise. Actively filter
  rather than summarizing everything you see. It is ok to reference a deviation
  from a normal setup.

## Output format

Unless the user specifies otherwise, structure the guide as:

```markdown
# [Title describing what this sets up]

## Prerequisites

- [Tools, accounts, versions needed before starting]

## Steps

### 1. [First action]

[Brief context if needed, then the command/config]

​```bash
[runnable command]
​```

### 2. [Next action]

...

## Verification

[How to confirm it worked — a command to run or output to expect]
```

Omit the Verification section only if there's no clear way to confirm success.
Adjust headers to fit the domain (e.g., "Configuration" instead of "Steps" for a
config-only task).

## Settings pages

A write-up covers the path from zero to working. It is the wrong place for the
small switches that pile up along the way: the setting that hides a cursor and
how to turn it back on, a brightness tuned by eye, the line that switches a
box from kiosk to desktop, two values that must change together. Each one is
convenient when it is made and forgotten by the time it is needed. Give each
its own short page, so the answer to "how do I turn this off again?" is one
page, not a search through a long guide.

### When

- **Private devops repos**, ones that configure boxes over SSH or customize
  the user's own network and devices: do it unprompted, in the same change
  that adds or alters the setting. These pages are private documentation, so
  real hostnames, addresses and paths are fine, and step 1's public-or-private
  question does not need asking.
- **Walk-throughs being built** (a guide for setting up a device, for
  example): these settings get dropped as the guide is written. Collect them
  into pages instead of burying them in the steps, and link to the pages
  from the guide.
- **Public projects: only with the user's explicit consent.** Ask first.
- **Forks: never without explicit consent.** Pages added there end up in
  someone else's project.

### What gets a page

A setting the user would otherwise have to rediscover:

- an escape hatch or off switch (show the hidden cursor, leave the kiosk for
  the desktop)
- a value tuned for convenience or by eye (brightness, a dimming schedule)
- an override of an automatic default (a pinned location)
- settings that must change together, or that look alike but mean opposite
  things (two rotation values that turn opposite ways)

Not: steps that only happen once during setup (those belong in the guide), or
anything the tool's own documentation already covers well.

### Where

- One page per setting in `docs/` in the source, plus `docs/README.md`
  indexing them with a line each.
- If the repo installs onto a device, the installer also copies the pages
  there (by default `/opt/docs/`), so the notes are on the box when the user
  is.
- The project README links to the pages and does not repeat them, so each
  setting is written down once.

### Shape

The reader is usually the user, standing at the device months later. Every
clean-writeup rule applies: final state only, no history. One sentence of
*why* the setting is the way it is ("the cursor is hidden because the window
manager flashes an arrow after touches") is current fact, not history. Keep
it.

```markdown
# [Setting name]

[What it does now and why, in two or three sentences. Where it lives
(the file), and whether reinstalling keeps it.]

## [Change it | Turn it off | Show it]

​```sh
[commands that run on the device itself, not over SSH from elsewhere]
​```

## [Back to the default]

​```sh
[commands]
​```

## Check it

​```sh
[one command and what its output means]
​```
```

Use the headings that fit: a tuned value gets "Change it" plus a short table of
what the values look like, and an off switch gets "Turn it off" and "Turn it
back on". Aim for a page that fits on one screen.

## If the user's request is ambiguous

If it's unclear whether they want a full setup guide, a shorter reference
snippet, or something else (a Slack message, a PR description), ask — the "no
debugging history" rule applies regardless, but the shape of the output depends
on the target audience and use case.
