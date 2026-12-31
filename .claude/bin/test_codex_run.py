"""Tests for codex-run, run as a real process against a fake `codex`.

Run: python3 -B -m unittest discover -s .claude/bin -p 'test_codex_run.py'
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

BIN = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(BIN, "codex-run")

# Records its argv and stdin, writes the -o file, prints a header and exits
# as the environment says.
FAKE_CODEX = r"""#!/usr/bin/env python3
import json, os, sys
calls = os.environ["FAKE_CALLS"]
stdin = sys.stdin.read()
with open(calls, "w") as fh:
    json.dump({"argv": sys.argv[1:], "stdin": stdin}, fh)
args = sys.argv[1:]
if "-o" in args and os.environ.get("FAKE_LAST") is not None:
    with open(args[args.index("-o") + 1], "w") as fh:
        fh.write(os.environ["FAKE_LAST"])
print("session id: 0199aaaa-bbbb-cccc-dddd-eeeeffff0000")
if os.environ.get("FAKE_ERROR"):
    print(os.environ["FAKE_ERROR"])
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
"""


class CodexRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.job = os.path.join(root, "job")
        os.mkdir(self.job)
        self.fakebin = os.path.join(root, "fakebin")
        os.mkdir(self.fakebin)
        fake = os.path.join(self.fakebin, "codex")
        with open(fake, "w") as fh:
            fh.write(FAKE_CODEX)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        self.calls = os.path.join(root, "calls.json")
        self.prompt = os.path.join(root, "prompt.txt")
        with open(self.prompt, "w") as fh:
            fh.write("Review it; don't 'quote' me.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_codex(self, *argv, last="Review complete.\n", exit_code=0, error=None,
                  path=None):
        env = dict(os.environ, FAKE_CALLS=self.calls, FAKE_EXIT=str(exit_code),
                   PATH=path if path is not None else
                   self.fakebin + os.pathsep + os.environ["PATH"])
        env.pop("FAKE_LAST", None)
        if last is not None:
            env["FAKE_LAST"] = last
        if error:
            env["FAKE_ERROR"] = error
        proc = subprocess.run([RUN, *(argv or (self.job, self.prompt))], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=30)
        return proc.returncode, proc.stdout

    def call(self):
        with open(self.calls) as fh:
            return json.load(fh)

    # --- the launch -----------------------------------------------------------

    def test_prompt_goes_on_stdin_not_argv(self):
        # The prompt is never shell-quoted: it reaches Codex as stdin, `-`.
        # Fails if the prompt file stops being wired to Codex's stdin.
        self.run_codex()
        call = self.call()
        self.assertEqual(call["stdin"], "Review it; don't 'quote' me.\n")
        self.assertEqual(call["argv"], ["exec", "-s", "workspace-write", "-o",
                                        os.path.join(self.job, "codex-last.txt"), "-"])

    def test_resume_names_the_session_and_sets_sandbox_through_config(self):
        self.run_codex(self.job, self.prompt, "--resume", "0199-session")
        self.assertEqual(self.call()["argv"], [
            "exec", "resume", "-c", 'sandbox_mode="workspace-write"', "-o",
            os.path.join(self.job, "codex-last.txt"), "0199-session", "-"])

    def test_model_is_passed_on_a_new_run_and_a_resume(self):
        # A caller that names a model must get it on every round: without -m
        # Codex takes the one in its config.
        self.run_codex(self.job, self.prompt, "--model", "gpt-x-sol")
        self.assertEqual(self.call()["argv"], [
            "exec", "-s", "workspace-write", "-m", "gpt-x-sol", "-o",
            os.path.join(self.job, "codex-last.txt"), "-"])
        other = os.path.join(self.tmp.name, "job2")
        os.mkdir(other)
        self.run_codex(other, self.prompt, "--resume", "0199-session",
                       "--model", "gpt-x-sol")
        self.assertEqual(self.call()["argv"], [
            "exec", "resume", "-c", 'sandbox_mode="workspace-write"', "-m",
            "gpt-x-sol", "-o", os.path.join(other, "codex-last.txt"),
            "0199-session", "-"])

    # --- the report -----------------------------------------------------------

    def test_ok_run_prints_status_session_and_last_message(self):
        code, out = self.run_codex()
        self.assertEqual(code, 0)
        self.assertIn("status: ok", out)
        self.assertIn("session: 0199aaaa-bbbb-cccc-dddd-eeeeffff0000", out)
        self.assertTrue(out.rstrip().endswith("--- last message ---\nReview complete."))
        with open(os.path.join(self.job, "codex-exit.txt")) as fh:
            self.assertEqual(fh.read(), "0\n")

    def test_quota_error_is_unavailable(self):
        code, out = self.run_codex(
            last="", exit_code=1,
            error="ERROR: Quota exceeded. Check your plan and billing details.")
        self.assertEqual(code, 2)
        self.assertIn("status: unavailable: ERROR: Quota exceeded.", out)

    def test_other_error_is_failed_and_its_line_is_shown(self):
        code, out = self.run_codex(last=None, exit_code=1,
                                   error="ERROR: stream disconnected")
        self.assertEqual(code, 1)
        self.assertIn("status: failed:", out)
        self.assertIn("\nERROR: stream disconnected\n", out)
        self.assertIn("--- last message ---\n(none)", out)

    def test_codex_missing_from_path_is_failed(self):
        # python3 (for codex-run's own shebang) and the system dirs, no codex.
        nocodex = os.path.join(self.tmp.name, "nocodex")
        os.mkdir(nocodex)
        os.symlink(sys.executable, os.path.join(nocodex, "python3"))
        code, out = self.run_codex(path=os.pathsep.join((nocodex, "/usr/bin", "/bin")))
        self.assertEqual(code, 1)
        self.assertIn("status: failed: codex exited 127", out)

    # --- refusals: Codex never starts ---------------------------------------

    def test_reused_job_directory_is_refused(self):
        # Old evidence would be read as this run's. Fails if the fresh-job
        # check is dropped (the fake would then record a call).
        with open(os.path.join(self.job, "codex-out.txt"), "w") as fh:
            fh.write("old run\n")
        code, out = self.run_codex()
        self.assertEqual(code, 1)
        self.assertIn("is not fresh: codex-out.txt", out)
        self.assertFalse(os.path.exists(self.calls))

    def test_missing_prompt_file_is_refused(self):
        code, out = self.run_codex(self.job, os.path.join(self.job, "nope.txt"))
        self.assertEqual(code, 1)
        self.assertIn("prompt file", out)
        self.assertFalse(os.path.exists(self.calls))

    def test_missing_job_directory_is_refused(self):
        code, _ = self.run_codex(os.path.join(self.job, "nope"), self.prompt)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.calls))

    def test_bad_arguments_are_usage_errors(self):
        for argv in ((self.job,), (self.job, self.prompt, "--resume"),
                     (self.job, self.prompt, "--last", "x"),
                     (self.job, self.prompt, "--model"),
                     (self.job, self.prompt, "--model", ""),
                     (self.job, self.prompt, "--model", "a", "--model", "b")):
            with self.subTest(argv=argv):
                code, out = self.run_codex(*argv)
                self.assertEqual(code, 64)
                self.assertIn("usage:", out)
        self.assertFalse(os.path.exists(self.calls))


if __name__ == "__main__":
    unittest.main()
