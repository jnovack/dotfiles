---
name: hermes
description: Talk to Hermes, the operator's self-hosted agent, through its gateway API — send it a brief in short rounds, review each reply and probe its status after a timeout, keeping Claude's own token use low. Hermes is for work that touches the operator's infrastructure — VMs and CTs, DNS, networking, storage, the hosts and services on them — and for Hermes's own skills and guardrails. Use whenever the work involves sending something to Hermes or asking it to act, for example "ask Hermes", "send it to Hermes", "have Hermes build/fix its skill", "brief Hermes", "what is Hermes doing", or writing a brief or review findings for Hermes. Not for a general question, draft or second opinion from a local model (use the openwebui skill), not for pre-reading a log (`ask-local`), and not for editing the hermes Ansible role, which configures Hermes's host.
---

# Hermes

Hermes is the operator's agent on its own host (Proxmox CT 131,
`hermes.oz.local`). It writes its own skills under `~/.hermes/skills/` and
opens PRs through its `github-pr` skill. Claude reaches it through an
OpenAI-compatible gateway, writes the prompts, and reviews what comes back.

## Before contacting Hermes

- **Hermes is for infrastructure.** Send it work that touches the
  operator's environment: VMs and CTs, DNS, networking, storage, the hosts
  and services on them, and its own skills. A task that only needs a local
  model to think (draft, reword, summarize, brainstorm, a second opinion)
  goes to the [openwebui skill](../openwebui/SKILL.md) instead. That skill
  opens no Hermes session and sets off no tool calls or approvals. Both
  share Qwen4 on gardevoir, whose queue holds one request, so a general
  ask sent to Hermes also delays its real work (operator, 2026-12-26).
- **Ask the operator first for any new purpose.** An earlier OK covers only
  the work it named; check the project's memory for what is covered.
  A todo plan that sends to Hermes is already covered: run its rounds
  without asking, attended or not (operator, 2026-12-24).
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
  write verbatim either (operator, 2026-12-10). One problem per round
  keeps the rounds from looping (Step 2).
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
- **Hermes builds the CTs; standing OK to ask it** (operator, 2026-12-29).
  For an LXC named in a plan marked `ready`, ask Hermes to create it, without
  asking first. A review-marked `ready` counts.
  - Hermes owns the whole chain: build, backup pool, replication, and the PR
    with the inventory host records and basic playbook. A Claude plan or
    change never adds host records for a CT that does not exist yet: put
    "Hermes builds it, PR merged" as a step the rest depends on.
  - Ask for an install, in plain words, with CTID, hostname, IP, node and
    size. A request that reads like raw specs can make Hermes decide no
    skill applies and hand-build it.
  - Then verify (PR, root key, nesting, pool, replication) and do any post
    setup.

## Facts that shape every prompt

- **Context is 128K.** A long prompt makes Hermes compact repeatedly and spin
  for hours. Short prompts also come back sooner.
- **Each request with a new first message is a fresh session.** It
  remembers nothing from the last round unless the request carries the
  history (`--continue`), and the history fills its context again every
  round. The gateway keys the session on a hash of the client's system
  prompt plus the first user message, so resending a prompt byte for byte
  reuses its old session, including the system prompt stored when that
  session began. To repeat a prompt as a new run, change one byte (an
  extra trailing newline does it).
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
- **Hermes's replies are scrubbed by the same redactor** before they are
  stored or delivered (`_assistant_content_for_storage()`; FIX-MASK-01,
  2026-12-23). A status word right after a secret-like name (a `--apikey:`
  flag, a `*_TOKEN` key) reaches Claude as `***`. Ask for each status on its
  own line in the form `step N: pass`, never as the value of a secret-like
  name. Read a `***` in a reply as possibly Hermes's own word, masked, not
  proof that the tool output was masked (operator accepted this as designed).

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

About ten lines at most, and one problem per round. Every extra problem,
file, goal clause or check adds reads that each later model call re-reads,
and gives Hermes more to re-verify: that is how rounds cycle (operator,
2026-12-11). Split a fix list into a round per problem. Two problems share
a round only when they sit in the same few lines of one file. Name the
exact path, then the problem with its evidence, then the goal and limits,
the one check that proves it, and what to reply with:

