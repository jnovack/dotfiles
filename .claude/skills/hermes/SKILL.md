---
name: hermes
description: Talk to Hermes, the operator's self-hosted agent, through its gateway API — send it a brief in short rounds, review each reply and probe its status after a timeout, keeping Claude's own token use low. Use whenever the work involves sending something to Hermes or asking it to act, for example "ask Hermes", "send it to Hermes", "have Hermes build/fix its skill", "brief Hermes", "what is Hermes doing", or writing a brief or review findings for Hermes. Not for editing the hermes Ansible role, which configures Hermes's host.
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
- **Hermes does the work on its own skills, and the repo PRs it can open.**
  Claude frames the problem, verifies the result, and sends revisions.
  Frame each problem: what is wrong, the evidence (path, section), the
  limits, and what done looks like. Don't dictate the fix: no replacement
  text, no exact edits. Hermes spends its free tokens working out the
  solution (operator, 2026-12-11). Never draft a whole skill for Hermes to
  write verbatim either (operator, 2026-12-10). One problem per numbered
  line keeps the rounds from looping.
- **Never edit Hermes's skills from outside**, over SSH or otherwise, even
  text Hermes can't type: it is "a merge nightmare" (operator, 2026-12-11).
  When Hermes hits a hard limit, build a helper in the hermes Ansible role
  and give Hermes rules for using it. Read-only SSH checks are fine.
- **No feature briefs.** For real work (a playbook, a CT, a PR) the
  operator asks Hermes in plain words, and Hermes works out the path from
  the repo's AGENTS.md and its own skills. Claude reviews the session and
  the result afterwards, and fixes the guardrails (AGENTS.md, a README, a
  skill) where Hermes could not work it out (operator, 2026-12-10). The
  briefs and rounds below are for guardrail work, such as healing a skill.

## Facts that shape every prompt

- **Context is 128K.** A long prompt makes Hermes compact repeatedly and spin
  for hours. Short prompts also come back sooner.
- **Each request is a fresh session.** It remembers nothing from the last
  round unless the request carries the history (`--continue`), and the
  history fills its context again every round.
- **Hermes re-checks everything it is not told to skip.** That is where
  most of its time goes.
