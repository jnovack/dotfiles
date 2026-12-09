---
name: hermes
description: Talk to Hermes, the operator's self-hosted agent, through its gateway API — send it a brief in short rounds, review each reply, probe its status after a timeout, and record what each round cost. Use whenever the work involves sending something to Hermes or asking it to act, for example "ask Hermes", "send it to Hermes", "have Hermes build/fix its skill", "brief Hermes", "what is Hermes doing", or writing a brief or review findings for Hermes. Not for editing the hermes Ansible role, which configures Hermes's host.
---

# Hermes

Hermes is the operator's agent on its own host (Proxmox CT 131,
`hermes.oz.local`). It writes its own skills under `~/.hermes/skills/` and
opens PRs through its `github-pr` skill. Claude reaches it through an
OpenAI-compatible gateway, writes the prompts, and reviews what comes back.

## Before contacting Hermes

- **Ask the operator first for any new purpose.** An earlier OK covers only
  the work it named; check the project's memory for what is covered.
- **Never fetch or print the key.** It lives in `~/.config/hermes/api-header`
  (mode 600, one line `Authorization: Bearer ...`), kept by the operator.
  If it is missing, ask the operator; never look for it on the host, in a
  repo's `files/` or in `.env`.
- Command approvals Hermes triggers appear in **its** dashboard, not in
  Claude's session. A round that waits on one looks like a stall: tell the
  operator to check the dashboard.

## Facts that shape every prompt

- **Context is 128K.** A long prompt makes Hermes compact repeatedly and spin
  for hours. Short prompts also come back sooner.
- **Each request is a fresh session.** It remembers nothing from the last
  round unless the request carries the history (`--continue`), and history
  is billed again every round.
- **Hermes re-checks everything it is not told to skip.** That is where
  most tokens go.

## Step 1: Write the brief

For more than one round, write the whole plan first as a brief, split into
rounds with **one deliverable each** (a file, a fix list, a test batch). In a
repo with `.local/todos/`, save it as `.local/todos/<ID>.brief.md`; otherwise
in the scratchpad. Reasoning and background go in the brief's notes or the
TODO, never in a prompt.

## Step 2: Write the round's prompt

About ten lines. A numbered list of specific actions, each naming the exact
path, ending with the one check that proves it and what to reply with:

```text
<Round N of M: one-line goal>. Offline only: no push, no PR, no host contact.
1. <action>, in <exact path>.
2. <action>.
3. Don't re-verify <files already reviewed>.
4. Run <one check>.
Reply with <the file in full | the changed lines | the check's output>. Nothing else.
```

- Review findings are the same shape: one numbered fix per line, with the
  path and what is wrong. No severity essays.
- Ask for small test batches (two or three cases), never "fix until green"
  across many cases.
- Ask for files and output, not commentary. The reply is evidence for the
  review; prose is not.

Save the prompt as a file in a fresh job directory under the scratchpad,
such as `<scratchpad>/hermes/r1/prompt.txt`.

## Show the operator every round

The operator wants to watch each exchange, to judge whether Hermes is doing
well (operator, 2026-12-09). For every round, status probes included:

1. **Before sending**, print the prompt to the operator verbatim, in a
   `text` fence, under a line naming the round (`Round 2 of 4 → Hermes:`).
2. **After the reply**, print Hermes's final message verbatim (`reply.txt`)
   in a `text` fence, with the `--- usage:` total, before your own review
   of it. On a timeout, say so and show the probe's reply instead. If the
   reply is a whole file over about 150 lines, show its first and last 40
   lines and the `reply.txt` path.

Your review comes after both and never replaces them. A subagent's output
does not reach the operator, so when a subagent runs the rounds, its report
must carry each prompt and final reply verbatim, and the main session
prints them.

## Step 3: Send it

```sh
~/.claude/skills/hermes/scripts/hermes-send <job> <job>/prompt.txt
~/.claude/skills/hermes/scripts/hermes-send --continue <prev-job> <job> <job>/prompt.txt
```

Run it with the Bash tool's `run_in_background` set to true: a round can take
longer than a foreground command may run, and the harness says when it
exits. Pass `--timeout 1500` for a round that writes and runs tests
(default 900 seconds). Start no other Hermes round while one is running.

`hermes-send` writes `request.json`, `reply.json` and `reply.txt` in the job
directory and prints the reply followed by a `--- usage:` line. Use
`--continue` only when the round needs Hermes's last answer; a fresh prompt
naming exact paths is usually cheaper. Run `hermes-send --help` for the full
interface.

| Exit | Meaning | Do |
| --- | --- | --- |
| 0 | Reply received | Show it to the operator, then review it (Step 4) |
| 1 | Bad arguments, missing key file, or job already used | Fix the call; use a new job directory |
| 2 | Timed out or curl failed | Send a status probe (below); do **not** resend the round |
| 3 | Gateway answered with an error | Read the printed body; `gateway_auth_failed` means the key is wrong, tell the operator |