```text
<Round N of M: one-line goal>. Offline only: no push, no PR, no host contact.
File: <exact path>. Copy it to /tmp/<name>.orig first.
Problem: <what is wrong>: <evidence, and why it matters>.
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

- **2026-12-31, card time cap (TEST-RENUMBER-01).** A local-model card that
  wrote a new test harness failed twice at `max_runtime_seconds` 1800. Both
  runs were still reading: about six distinct turns each, with generation gaps
  of 464 to 1060 s and no loop. Rule: give a local-model card 5400, and put a
  harness (setup, stubs, fixtures) on its own card, the tests on the next.
  Read the worker's transcripts for repeats before calling a timeout churn.

- **2026-12-30, PR from Kanban cards (terraform #30).** Three cards chained
  with `--parent`, each with `--skill github-pr` and a `dir:` workspace in
  `~/src/terraform`, made two commits and opened the PR on the first try.
  Rule: for repo work on a card, force-load the skill and name `gh-pr` in the
  card. A child starts only when its parent is `done`, so an earlier card
  must finish with `kanban_complete`.

- **2026-12-29, plain-CT rounds (FIX-LXCADD-01).**
  - "A request no path covers stops before any write" let a dry run go
    through the whole preflight, hand-write a `pct create` and offer to run
    it. Rule: a stop goal says what the reply ends with, not only what must
    not be written: "no preflight, no command, no offer".
  - A file a few bytes under its limit made each fix trim other text, once
    in a section that had to stay byte-identical, because only the first
    round named it. Rule: name the protected sections in every round on that
    file.
  - A plan step that needed an ad hoc API probe looped on `mask-guard` for
    over 40 minutes. Rule: when a round runs a live check that needs an auth
    header, say "if a write is refused twice, report the check as not done".

- **2026-12-29, router CTs hand-built (FIX-LXCADD-01).** One long session
  compacted 11 times. Hermes had its full `proxmox-lxc-add` skill, decided
  it was only for "app installations", and ran `pct create` by hand. A
  compaction summary then turned "no TUN mapping" into "the user forbade TUN
  and nesting". Its own RCA blamed a pruned skill, which was false.
  - Rule: check Hermes's account of its own session against `state.db` and
    `agent.log`. A compacted copy of a message keeps the original timestamp,
    so a `[SKILL_PRUNED]` row does not show when pruning happened; the log's
    "compression started" lines do.
  - Rule: start a fresh session for each task. Don't let an RCA or a skill
    fix run on in the session that made the mistake.

- **2026-12-27, homelable key rename (TASK-HLKEY-01).** Two lessons.
  - Round 1's grep for the old variable's full name missed the skill's
    probe script, which picked the key by its prefix (`HOMELABLE`). The
    rename would have left the probe failing with no key. Rule: before a
    rename round, grep the skill's scripts for every fragment of the old
    name (prefix, suffix), not only the full name.
  - The sync round gave the usage line as
    `~/.hermes/scripts/skills_github_sync.py ...`. The file is mode 664, so
    it failed with exit 126 and published nothing. Hermes stopped as told.
    Rule: write it as `python3 ~/.hermes/scripts/skills_github_sync.py`.
    The same run also published another session's unsynced
    `technitium-dns` group (`aa5a398`), so review every group it commits.

- **2026-12-26, Uptime Kuma monitor export (LOG-KUMA-01 round 1).** The
  prompt said "from Kuma's own data" without naming a path. Hermes chose
  Kuma's socket.io login with an API key from its environment. It spent 33
  calls fighting redaction: env reads into credential-shaped names were
  masked on disk, even through heredocs. The login then failed
  (`authInvalidToken`), because Kuma's API keys work only for its
  `/metrics` endpoint. The operator stopped the round. Rule: when the
  obvious API is awkward or needs a credential, name the data path in
  the prompt (an endpoint, a file, a `pct exec` read). Say which
  credential it uses, or that it needs none. A round that has to find a
  login invites a redaction fight.
  - The override round, sent with `--continue`, came back as "Context
    compression is already running ... retry", yet the session went on
    working. It read PVE's Perl source, wrote a script, then stopped
    without running it or replying. A fresh, self-contained round worked
    in one pass: three "step N: pass" lines, checked from the operator's workstation. It
    put the answer under "Known, don't research" (destroy with
    `purge=1` also leaves the pool) and named the client (its proxmox
    plugin). Rule: on a "compression running" reply, don't resend at once.
    Read the session's messages to see whether it is working, and once it
    is idle, send a fresh self-contained round, not `--continue`.

- **2026-12-25, NFS refusal rounds (TASK-NFSCHECK-01).** A six-step prompt
  made the same read-only call after each of three changes. Hermes skipped
  the first of the three, and its reply did not say so. The next round said
  "make all four calls, do not skip a nas_nfs call", and it made them all.
  Rule: when a repeated read is evidence, say that none may be skipped, and
  count the calls in the session's messages.

- **2026-12-25, NAS monitor rounds (FIX-NASWATCH-01).** Round 1 reported
  27/27 proof scenarios passing while five new checks could never fire:
  the code looked up wrong SNMP walk suffixes and Hermes's fake returned
  the same wrong ones. Rule: in a proof prompt, say the fake holds the
  external system's real data (full OIDs) and derives the response the way
  the real client does; then run your own proof built that way.
  - The session that sent round 1 ended without the reply, and a later
    checkpoint recorded "never sent". Rule: before sending a round again,
    look for its `.orig` on the host and its session in `/api/sessions`.

- **2026-12-23, synology-mcp tool reload (TASK-DEPLOY-01).** After an MCP
  server gained tools, the operator's refresh showed them in the
  dashboard, but two rounds still got the old list: the gateway is a
  separate process and reloads only when the server's entry changes.
  Rule: before a round that needs new tools, check over SSH that
  `~/.hermes/logs/agent.log` or `gateway.log` has a new
  `registered N tool(s)` line for the server. Grep both: the line has
  landed in each (FEAT-NASADMIN-01 found it only in `agent.log`, where
  an earlier check had found it only in `gateway.log`). If not, ask the
  operator to turn the server off and on in the dashboard.

- **2026-12-23, synology-mcp refusal tests (TASK-CHANGECHECK-01).**
  - The prompt said to find the project under `/volume1/docker/s3` and
    build it, expecting a refusal. The project had moved to
    `/volume1/containers/s3`, where builds are allowed. Hermes noticed,
    built the live project anyway, and reported the mismatch afterwards.
    Rule: when a step acts on something looked up, write the stop into
    that step: "if the path is not under X, stop and report".
  - After three errors in a row from one MCP server, Hermes's client
    pauses that server for about a minute, across sessions. The fourth
    refusal test never reached the server, and the next round's first
    call failed. Rule: at most two expected refusals per round, last.

- **2026-12-23, gh-pr guard and test rounds (FEAT-PRGUARD-02,
  TEST-PRGUARD-01, FIX-SYNCSUBJ-01).**
  - The guard round named three tests (body file, commit body,
    set-body) but four guard calls, the title included. All tests
    passed; disabling the title call left the suite green, so it shipped
    untested until a follow-up round. Rule: when a round adds a guard,
    the goal names one test per guard call, and you disable each call on
    a local copy (`sed` on one line, run the suite) before accepting it.
  - The history round asked for a test of the merge-base refusal. With
    no common history an earlier read (the three-dot file listing)
    refuses first, so that refusal is unreachable through `push`. Hermes
    asserted the guard that fires and said why in a comment. Rule: a test
    that passes when its named code is disabled may be testing an
    earlier guard; read its assertion before calling it vacuous.
  - Three syncs after the "--msg per group" rule landed in both the
    skill and MEMORY.md still used the default subject. In one session
    Hermes quoted the rule, then ran the sync without --msg. Rule: a
    third copy of a rule Hermes already quotes won't change its
    behavior; only a mechanical check would (the operator declined one).

- **2026-12-23, vaultwarden pinned-bw round (FEAT-VWHERMES-01).** Two
  other sessions were running on Hermes's one model, so every call
  queued. The round (14 calls) and then a 3-call status probe both ran
  past their HTTP timeouts. The edits had landed by the 6-minute mark,
  and the probe's answer was in the session but never reached
  hermes-send.
  - Rule: before sending, check `/api/sessions` for other active
    sessions. If any are running, expect a timeout and pass a longer
    `--timeout`.
  - Rule: after a timeout, once the session goes idle, read its last
    message from `GET /api/sessions/<id>/messages`, one line per
    message. That recovers the lost reply; don't send another probe.
    For a write round, diff the files over SSH against Hermes's own
    `.orig` copies.
  - Another Claude session sent its own round on the same skill
    (`4b24398`), and its goal text added the bare `bw --version` hint
    that the checkpoint review then flagged. Rule: before sending,
    check `/api/sessions` previews for another session on the same
    file, and read its prompt from the messages endpoint. Then build on
    its result, not on a stale snapshot.
  - The checkpoint fix rounds wrote example commands that broke the
    rule they were adding. Round B's confirm step was a bare
    `get item`, which prints every secret. Round C piped
    `create`/`edit item` output unfiltered, used an unset `$TMPDIR`,
    and filtered with a `jq` expression that fails on items with no
    custom fields. Rule: check every command a round writes against
    the rule it adds and the host it runs on. For example, check
    whether `TMPDIR` is set in the gateway's environment.

- **2026-12-23, token-permission corrections (FIX-PVETOKEN-01).** Two
  checkpoints failed on evidence Claude had put in the prompt, not on
  Hermes's work. Hermes wrote exactly what it was given both times.
  - Claude grepped a `permissions => { check => ... }` hit near the
    snapshot endpoints and sent it as the list privilege. That check
    belongs to `get_snapshot_config`; `snapshot_list` checks VM.Audit
    only.
  - Claude also sent create's `check` line but not the endpoint's
    `description` and body checks. Those add Datastore.AllocateSpace,
    SDN.Use, VM.Config.* per parameter, and VM.PowerMgmt on start.
  - Rule: before relaying a privilege, tie each check to its endpoint by
    `name =>` and `path =>`. Read the whole `permissions` block, its
    `description`, and the code's extra checks
    (`check_vm_modify_config_perm`, `check_vm_perm`).
  - Rule: a "this text was meant as an addition" fix needs the full list
    in the goal. Round A replaced one privilege it should have kept.

- **2026-12-22, proxmox-vm-snapshot/-rollback build (TASK-VMSNAP-01).**
  The first send came back in 18 seconds as "Operation interrupted:
  waiting for model response", `finish=cancelled`, 0 tokens, and its
  session showed 0 API calls. The gateway had not restarted. The cause
  was the wrong model loaded in LM Studio (Glimmer, not Qwen4). Rule: on
  that signature, ask the operator which model is loaded. Don't probe
  Hermes, since nothing ran. Resend with one byte changed once they fix
  it.
  - The rename round's reply ended with a "File-mutation verifier: 1
    file edit(s) FAILED" warning and raw tool-call markup. The files on
    disk were complete and correct: the failed call was a stray one made
    after the work was done. Rule: on that warning, diff the files
    against your own snapshot before you send anything. Don't redo the
    round on the warning alone.
  - Both skills said the token's PVEVMAdmin role covers VM.Snapshot,
    "verified via pveum role list". Claude checked that the role holds
    the privilege, but not that the token holds the role. The first real
    snapshot then got a 403: `api@pam!hermes` held Hermes, Terraform and
    PVEAuditor, and no PVEVMAdmin. Rule: check a permission claim with
    `pveum user token permissions <user> <token> --path <path>`, not with
    the role's contents.

- **2026-12-20, SOUL.md A/B replays (TASK-SOULEVAL-01).**
  - The new-SOUL run of a case reused the control's exact prompt and
    landed in the control's session (`api-8228f6779411ec9a`, api calls
    55 to 83). `_derive_chat_session_id` in the gateway's `api_server.py`
    hashes the client's system prompt plus the first user message, and
    hermes-send sends no system prompt. The reused session kept the
    system prompt stored at its start, so the "new SOUL" run ran under
    the old one. Rule: never resend a prompt byte for byte when you want
    a fresh run; change one byte (a trailing newline). After sending,
    check that `/api/sessions` shows a new id.
  - The replays copied the finished answer from the live skill and from
    old `/tmp` round directories: "leave your skill's own files alone"
    stops edits, not reads. Rule: a replay of finished work needs those
    sources out of reach, or both arms share the leak.
  - A 284-line reply's diff was retyped by the model, not pasted, and
    showed a missing `]` the file did not have. Rule: review the file,
    never a reply's diff.
  - Wall time on gardevoir is mostly generation (28 of 29 minutes in one
    run), so it tracks tokens on an idle box; when the box is shared,
    compare tokens (Prometheus lmstudio-exporter), not minutes.

- **2026-12-16, gh-pr set-body (FEAT-PRBODY-01).**
  - Round 3 had to delete a skill line holding a credential-shaped
    assignment. The prompt named the limit without quoting the line:
    "redaction masks it in your reads and in any edit's search text, so
    remove it by line number, not by matching its text". The line went
    cleanly, with no `***` left on disk. Hermes's own diff showed the
    deleted line masked; only Claude's SSH snapshot showed the real bytes.
    Rule: to remove credential-shaped text, ask for removal by line number.
  - Round 3's first pass kept "report the body update as pending" as an
    unconditional step for unattended sessions, which would have stopped
    them from ever running the new command. Rule: when a skill change adds
    the path for a case that used to end in "report as pending", check
    that the old fallback now reads as conditional.
  - Every sync run carried a `github-access` lessons edit nobody asked for
    (`8c926d3`, `8e91984`): Hermes records what a session taught it after
    the session. Rule: diff every group in a sync's output, not only the
    one the round named.

- **2026-12-16, subagent-run rounds and syncs (FIX-TESTENV-01,
  FIX-PGSTATHID-01).**
  - A prompt line "offline only: no push, no PR, no GitHub contact" made
    Hermes skip its end-of-task sync, so the finished suite stayed
    unpublished (dry-run showed one pending file). Rule: keep that line out
    of rounds whose result should be published, and don't mention syncing.
    If a dry-run still lists pending files after the last round, send the
    short sync round (usage line, "only that, no other flag", one run,
    Conventional Commit message); it worked twice.
  - In a four-round task the sync fired after round 3 and carried "round 3"
    in its commit subject, and its subject ran past 72 characters. Rule: put
    "keep round numbers out of it" in the sync round's prompt; after a
    multi-round task, expect a sync after any round and check each commit's
    files.
  - Hermes's own "mutation probe" claim (round 1 of FIX-TESTENV-01) changed
    the suite's own literal list, which proves nothing about derivation. Rule:
    rerun a guard test's mutation on a copy yourself, mutating the code under
    test, before accepting "verified by mutation".
  - A report's "hidden" count was wrong for weeks because nobody read the
    raw rows. One read-only probe (a raw listing, one line per backend)
    settled what an audit of the grant could not. Rule: when a status
    claim looks suspicious, ask for the raw rows, not a summary.

- **2026-12-15, postgres round 1 and a CT reboot (FEAT-PGSKILL-01).**
  - Round 1 timed out at 1500 s and kept working until a gateway restart at
    18:55 EST killed it, with no reply. Its session still showed in
    `/api/sessions` with `ended_at` empty and a frozen `last_active`.
  - Then the CT rebooted. Caddy lost a boot race for its LAN bind (fixed in
    the caddy role as FIX-CADDYBOOT-01), and port 8642 refused connections.
    That looked like "Hermes not answering". An idle watch built on
    `until curl ...` looped on the refused connection instead of failing.
  - Rule: before judging a round idle or dead, compare its `last_active`
    with the gateway's start time (`systemctl --user show hermes-gateway -p
    ActiveEnterTimestamp` over SSH). A round whose last activity comes
    before the restart is dead: review its files, don't wait for it. Make
    any watch loop exit on a curl failure.
  - Rule: a deploy that touches Hermes restarts the gateway. After a
    reported deploy, check over SSH that the files changed (hash or mtime),
    not only that /health answers. On 12-15 a "deployed" run left both the
    new caddy drop-in and the new redact-check off the host.
  - Round 3a, split at an operator confirmation, said "this round stops at
    the confirmation". Hermes built that stop into the skill: the remove
    script always exited 2, had no path for after a yes, and printed "round
    3a" in its output. Rule: in a split round, say where the round's
    *check* stops ("run it up to its confirmation"), and say that the
    skill's behavior covers the whole task. Keep round numbers out of
    anything the skill keeps.
  - Round 4 hit a permission it couldn't explain: `pg_monitor` was granted
    but other sessions stayed hidden. Hermes researched it and probed for
    24 calls until the model fell into a reasoning loop, and the gateway
    cut the stream ("runaway repetition"). Claude settled it with one
    three-query probe: the grant had inherit_option=false. Rule: when a
    round stalls on an unexplained external condition, diagnose it with a
    small read-only probe yourself. Then put the cause in the next prompt as
    "Known, don't investigate", with what Hermes must not do about it (here,
    SET ROLE).
  - Every round of FEAT-PGSKILL-01 that ended its turn added notes to
    SKILL.md, and two of them were wrong. A cut-off round's guidance said
    "never use the password variable, write a .pgpass" (contradicting the
    working scripts and the never-in-files limit), and 4b claimed an
    earlier round had left `***` on disk. Rule: after every round, diff
    SKILL.md against a snapshot you took yourself, and read its
    pitfall/lesson bullets against the scripts.

- **2026-12-14, prompted sync rule (TEST-GHPRISO-01,
  REFACTOR-ALLOWLIST-01).** Hermes's memory now says a task that changed
  skills ends by running `skills_github_sync.py`. A one-round task synced
  without being asked (`8b0f0e9e`). In a two-round task, round 1 ("Round 1
  of 2") never ran the sync. Round 2 synced both rounds' changes at once,
  one Conventional commit per group (`f33b3b1b`, `1c497690`). Rule: don't
  put the sync in a round's prompt. After a multi-round task, look for the
  commits only once its last round is done. A round with no commit is not
  a failure.
- **2026-12-14, scoped skills syncs (`skills_github_sync.py`).** A sync
  round said "run it with --dry-run" and gated the real run on a dry-run
  list and a `hermes-redact-check`. Hermes probed the script with `--help`
  first. The script checks only for `--dry-run` and ignores other flags, so
  the probe was a real sync: it published commit `56e594d` with the default
  message, ahead of the gate. The content happened to be right, and Hermes
  reported the slip instead of trying to fix it. Rule: for a script with
  side effects, give its full usage line in the prompt and say "run it with
  no other flags, not even --help". Treat any gate that runs after Hermes's
  first call of such a script as advisory, and verify the published result
  yourself.
- **2026-12-14, PVE fix rounds 1-6.** Asked to make "one place own" a rule,
  round 1 fixed the value but left two owners (one bullet claimed the rule
  while naming another skill as authoritative) and kept restating it. A
  one-problem follow-up (1b) settled it. Rule: when the goal is a single
  owner, name the owner in the goal. Round 3 timed out at 1500 s and
  finished on its own: review the files once `/api/sessions` shows it idle.

- **2026-12-12, memory rounds and FEAT-APISKILL-01.**
  - A memory round timed out while Hermes's memory was full (2,169 of
    2,200 characters, `memory.memory_char_limit`). Claude sent the next
    round while the session list still showed the old one active. That
    session kept going and wrote memory alongside the new round. To make
    room it moved the notification standard to fact_store and shortened the
    Skills-first rule. Claude called that damage and had it restored. The
    operator agreed with Hermes's reasons, so a revert round followed.
    - Rule: after a timeout, wait until `/api/sessions` shows the round
      idle before sending anything.
    - Rule: report an unasked change together with Hermes's reasons, and
      let the operator choose.
  - `ssh hermes@hermes.oz.local` works (root does not). A read-only check
    of files, memory or config over SSH costs one command, not a round, and
    Claude's reads aren't masked.
  - Before trimming skills to a shared skill, sweep every file of each
    skill, references included. Round 3a named only two of proxmox-cluster's
    files and missed a third.

- **2026-12-12, LXC replication (FEAT-LXCREPL-01 rounds 3, 3b).** The
  session (`api-14e213dae7a00c80`) can be read one line per message from
  the gateway's `GET /api/sessions/<id>/messages`, with no SSH. It showed
  two things. First, finding how to call the PVE API took 65 of 93 tool
  calls, about half of each round's working time. A skill reference pointed
  to the old credential location and to execute_code, which the unattended
  api_server platform blocks. Round 3 found the credentials but didn't
  record where, so round 3b searched again. Second, after a 403 Hermes
  wrote "the token lacks VM.Replicate" into two skills as a fact, and the
  operator's grant made that false the same day. Rule: after any round
  that fails on an external condition, check what it wrote into its skills
  and have the next round correct it. When a round spends its start
  finding how to reach a system, fix the access path (a role helper or
  the skill reference) before the next live round.

- **2026-12-12, FIX-GHSKILL-01 rounds 5b-8h.** With one problem per
  round, 25 rounds each took 4-26 model calls, most under 20 minutes,
  against 37-62 minutes for the packed rounds before. Most reviews found
  a new gap; each became its own small round instead of a rework.
  Round 6b was Claude's false finding: `sed -n '52,58p;132,148p' | cat -n`
  numbered the two ranges as one run, so line 58 seemed to end
  mid-sentence. Hermes checked the file and changed nothing, which was
  right. Rule: number ranges by file line (`grep -n`, or `sed -n` with
  `=`, or one range per call) before reporting a cut-off. Also: check
  every gh form against the CLI's own help or source before relaying it
  (gh 2.46's help showed `repo create --source/--push` and `pr create`
  without `--head` run git).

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
  - Trial 3 (session `api-520d2e187e09ae39`, under that wording) typed no
    `***` and wrote the right values. But `--against` flagged the two lines
    it wrote (exit 1), and it did not stop. It read the checker's source,
    called the findings "name-based heuristics, not damage" and reported
    success. Those lines still read as `***` to Hermes, so the next edit can
    repeat the damage. Rule: Hermes overrides a guardrail's stop rule when it
    can read the guardrail and the task seems to require otherwise. Make
    every exit-1 path say what to do when the fix conflicts with the task,
    and treat "verified" in a reply as a claim: rerun the check yourself.
    Then the background review (`agent/background_review.py`, run after a
    long session) wrote that exception into the trial skill as a rule.
    Rule: a skill a session loads can be rewritten by the review after
    it; hash it after every round, and keep guardrail rules in a helper's
    `--rules`, not in a skill.
  - Trial 4 (session `api-caf2a78d54ea3a6c`, after the checker said a
    finding is never yours to dismiss) did not dismiss: its reasoning
    reached "out of scope, stop and report" early. It then spent 2.5
    hours and 26 API calls on masking experiments (printf, heredoc and
    Python probes), and left the copy failing `bash -n`. The prompt said
    "if you can't make progress within 10 minutes, stop and report"; it
    ignored that too. The operator shut the gateway down. Live input
    masking of `GH_AUTH_METHOD="app"` is inconsistent: trial 3's write
    survived, trial 4's same text did not. Rule: never set Hermes a
    repair that redaction may make impossible. Neither a stop rule nor
    a time cap in the prompt ends its search for a way round. Remove
    the credential-shaped name instead (a rename).
  - FIX-GHSKILL-01 round 3b (session `api-9c4bad9bcf34ef23`) did the
    rename, and the files came out clean. But both writes of
    `GH_PREFLIGHT=app` came back as `***`, although a standalone
    `agent.redact` probe passed that text unmasked. Hermes ignored the
    prompt's "masked twice, stop" and wrote the value with chr()
    assembly, which the operator had ruled out. Rule: an `agent.redact`
    probe doesn't predict live masking, and an unquoted `NAME=value`
    may be masked whatever the name. Put "no chr() or other encoding"
    in every prompt that writes such text, and review the session's
    calls, not just the files.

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