- **Secret redaction rewrites what Hermes types** (upstream #16700;
  `security.redact_secrets` is on, and fix PR #16849 is unmerged). An
  assignment to a credential-like name (`GH_TOKEN`, `GITHUB_TOKEN`,
  `GH_AUTH_METHOD`) or a token-like value reaches the tool, and the file, as
  `***`. Hermes's own reads and diffs are masked too, so it can't see the
  damage. In any prompt touching such text:
  - Name the limit as a constraint. Hermes must not type those names or
    values. An edit whose search text contains them is masked, matches
    nothing, and loops.
  - Put no literal names in the prompt's checks either. Hermes would copy
    them into a command.
  - Ask for evidence as `base64 -w0` and decode it locally.
  - Never ask for chr() assembly: the operator rejected it (2026-12-11).
    Have Hermes remove credential-shaped text from files, or describe it
    in prose, rather than write it more cleverly.

## Whose tokens count

Hermes runs on a local model, so its tokens are free: don't report them to
the operator, and don't shape a round to save them (operator, 2026-12-10).
Claude's tokens cost money, so spend them on judgment, not on reading:

- Ask for a reply that is cheap to check: a `diff -u` against a `/tmp`
  snapshot Hermes takes before editing, a `grep -n` of the changed lines,
  or a `git diff --stat`. Not a whole file, a section or commentary.
- Watch a running round through `/api/sessions` (one line per session).
  Never read the background output file or a session's transcript.
- Read a past session from `~/.hermes/state.db` with a script run over SSH
  that prints one short line per message, then pull only the rows that
  matter. Never dump a session whole.
- Don't spawn a subagent to run rounds unless the operator asks: it starts
  cold and re-reads what the main session already knows.

## Step 1: Write the brief

For more than one round, write the whole plan first as a brief, split into
rounds with **one deliverable each** (a file, a fix list, a test batch). In a
repo with `.local/todos/`, save it as `.local/todos/<ID>.brief.md`; otherwise
in the scratchpad. Reasoning and background go in the brief's notes or the
TODO, never in a prompt.

## Step 2: Write the round's prompt

About ten lines. Name the exact paths, then a numbered list of problems,
each with its evidence. Then the goal and limits, the one check that proves
it, and what to reply with:

```text
<Round N of M: one-line goal>. Offline only: no push, no PR, no host contact.
Files: <exact paths>. Copy each to /tmp/*.orig first.
1. <problem>: <evidence, and why it matters>.
2. <problem>: <evidence>.
Goal: <what done looks like>. Limits: <what not to touch>. Don't re-verify <files already reviewed>.
Run <one check>.
Reply with <diff -u against the .orig | the changed lines (grep -n) | the check's output>. Nothing else.
```

- Review findings are the same shape: one numbered problem per line, with
  the path and what is wrong, not the replacement text. No severity essays.
- Ask for small test batches (two or three cases), never "fix until green"
  across many cases.
- Ask for hashes and output, not commentary. The reply is evidence for the
  review; prose is not.

Save the prompt as a file in a fresh job directory under the scratchpad,
such as `<scratchpad>/hermes/r1/prompt.txt`.

## Show the operator every round

The operator wants to watch each exchange, to judge whether Hermes is doing
well (operator, 2026-12-09). For every round, status probes included:

1. **Before sending**, print the prompt to the operator verbatim, in a
   `text` fence, under a line naming the round (`Round 2 of 4 → Hermes:`).
2. **After the reply**, print Hermes's final message verbatim (`reply.txt`)
   in a `text` fence, before your own review of it. On a timeout, say so and show the probe's reply instead. If the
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
directory and prints the reply followed by a `--- usage:` line. Of that
line only `finish=` matters: `error` or `length` means the round looped or
was cut off. Use `--continue` only when the round needs Hermes's last
answer; a fresh prompt naming exact paths is usually shorter. Run `hermes-send --help` for the full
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
second session on the same files. Send this instead, in a new job directory:

```text
Read-only status check. Change nothing, fix nothing, do not continue earlier work.
1. Run: ls -la <the paths the round writes>
2. Run: <the round's check> 2>&1 | tail -25
Reply with the raw output of 1 and 2. Nothing else.
```

Don't ask Hermes whether the timed-out session is still running. The probe is
a fresh session that can't see the others, and it answers "no" anyway (see
Lessons, 2026-12-09 Vaultwarden round 1). Read the gateway's session list
instead; it is one line per session. The newest `api_server` session whose preview
starts with the round's first line is that round; while its `last_active` is
recent and `ended_at` is empty, it is still working. An `api_call_count`
that keeps climbing with no file written is the sign of a loop:

```sh
curl -sS --max-time 15 -H @"$HOME/.config/hermes/api-header" \
  "https://hermes.oz.local:8642/api/sessions?limit=5" |
  jq -r '.data[] | [.id, .last_active, .ended_at, .api_call_count, (.preview // "" | .[:40])] | @tsv'
```

Wait while it is working, then send only what the probe shows is left.

## Step 4: Review the reply

Hermes's report is a claim, not evidence. Check its files and output against
the round's prompt and the repo's rules, and write findings in the Step 2
shape for the next round. When the work is done, ask Hermes for
`sha256sum` of the final files and record them, so a later
edit to its skill can be spotted.

## Step 5: Record what was learned

After every round, note its job and deliverable where the work is tracked
(the TODO note or retirement record). Then:

- If the round taught something new about working with Hermes (a failure
  mode, a loop, a prompt shape that worked), add a dated line to
  **Lessons** below with the evidence, in this skill's dotfiles source
  (`~/.claude/skills` links there). Update that repo's
  `.local/COMMIT-MSG.txt` too.
- If it only confirms an existing lesson, change nothing.
- If a lesson turns out wrong, fix or delete it. Don't leave both.

## Lessons

Newest first. Each one: date, what happened, the rule it gave. Token
counts below are Hermes's, recorded before 2026-12-10: read them as signs
of looping and time spent, not as cost.

- **2026-12-11, proxmox-lxc backup pool (TASK-LXCPOOL-01).** Hermes wrote
  PVE API and CLI forms into its skill without checking them. Round 1
  used `GET /cluster/resources?type=lxc` (the `type` filter accepts only
  `vm`, `storage`, `node` and `sdn`). Round 2 turned the deprecation note
  "use `PUT /pools/?poolid=`" into `pvesh set /pools/?poolid=lxc`, which
  pvesh resolves to the deprecated per-pool path with a pool named
  `?poolid=lxc`. Claude caught both by reading the PVE source and
  `pvesh usage` on a node, read-only. Rule: when a skill gains an API
  call, a filter value or a CLI command, check each one against
  `pvesh usage` or the source before relaying the review, and name that
  evidence in the finding. Round 1 also timed out at 1500 s but kept
  working and landed its edit: review the files, not the lost reply.

