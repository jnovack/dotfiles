"""Offline tests for hermes-send. A stub curl stands in for the gateway.

Run: python3 -m unittest discover -s .claude/skills/hermes/scripts -p 'test_*.py'
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("hermes-send")

# The stub copies the request body it was sent to $STUB_LOG, then acts as
# $STUB_MODE says: "ok" writes $STUB_REPLY to the -o file, "fail" writes a
# partial body and exits 28 (curl's timeout code).
STUB_CURL = r"""#!/usr/bin/env bash
out=""; data=""; header=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -d) data="${2#@}"; shift 2 ;;
    -H) case "$2" in @*) header="${2#@}" ;; esac; shift 2 ;;
    *) shift ;;
  esac
done
cp "$data" "$STUB_LOG"
echo "$header" > "$STUB_LOG.header"
if [ "$STUB_MODE" = fail ]; then printf '{"choi' > "$out"; exit 28; fi
cp "$STUB_REPLY" "$out"
"""


def reply(content, prompt=100, completion=20):
    return {
        "choices": [{"message": {"role": "assistant", "content": content,
                                 "reasoning_content": "secret thoughts"},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": prompt, "completion_tokens": completion,
                  "total_tokens": prompt + completion},
    }


class HermesSendTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        bindir = self.tmp / "bin"
        bindir.mkdir()
        curl = bindir / "curl"
        curl.write_text(STUB_CURL)
        curl.chmod(0o755)
        self.header = self.tmp / "api-header"
        self.header.write_text("Authorization: Bearer not-a-real-key\n")
        self.prompt = self.tmp / "prompt.txt"
        self.prompt.write_text("1. Say hello.\n")
        self.reply_file = self.tmp / "canned.json"
        self.set_reply(reply("hello"))
        self.log = self.tmp / "sent.json"
        self.env = dict(os.environ,
                        PATH=f"{bindir}:{os.environ['PATH']}",
                        HERMES_HEADER_FILE=str(self.header),
                        HERMES_URL="https://example.invalid/v1",
                        STUB_LOG=str(self.log),
                        STUB_REPLY=str(self.reply_file),
                        STUB_MODE="ok")

    def set_reply(self, body):
        self.reply_file.write_text(json.dumps(body))

    def run_send(self, *args, mode="ok"):
        env = dict(self.env, STUB_MODE=mode)
        return subprocess.run([str(SCRIPT), *map(str, args)], env=env,
                              capture_output=True, text=True, check=False)

    def test_prints_content_and_usage_without_reasoning(self):
        job = self.tmp / "r1"
        res = self.run_send(job, self.prompt)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("hello", res.stdout)
        self.assertIn("--- usage: prompt=100 completion=20 total=120 finish=stop",
                      res.stdout)
        self.assertNotIn("secret thoughts", res.stdout)
        self.assertEqual((job / "reply.txt").read_text().strip(), "hello")

    def test_fresh_round_sends_only_the_prompt(self):
        self.run_send(self.tmp / "r1", self.prompt)
        sent = json.loads(self.log.read_text())
        self.assertEqual(sent["model"], "hermes-agent")
        self.assertEqual(sent["messages"],
                         [{"role": "user", "content": "1. Say hello.\n"}])

    def test_key_is_passed_by_file_and_never_printed(self):
        res = self.run_send(self.tmp / "r1", self.prompt)
        self.assertEqual(Path(f"{self.log}.header").read_text().strip(),
                         str(self.header))
        self.assertNotIn("not-a-real-key", res.stdout + res.stderr)

    def test_continue_carries_history(self):
        self.run_send(self.tmp / "r1", self.prompt)
        second = self.tmp / "prompt2.txt"
        second.write_text("2. Now say goodbye.\n")
        self.set_reply(reply("goodbye"))
        res = self.run_send("--continue", self.tmp / "r1", self.tmp / "r2", second)
        self.assertEqual(res.returncode, 0, res.stderr)
        sent = json.loads(self.log.read_text())
        self.assertEqual([m["role"] for m in sent["messages"]],
                         ["user", "assistant", "user"])
        self.assertEqual(sent["messages"][1]["content"].strip(), "hello")
        self.assertEqual(sent["messages"][2]["content"], "2. Now say goodbye.\n")

    def test_refuses_a_job_that_already_has_a_reply(self):
        job = self.tmp / "r1"
        self.run_send(job, self.prompt)
        self.set_reply(reply("overwritten"))
        res = self.run_send(job, self.prompt)
        self.assertEqual(res.returncode, 1)
        self.assertIn("already holds a reply", res.stderr)
        self.assertEqual((job / "reply.txt").read_text().strip(), "hello")

    def test_timeout_exits_2_and_leaves_no_partial_reply(self):
        job = self.tmp / "r1"
        res = self.run_send(job, self.prompt, mode="fail")
        self.assertEqual(res.returncode, 2)
        self.assertIn("status probe", res.stderr)
        self.assertFalse((job / "reply.json").exists())
        # The same JOB can be used again once nothing was received.
        self.assertEqual(self.run_send(job, self.prompt).returncode, 0)

    def test_gateway_error_exits_3_and_shows_the_body(self):
        self.set_reply({"error": {"message": "invalid api key"}})
        res = self.run_send(self.tmp / "r1", self.prompt)
        self.assertEqual(res.returncode, 3)
        self.assertIn("invalid api key", res.stderr)

    def test_missing_usage_prints_placeholders(self):
        body = reply("hi")
        del body["usage"]
        self.set_reply(body)
        res = self.run_send(self.tmp / "r1", self.prompt)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("prompt=? completion=? total=?", res.stdout)

    def test_setup_errors_exit_1_before_sending(self):
        empty = self.tmp / "empty.txt"
        empty.write_text("")
        cases = {
            "empty prompt": [self.tmp / "a", empty],
            "missing prompt": [self.tmp / "b", self.tmp / "nope.txt"],
            "bad timeout": ["--timeout", "10m", self.tmp / "c", self.prompt],
            "continue without reply": ["--continue", self.tmp / "none",
                                       self.tmp / "d", self.prompt],
            "missing args": [self.tmp / "e"],
        }
        for name, args in cases.items():
            with self.subTest(name):
                res = self.run_send(*args)
                self.assertEqual(res.returncode, 1, res.stderr)
        self.env["HERMES_HEADER_FILE"] = str(self.tmp / "no-header")
        res = self.run_send(self.tmp / "f", self.prompt)
        self.assertEqual(res.returncode, 1)
        self.assertIn("header file", res.stderr)
        self.assertFalse(self.log.exists(), "nothing may be sent on a setup error")


if __name__ == "__main__":
    unittest.main()
