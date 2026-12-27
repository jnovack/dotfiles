---
name: openwebui
description: Ask a local LLM a general question through Open WebUI with `openwebui-ask` — drafting, rewording, summarizing, brainstorming, classifying or extracting from text, or a second opinion — picking the best loaded model (almost always Qwen4). Use whenever the operator wants a local model for something that does not touch their infrastructure, for example "ask the local model", "ask Open WebUI", "use qwen", "have a local LLM draft/summarize/check this", "what does the local model think". Not for work on VMs, CTs, DNS, networking or other hosts and services (that is the hermes skill), and not for pre-reading one long log for one answer (that is `ask-local`).
---

# Open WebUI

Open WebUI (`https://openwebui.oz.local`, CT 3048) is the operator's front
end to the local models in LM Studio. `openwebui-ask` sends it one prompt
and prints only the answer, so Claude reads a short reply and nothing else.

## Which local tool

| Need | Use |
| --- | --- |
| Something that changes or inspects the operator's environment: VMs, CTs, DNS, networking, storage, the hosts and services on them, Hermes's own skills | the **hermes** skill |
| A general question, draft, rewrite, summary or second opinion from a local model | **this skill** (`openwebui-ask`) |
| One answer out of a long log or test output, with `path:N` citations | `ask-local` (see the global CLAUDE.md) |

Hermes is an agent with tools on the network. Open WebUI is a model with no
tools: it can only read what you send it and write text back. Don't send it
infrastructure work it can't do, and don't open a Hermes session for a
question a model can answer alone.

## Rules

- **Never read the key.** It is in `~/.config/openwebui/api-header`, one line
  `Authorization: Bearer ...`, kept by the operator. Don't `cat`, `grep`,
  `head`, `wc` or open it in any way; `openwebui-ask` passes it to curl by
  file. If it is missing or refused, tell the operator.
- **The prompt leaves this Mac** for the Open WebUI CT and LM Studio. Never
  put secrets, tokens or `.env` contents in a prompt or an attached file.
- **The answer is a claim.** Check facts, code and commands before relying
  on them or repeating them. A local model is weaker than Claude: use it
  where a wrong answer is cheap to spot, or when the operator wants its view.
- **When the operator asked for the local model's answer**, show it verbatim
  in a `text` fence first, then add your own view. When you used it for your
  own purposes, just use the result.
- **One call at a time.** LM Studio's queue length is 1, and Qwen4 is shared
  with Hermes, Cline and anyone using the Open WebUI page. A call waits
  behind whatever is running, and parallel calls only add to the queue
  ahead of the operator's own work.

## Pick the model

Run `openwebui-ask --models` to see what Open WebUI offers and what is
loaded. Use Qwen4 unless there is a reason not to.

| Model | Where | Use it for |
| --- | --- | --- |
| `qwen/qwen4-35b-a3b` (default) | gardevoir, kept loaded, 128K context | Almost everything. Best local model on every eval so far (13/13 on askeval, no invented citations; best on code questions). Thinks before answering, so even a short ask can take a while, and it waits behind Cline or Hermes. |
| `google/gemma-3-4b` | tinkaton (via LM Link), usually loaded, 16K context | Quick, low-stakes work where a wrong answer is cheap: rewording, a short classification, a one-word answer. Answers in under a second when Qwen4 is busy. Weak at reasoning. |
| `openai/gpt-oss-20b` | tinkaton, loaded instead of Gemma at times | A second opinion when `--models` shows it loaded (11/13 on askeval). |
| `gemma-4-31b-it-mlx`, `meta/muse-glimmer-1.5`, the `qwen3.8-27b-...-coder-max-mtp` merge | gardevoir, on disk, not loaded | Only with the operator's OK. Asking for one makes LM Studio load 25-37 GB, which can unload Qwen4 and stall Hermes and Cline. `openwebui-ask` refuses an unloaded model unless you pass `--allow-load`. |
| `text-embedding-*` | either | Embeddings for Open WebUI's document search; not chat models. |

## Ask

```sh
S=~/.claude/skills/openwebui/scripts
$S/openwebui-ask prompt.txt                       # prompt from a file
$S/openwebui-ask prompt.txt notes.md draft.md     # files go ahead of the prompt
printf 'Suggest three names for a backup job.\n' | $S/openwebui-ask -
$S/openwebui-ask --model google/gemma-3-4b prompt.txt
$S/openwebui-ask --models
```

- **Every call is a fresh conversation.** The model sees only this prompt
  and its files; send any context it needs again.
- **Write one task per prompt** and say the shape of the reply you want
  ("three bullets", "the rewritten paragraph only", "yes or no, then one
  line why"). The default system prompt asks for a brief answer;
  `--system ''` sends none, and `--system TEXT` replaces it.
- **Keep input small.** It is checked against the loaded context, but long
  prompts are slow and push other users' requests back. For one answer out
  of a big log, use `ask-local`.
- Qwen4's hidden reasoning counts against `--max-tokens` (default 8192).
  "used all N reply tokens" means raise it; `[cut off at --max-tokens N]`
  at the end of an answer means the same.
- `--temperature` is unset by default (the model's own). Pass `0` for
  extraction or classification you want repeatable.
- Allow for the queue: run it in the foreground with a timeout of at least
  `--timeout` (600 s by default), or in the background for a long prompt.

The answer goes to stdout. One line goes to stderr:
`openwebui-ask: MODEL: N prompt + M reply tokens (R reasoning), S s, finish=X`.

| Exit | Meaning | Do |
| --- | --- | --- |
| 0 | Answered | Check it, then use it |
| 1 | Request failed: unreachable, timed out, HTTP error, key refused, empty answer | Read the message. A refused key means tell the operator. On a timeout, Qwen4 is likely busy: wait, or use Gemma if a weaker answer will do |
| 2 | Bad input: no prompt, missing or binary file, missing header file, model not loaded, prompt over the loaded context | Fix the call. For an unloaded model, use a loaded one or ask the operator |

Is it up? `curl -sS --max-time 15 -o /dev/null -w '%{http_code}\n' https://openwebui.oz.local/health`.

## Lessons

Newest first. Add a dated line when a call teaches something new about the
models or the service (a failure mode, a prompt shape that worked, a model
that does well or badly at a kind of task), with the evidence. Fix or delete
a lesson that turns out wrong.

- **2026-12-26, first live calls.** A one-word Qwen4 ask took 44 s while
  Gemma on tinkaton answered the same kind of ask in 0.4 s. Hermes was idle;
  Cline was using Qwen4, and LM Studio's queue length is 1. Rule: expect a
  Qwen4 call to wait behind other users, and use Gemma when speed matters
  more than quality.
