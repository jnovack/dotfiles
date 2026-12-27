"""Offline tests for openwebui-ask. A fake fetch stands in for curl.

Run: python3 -m unittest discover -s .claude/skills/openwebui/scripts -p 'test_*.py'
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

SCRIPT = Path(__file__).with_name("openwebui-ask")
_loader = importlib.machinery.SourceFileLoader("openwebui_ask", str(SCRIPT))
_spec = importlib.util.spec_from_loader("openwebui_ask", _loader)
owa = importlib.util.module_from_spec(_spec)
_loader.exec_module(owa)

QWEN = owa.DEFAULT_MODEL


def lmstudio_listing(**loaded):
    """LM Studio /api/v1/models body; loaded maps key -> context (None: not loaded)."""
    models = []
    for key, ctx in loaded.items():
        instances = [{"config": {"context_length": ctx}}] if ctx else []
        models.append({"key": key.replace("__", "/"), "loaded_instances": instances})
    return json.dumps({"models": models})


def completion(content, finish="stop", reasoning=19):
    return json.dumps({
        "choices": [{"message": {"content": content,
                                 "reasoning_content": "hidden thoughts"},
                     "finish_reason": finish}],
        "usage": {"prompt_tokens": 29, "completion_tokens": 22,
                  "completion_tokens_details": {"reasoning_tokens": reasoning}},
    })


class FakeFetch:
    """Answers by URL suffix; records each call. A value that is an
    Exception is raised instead of returned."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, url, timeout, header_file=None, body=None):
        self.calls.append({"url": url, "header_file": header_file,
                           "body": json.loads(body) if body else None})
        for suffix, result in self.routes.items():
            if url.endswith(suffix):
                if isinstance(result, Exception):
                    raise result
                return result
        raise AssertionError(f"unexpected URL {url}")

    def chat_calls(self):
        return [c for c in self.calls if c["url"].endswith("/api/chat/completions")]


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.header = self.tmp / "api-header"
        self.header.write_text("Authorization: Bearer not-a-real-key\n")
        self.prompt = self.tmp / "prompt.txt"
        self.prompt.write_text("Reword this sentence.\n")
        old = owa.HEADER_FILE
        owa.HEADER_FILE = str(self.header)
        self.addCleanup(setattr, owa, "HEADER_FILE", old)

    def fetch(self, chat=None, listing=None):
        return FakeFetch({
            "/api/v1/models": listing if listing is not None
            else (200, lmstudio_listing(**{"qwen__qwen4-35b-a3b": 131072,
                                           "google__gemma-3-4b": 16384,
                                           "meta__muse-glimmer-1.5": None})),
            "/api/chat/completions": chat if chat is not None
            else (200, completion("<think>hmm</think>Reworded.")),
            "/api/models": (200, json.dumps({"data": [
                {"id": QWEN}, {"id": "google/gemma-3-4b"},
                {"id": "meta/muse-glimmer-1.5"}]})),
        })

    def run_main(self, *args, fetch=None, stdin=None):
        fetch = fetch or self.fetch()
        out, err = io.StringIO(), io.StringIO()
        with unittest.mock.patch("sys.stdout", out), unittest.mock.patch("sys.stderr", err):
            code = owa.main([str(a) for a in args], stdin=stdin, fetch=fetch)
        return code, out.getvalue(), err.getvalue(), fetch

    def test_prints_answer_without_reasoning_and_usage_on_stderr(self):
        code, out, err, _ = self.run_main(self.prompt)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), "Reworded.")
        self.assertNotIn("hidden thoughts", out + err)
        self.assertIn("29 prompt + 22 reply tokens (19 reasoning)", err)
        self.assertIn("finish=stop", err)

    def test_sends_default_model_brief_system_and_files_before_prompt(self):
        ctx = self.tmp / "notes.md"
        ctx.write_text("some context\n")
        code, _, err, fetch = self.run_main(self.prompt, ctx)
        self.assertEqual(code, 0, err)
        body = fetch.chat_calls()[0]["body"]
        self.assertEqual(body["model"], QWEN)
        self.assertIs(body["stream"], False)
        self.assertNotIn("temperature", body, "default leaves the model's own")
        self.assertEqual(body["messages"][0]["role"], "system")
        user = body["messages"][1]["content"]
        self.assertTrue(user.startswith(f"--- {ctx} ---\nsome context"))
        self.assertTrue(user.endswith("Reword this sentence."))

    def test_empty_system_sends_no_system_message(self):
        _, _, _, fetch = self.run_main("--system", "", self.prompt)
        roles = [m["role"] for m in fetch.chat_calls()[0]["body"]["messages"]]
        self.assertEqual(roles, ["user"])

    def test_prompt_from_stdin(self):
        code, _, err, fetch = self.run_main("-", stdin=io.StringIO("From a pipe.\n"))
        self.assertEqual(code, 0, err)
        self.assertIn("From a pipe.", fetch.chat_calls()[0]["body"]["messages"][-1]["content"])

    def test_header_goes_to_curl_by_path_and_key_is_never_printed(self):
        code, out, err, fetch = self.run_main(self.prompt)
        self.assertEqual(code, 0, err)
        self.assertEqual(fetch.chat_calls()[0]["header_file"], str(self.header))
        self.assertNotIn("not-a-real-key", out + err)

    def test_curl_passes_header_as_file_reference(self):
        # Guard for the design choice: the script never opens the header
        # file itself; curl reads it from `-H @path`.
        seen = {}

        def run(cmd, **kwargs):
            seen["cmd"] = cmd
            return subprocess.CompletedProcess(cmd, 0, stdout="{}\n200", stderr="")

        status, text = owa.curl("https://x.invalid/api", 5, header_file="/k/h",
                                body="{}", run=run)
        self.assertEqual((status, text), (200, "{}"))
        self.assertIn("@/k/h", seen["cmd"])
        self.assertNotIn("Authorization", " ".join(seen["cmd"]))

    def test_unloaded_model_is_refused_before_sending(self):
        code, _, err, fetch = self.run_main("--model", "meta/muse-glimmer-1.5", self.prompt)
        self.assertEqual(code, 2)
        self.assertIn("not loaded", err)
        self.assertIn("--allow-load", err)
        self.assertEqual(fetch.chat_calls(), [])

    def test_allow_load_sends_an_unloaded_model(self):
        code, _, err, fetch = self.run_main("--model", "meta/muse-glimmer-1.5",
                                            "--allow-load", self.prompt)
        self.assertEqual(code, 0, err)
        self.assertEqual(fetch.chat_calls()[0]["body"]["model"], "meta/muse-glimmer-1.5")

    def test_probe_failure_allows_only_the_default_model(self):
        down = owa.RequestError("cannot reach")
        code, _, err, _ = self.run_main(self.prompt, fetch=self.fetch(listing=down))
        self.assertEqual(code, 0, err)
        self.assertIn("could not ask LM Studio", err)
        code, _, err, fetch = self.run_main("--model", "google/gemma-3-4b", self.prompt,
                                            fetch=self.fetch(listing=down))
        self.assertEqual(code, 2)
        self.assertEqual(fetch.chat_calls(), [])

    def test_prompt_too_large_for_loaded_context_is_refused(self):
        big = self.tmp / "big.txt"
        big.write_text("x" * 40000)  # at least 10K tokens; gemma is loaded at 16K
        code, _, err, fetch = self.run_main("--model", "google/gemma-3-4b", self.prompt, big)
        self.assertEqual(code, 2)
        self.assertIn("over the loaded context", err)
        self.assertEqual(fetch.chat_calls(), [])

    def test_rejected_key_exits_1_and_says_tell_the_operator(self):
        code, _, err, _ = self.run_main(self.prompt, fetch=self.fetch(chat=(401, "{}")))
        self.assertEqual(code, 1)
        self.assertIn("tell the operator", err)

    def test_http_error_exits_1_with_body(self):
        code, _, err, _ = self.run_main(
            self.prompt, fetch=self.fetch(chat=(500, '{"detail":"boom"}')))
        self.assertEqual(code, 1)
        self.assertIn("boom", err)

    def test_unreachable_exits_1(self):
        down = owa.RequestError("cannot reach https://openwebui.oz.local: timed out")
        code, _, err, _ = self.run_main(self.prompt, fetch=self.fetch(chat=down))
        self.assertEqual(code, 1)
        self.assertIn("timed out", err)

    def test_reasoning_that_eats_the_budget_says_raise_max_tokens(self):
        chat = (200, completion("", finish="length"))
        code, _, err, _ = self.run_main("--max-tokens", "100", self.prompt,
                                        fetch=self.fetch(chat=chat))
        self.assertEqual(code, 1)
        self.assertIn("--max-tokens 200", err)

    def test_cut_off_answer_is_marked(self):
        chat = (200, completion("Partial", finish="length"))
        code, out, _, _ = self.run_main(self.prompt, fetch=self.fetch(chat=chat))
        self.assertEqual(code, 0)
        self.assertIn("[cut off at --max-tokens", out)

    def test_malformed_reply_exits_1(self):
        code, _, err, _ = self.run_main(self.prompt, fetch=self.fetch(chat=(200, "not json")))
        self.assertEqual(code, 1)
        self.assertIn("unexpected reply", err)

    def test_bad_input_exits_2_before_sending(self):
        empty = self.tmp / "empty.txt"
        empty.write_text("  \n")
        binary = self.tmp / "blob.bin"
        binary.write_bytes(b"\0\1\2")
        cases = {
            "no prompt": [],
            "empty prompt": [empty],
            "missing prompt": [self.tmp / "nope.txt"],
            "missing file": [self.prompt, self.tmp / "nope.md"],
            "binary file": [self.prompt, binary],
        }
        for name, args in cases.items():
            with self.subTest(name):
                code, _, _, fetch = self.run_main(*args)
                self.assertEqual(code, 2)
                self.assertEqual(fetch.chat_calls(), [])
        with self.subTest("stdin is a tty"):
            tty = io.StringIO()
            tty.isatty = lambda: True
            code, _, _, _ = self.run_main("-", stdin=tty)
            self.assertEqual(code, 2)

    def test_missing_header_file_exits_2_before_any_request(self):
        owa.HEADER_FILE = str(self.tmp / "no-header")
        code, _, err, fetch = self.run_main(self.prompt)
        self.assertEqual(code, 2)
        self.assertIn("ask the operator", err)
        self.assertEqual(fetch.calls, [])

    def test_models_lists_loaded_state(self):
        code, out, err, _ = self.run_main("--models")
        self.assertEqual(code, 0, err)
        rows = {line.split()[0]: line.split()[1:] for line in out.splitlines()}
        self.assertEqual(rows[QWEN], ["loaded", "131072"])
        self.assertEqual(rows["meta/muse-glimmer-1.5"], ["-"])

    def test_models_without_probe_marks_state_unknown(self):
        code, out, _, _ = self.run_main(
            "--models", fetch=self.fetch(listing=owa.RequestError("down")))
        self.assertEqual(code, 0)
        rows = {line.split()[0]: line.split()[1:] for line in out.splitlines()}
        self.assertEqual(rows[QWEN], ["?"])
        self.assertIn("could not ask LM Studio", out)


class CurlTest(unittest.TestCase):
    def test_timeout_and_failure_raise_request_error(self):
        def run(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 28, stdout="", stderr="slow")
        with self.assertRaisesRegex(owa.RequestError, "timed out after 5 s"):
            owa.curl("https://x.invalid", 5, run=run)

    def test_missing_curl_raises_request_error(self):
        def run(cmd, **kwargs):
            raise FileNotFoundError
        with self.assertRaisesRegex(owa.RequestError, "curl was not found"):
            owa.curl("https://x.invalid", 5, run=run)


class CliTest(unittest.TestCase):
    def test_help_runs_as_an_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), "the script must be executable")
        res = subprocess.run([str(SCRIPT), "--help"], capture_output=True, text=True,
                             check=False)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("--allow-load", res.stdout)


if __name__ == "__main__":
    unittest.main()
