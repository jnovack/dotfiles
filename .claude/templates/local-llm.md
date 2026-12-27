---
id: local-llm
scope: global
order: 37
---

## Local LLM pre-reader

When `ask-local` is on `PATH`, use it to pre-read large text you only need
one answer from, such as a long log or test output, instead of reading it
all into context. It sends the text to a local model and prints a short
answer citing `path:N` lines.

```sh
ask-local "Why did the run stop?" build.log
go test ./... 2>&1 | tail -n 2000 | ask-local "Which tests failed, and why?"
```

- Ask "why", "where" or "what happened". Don't ask it to list every match:
  it misses and invents items, so use `grep` for that.
- Read the cited lines before relying on or repeating an answer, and read
  any file you will edit yourself.
- Keep input under about 8K tokens (`tail -n 2000`): larger input takes
  minutes. Exit `2` means too large, so trim it. Exit `1` means the model
  is unreachable, so read the input yourself.
- For a YouTube video, `yt-transcript URL` (when on `PATH`) prints its
  transcript as timestamped lines. Send only the part that holds the
  answer (`tail -n 12` for who won): on a whole hour it answered wrong.
- The input leaves this machine for the model host. Never send secrets.
- `ask-local` is only for pre-reading. For a general question, draft or
  second opinion from a local model, use the `openwebui` skill. For work on
  the infrastructure (VMs, DNS, networking), use the `hermes` skill.