- **2026-12-11, GitHub skill fixes brief (FIX-GHSKILL-01 and three
  others).** Claude started pre-writing the replacement text and an
  expected hash for each edit. The operator stopped it: frame the
  problem, its limits and helpful context, and let Hermes work out the
  solution with its own tokens. Rule: prompts name problems, evidence,
  goal, limits and a check, never the fix. Verify with `diff -u` against
  a snapshot Hermes takes before editing. This replaces the "exact text"
  and "own copy" rules from 2026-12-10 below.
  - Round 1 asked for a missing-wrapper fallback that "fits the stop
    rule". Hermes added a self-repair step instead (rebuild the wrapper,
    restart its backend). Round 1b fixed it once the goal said "leads to
    the operator, with nothing for you to rebuild or reconfigure". Rule:
    when the answer is "stop and tell the operator", put that in the goal.
    Hermes reads a stop rule as permission to try one repair first.
  - Round 3's diff showed `GH_AUTH_METHOD=***` with the line cut short.
    A read-only round returning the files as `base64 -w0` showed the
    redaction had written `***` into the files themselves, in 4 spots
    (one a script's variable value). Any `<NAME_WITH_AUTH>=<value>` text
    matches. Rule: when a reply shows `***`, have Hermes return the bytes
    base64-encoded and decode them locally; its plain reads and diffs are
    redacted too, so it can't see the damage itself.
  - The trial of `hermes-redact-check` (session `api-9526ecc45ae13431`)
    worked in part. A fresh session loaded the temporary skill unprompted,
    snapshotted the file, surveyed it, edited by line number and verified
    with `--against`. But it typed `***` as the new value itself, twice:
    its reasoning planned `"none"`, and the stored call holds `***`, while
    a printf of a "maskable" line survived intact. Rule: the masking you can
    rely on is in what Hermes reads, and the model copies it. Guidance must
    say "asterisks are a mask, never a value; write the literal value", and
    every edit needs a mechanical verify step.

- **2026-12-10, proxmox-lxc-remove revision (FEAT-LXCRMSKILL-01).**
  - "Add a check, reply with the whole Checks section" hit a repetition
    loop. The gateway discarded the response (`finish=error`, 38K tokens),
    and a probe (31K) showed the file was unchanged.
  - Resent with the exact bullet to insert and a reply of only
    `sha256sum` plus `grep -A2`, the edit landed (67K tokens).
  - The same day, a read-only "remove dopbase" plan round cost 457K.
  - Rule: when a round loops, probe and don't resend it. Re-ask with a
    smaller reply: a hash and a grep or diff, not a section. (Sending the
    exact text was superseded on 2026-12-11.)

- **2026-12-10, proxmox-lxc rewrite (rounds 14-14 check).** Claude wrote
  the skill file and sent it inside the prompt for Hermes to write
  verbatim (102.9K tokens, versus 400K+ for rounds where Hermes edits
  its own skill). The hash differed only because Hermes's write tool
  drops the final newline (same as round 9's pr-body.md). Rule: when a
  verbatim write's hash differs, hash the draft minus its last byte
  (`head -c <size-1>`) before asking for the file. Have Hermes read the
  file before writing it: its write tool refuses to overwrite a file
  that the task has not read.

- **2026-12-10, Vaultwarden rounds 1-2 (FEAT-VAULTWD-01).** Round 1 (one
  160-line playbook) cost ~1.79M input tokens over 37 API calls; round 2
  (a doc fix, a README section, 5 tests) cost 1.07M over 17 calls, after a
  restart had cleared the "hermes" masking. `GET /api/sessions` shows
  `cache_read_tokens` 0 for every session: Hermes's model calls get no
  prompt caching, so every API call re-reads the whole context. Rule: a
  climbing `api_call_count` in `/api/sessions` is how a loop shows.
  Restarting the
  gateway (an `.env` change through the hermes role) clears the
  in-memory redaction list.
- **2026-12-10, Vaultwarden CT build (round 4).** The same kind of round
  as Dopbase's 3.5M build cost 1.49M (22 API calls, 30 tool calls, about
  26 minutes) when the prompt said to start the installer detached with
  nohup and read only `tail -n 3` of its log, at most every 5 minutes.
  Rule: for any long install, say both things in the prompt.

- **2026-12-09, Vaultwarden round 1 (FEAT-VAULTWD-01).** A one-file
  playbook round timed out at 900 s with nothing written. The status probe
  (46.7K tokens) said "no other session of mine is working on this, and
  nothing is waiting on a command approval", but Hermes's web UI showed
  the round still running. A probe is a fresh session and can't see the
  others. Rule: a probe reports file state only. Check liveness with
  `GET /api/sessions` (no tokens; the round was still active 40 minutes
  in, at 1.6M input tokens), and never resend on the probe's word.

- **2026-12-09, PR #2 body edit (round 9).** The prompt said to run
  `gh pr edit`. Hermes has no `gh` login (it uses a GitHub App token
  through its `github-pr` skill), so `gh` started a device-code login and
  the operator cancelled the round after 780K tokens. Rule: for repo
  actions as the bot, hingle-mccringleberry (PR create, read, update,
  close), don't ask Hermes to use `gh`; say "through your github-pr
  helper", and add "never start a login or device-code flow; stop if
  auth fails". `gh` stays fine for anything else, such as cloning or
  reading public views or the public API.

- **2026-12-09, Dopbase build + inventory PR (round 8).** Hermes's PR
  added the 4 requested lines and also rewrote an unrelated comment:
  `hermes-docker.yml` became `«redacted:secret-source»-docker.yml`. Its
  output redaction leaked into a file it edited. The round cost 3.5M
  tokens. Rule: review every PR diff line by line for edits outside the
  ask (`gh pr diff`), and ask for `git diff origin/main --stat` in the
  reply so stray changes show up as extra deletions.

- **2026-12-09, proxmox-lxc dry run (FEAT-LXCSKILL-01 round 7).** A
  read-only preflight round asked for "each check's raw output" and cost
  1.05M tokens (1,018,687 prompt), ten times a skill-writing round: Hermes
  pulled whole API listings and a DNS zone export into its context. It
  also ran ping over SSH when its own CT lacked cap_net_raw, beyond the
  one no-op SSH asked for. Rule: for live checks, ask for one line per
  check (pass/fail plus the deciding value) and name the filter
  (`jq`, `grep`) to apply at the source; say what to do if a check
  cannot run, rather than leaving it to improvise.

- **2026-12-09, proxmox-lxc skill (FEAT-LXCSKILL-01).** A two-line edit
  to Hermes's own skill, with "change nothing else, don't re-verify",
  still cost 118K (117K prompt, under 1K completion). Rule: batch small
  fixes to a skill into one round, since each round costs Claude a prompt
  and a review.
- **2026-12-09, same work.** The brief named `keys/ansible.pub`, which is
  gitignored, so Hermes had no copy and offered a different key it found
  in the repo. Rule: check that every path a brief names exists where
  Hermes looks (in git, for a clone) before sending, and have skills say
  "stop if missing, never substitute".
- **2026-12-09, same work.** Hermes's full-file reply was byte-identical
  to the file on disk. Rule (revised 2026-12-10, since a whole file costs
  Claude tokens to read): snapshot the file over SSH before the round,
  apply the same edits to a local copy, and ask only for `sha256sum`.
- **2026-12-09, Dopbase install plan (TEST-DOPBASE-01).** A plan-only round
  over three small script files cost 118K (107K prompt, 11K completion).
  Of its six "problems found", one was a false positive: it said an unset
  `var_arm64` forces a prompt, but the engine skips that check on amd64.
  Hermes had not read the engine (community-scripts/core), and two other
  findings were deliberate project choices. Rule: when asking Hermes to
  find faults in code that calls an engine or library, name where that
  code lives, or have it mark each claim it did not check against the
  source; check every finding before relaying it.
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
- **2026-12-08, github-pr skill.** After a long brief and a long first
  review, the operator said prompts must be shorter and more specific.
  Rule: about ten numbered lines, reasoning kept out of the prompt.
- **2026-12-06, Proxmox skill fix (TASK-PVESKILL-01).** Hermes fixed all
  8 review findings in its own skill in about 10 minutes, at 577K prompt
  tokens. A diff against a snapshot taken before the round confirmed it.
  Rule: snapshot Hermes's files before a fix round, and review the diff,
  not its report.