Is the gateway up? `curl -sS --max-time 15 -o /dev/null -w '%{http_code}\n'
https://hermes.oz.local:8642/health`.

### Status probe after a timeout

A timeout does not stop Hermes; it usually keeps working. Resending starts a
second session on the same files. Send this instead, in a new job directory
(costs about 30K tokens):

```text
Read-only status check. Change nothing, fix nothing, do not continue earlier work.
1. Run: ls -la <the paths the round writes>
2. Run: <the round's check> 2>&1 | tail -25
3. Say in one line whether another session of yours is still working on this.
Reply with the raw output of 1 and 2 and the one line. Nothing else.
```

Wait while it says a session is still working. Then send only what is left.

## Step 4: Review the reply

Hermes's report is a claim, not evidence. Check its files and output against
the round's prompt and the repo's rules, and write findings in the Step 2
shape for the next round. When the work is done, ask Hermes for
`sha256sum` of the final files (a cheap round) and record them, so a later
edit to its skill can be spotted.

## Step 5: Record the cost and what was learned

After every round, note its job, deliverable and `usage` total where the work
is tracked (the TODO note or retirement record). Then:

- If the round taught something new about working with Hermes (a failure
  mode, a cost surprise, a prompt shape that worked), add a dated line to
  **Lessons** below with the evidence, in this skill's dotfiles source
  (`~/.claude/skills` links there). Update that repo's
  `.local/COMMIT-MSG.txt` too.
- If it only confirms an existing lesson, change nothing.
- If a lesson turns out wrong, fix or delete it. Don't leave both.

## Lessons

Newest first. Each one: date, what happened, cost, the rule it gave.

- **2026-12-09, proxmox-lxc skill (FEAT-LXCSKILL-01).** A two-line edit
  to Hermes's own skill, with "change nothing else, don't re-verify",
  still cost 118K (117K prompt, under 1K completion): the per-round
  context load, not the work, sets the price. Rule: batch small fixes to
  a skill into one round; never send a one-liner alone.
- **2026-12-09, same work.** The brief named `keys/ansible.pub`, which is
  gitignored, so Hermes had no copy and offered a different key it found
  in the repo. Rule: check that every path a brief names exists where
  Hermes looks (in git, for a clone) before sending, and have skills say
  "stop if missing, never substitute".
- **2026-12-09, same work.** Hermes's full-file reply was byte-identical
  to the file on disk, so it served as the snapshot for the next fix
  round's diff and saved a ~30K `cat` round. Rule: ask for the file in
  full in the round that writes it, and diff the next round against that.
- **2026-12-09, Dopbase install plan (TEST-DOPBASE-01).** A plan-only round
  over three small script files cost 118K (107K prompt, 11K completion).
  Of its six "problems found", one was a false positive: it said an unset
  `var_arm64` forces a prompt, but the engine skips that check on amd64.
  Hermes had not read the engine (community-scripts/core), and two other
  findings were deliberate project choices. Rule: when asking Hermes to
  find faults in code that calls an engine or library, name where that
  code lives, or have it mark each claim it did not check against the
  source; check every finding before relaying it.
- **2026-12-09, hermes-send live check.** A one-line prompt with no tools
  ("reply OK") cost 14.8K tokens (14,754 prompt, 43 completion): Hermes's
  fixed cost per round, before any work. Rule: every round costs at least
  ~15K, so merge trivial asks into a real round instead of sending them
  alone.
- **2026-12-08, ansible-repo skill (FEAT-ANSSKILL-01).** One prompt asked
  for fixes plus a 6-case test plus "fix until green": it ran past a
  25-minute curl timeout, the fixes landed, and the test came back cut
  short. Split into three prompts, the same work finished. Rule: one
  deliverable per prompt.
- **2026-12-08, same work.** A 4-fix round cost 108K because Hermes
  re-checked every file. Rule: say "don't re-verify X".
- **2026-12-08, same work.** A "fix until green" round over 12 test cases
  cost 362K, the most of any round. Rule: small test batches.
- **2026-12-08, same work.** A read-only status probe cost about 30K and
  showed the timed-out round's fixes had landed. Rule: after a timeout,
  probe; don't resend.
- **2026-12-08, same work.** Round costs for scale: a `SKILL.md` round 78K,
  a script round 127K, a checksum round 30K.
- **2026-12-08, github-pr skill.** After a long brief and a long first
  review, the operator said prompts must be shorter and more specific.
  Rule: about ten numbered lines, reasoning kept out of the prompt.
- **2026-12-06, Proxmox skill fix (TASK-PVESKILL-01).** Hermes fixed all
  8 review findings in its own skill in about 10 minutes, at 577K prompt
  tokens. A diff against a snapshot taken before the round confirmed it.
  Rule: snapshot Hermes's files before a fix round, and review the diff,
  not its report.
