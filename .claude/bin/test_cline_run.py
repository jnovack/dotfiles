"""Tests for cline-run, run as a real process in a scratch repo.

The real Cline preflight (`.cline/skills/todo-help/scripts/preflight.py`)
judges the scratch tracker; `cline` and `pgrep` are fakes on PATH.

Run: python3 -B -m unittest discover -s .claude/bin -p 'test_cline_run.py'
"""
import json
import os
import stat
import subprocess
import tempfile
import unittest

BIN = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(BIN, "cline-run")
PREFLIGHT = os.path.normpath(os.path.join(
    BIN, os.pardir, os.pardir, ".cline", "skills", "todo-help", "scripts", "preflight.py"))
MODEL_ID = "lmstudio:qwen/qwen4-35b-a3b"
ID = "FIX-DEMO-01"
HEADER = ("| ID | Priority | Type | Status | Effort | Prerequisite | Summary |\n"
          "| --- | --- | --- | --- | --- | --- | --- |\n")

# FAKE_MODE picks what this Cline run does to the scratch repo and prints.
FAKE_CLINE = r"""#!/usr/bin/env python3
import json, os, re, subprocess, sys
mode = os.environ["FAKE_MODE"]
with open(os.environ["FAKE_CALLS"], "w") as fh:
    json.dump({"argv": sys.argv[1:], "trust": os.environ.get("CLINE_TRUST_WORKSPACE"),
               "model": os.environ.get("CLINE_MODEL_ID"), "cwd": os.getcwd()}, fh)
todo = os.path.join(".local", "TODO.md")
plan = os.path.join(".local", "todos", "FIX-DEMO-01.plan.md")
if mode != "untouched":
    text = open(todo).read().replace("| ready |", "| done |")
    open(todo, "w").write(text)
if mode in ("done", "exit3", "error", "incomplete"):
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    text = open(plan).read().replace(
        "---\n<!--", "baseline: %s\nimplemented_by: %s\n---\n<!--"
        % (head, os.environ["CLINE_MODEL_ID"]), 1)
    open(plan, "w").write(text)
    open("tracked.txt", "a").write("changed\n")
print("plain text Cline mixes into --json")
print(json.dumps({"type": "say", "text": "working"}))
finish = "max_turns" if mode == "incomplete" else "completed"
print(json.dumps({"type": "run_result", "finishReason": finish, "durationMs": 61000,
                  "text": "Implemented FIX-DEMO-01."}))
if mode == "error":
    print(json.dumps({"type": "error", "message": "provider dropped"}))
sys.exit(3 if mode == "exit3" else 0)
"""

FAKE_PGREP = r"""#!/bin/sh
[ "${FAKE_PGREP:-1}" = 0 ] && echo "4242 cline --act -c /repo"
exit "${FAKE_PGREP:-1}"
"""


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    if mode:
        os.chmod(path, os.stat(path).st_mode | mode)


class ClineRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.repo = os.path.join(root, "repo")
        self.jobs = os.path.join(root, "jobs")
        self.calls = os.path.join(root, "calls.json")
        fakebin = os.path.join(root, "fakebin")
        write(os.path.join(fakebin, "cline"), FAKE_CLINE, stat.S_IEXEC)
        write(os.path.join(fakebin, "pgrep"), FAKE_PGREP, stat.S_IEXEC)
        self.path = fakebin + os.pathsep + os.environ["PATH"]
        write(os.path.join(self.repo, "tracked.txt"), "start\n")
        write(os.path.join(self.repo, ".gitignore"), ".local/\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid",
                 "commit", "-qm", "init")
        self.tracker(f"| {ID} | P2 | bug | ready | Light | — | demo |\n")
        write(os.path.join(self.repo, ".local", "todos", f"{ID}.spec.md"), "# spec\n")
        self.plan("local: yes — haiku, one anchored edit")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True,
                       capture_output=True)

    def tracker(self, rows):
        write(os.path.join(self.repo, ".local", "TODO.md"), "# TODO\n\n" + HEADER + rows)

    def plan(self, local):
        write(os.path.join(self.repo, ".local", "todos", f"{ID}.plan.md"),
              f"---\nid: {ID}\nmodel: haiku\n{local}\n---\n<!-- body -->\n")

    def run_cline(self, mode="done", *argv, pgrep="1"):
        env = dict(os.environ, PATH=self.path, FAKE_MODE=mode, FAKE_CALLS=self.calls,
                   FAKE_PGREP=pgrep, CLINE_PREFLIGHT=PREFLIGHT)
        proc = subprocess.run([RUN, *(argv or ("--jobs", self.jobs, ID))], cwd=self.repo,
                              env=env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=60)
        return proc.returncode, proc.stdout

    def call(self):
        with open(self.calls) as fh:
            return json.load(fh)

    # --- the launch -----------------------------------------------------------

    def test_launch_uses_act_mode_auto_approve_and_the_named_model(self):
        # Each flag guards a failure seen without it (see cline-run's comments).
        self.run_cline()
        call = self.call()
        self.assertEqual(call["argv"][:12], [
            "--act", "--auto-approve", "true", "-c", os.path.realpath(self.repo),
            "-P", "lmstudio", "-m", "qwen/qwen4-35b-a3b", "-t", "3600", "--json"])
        self.assertTrue(call["argv"][12].startswith(f"/todo-next {ID} Do not ask"))
        self.assertIn("Do not run git add, git commit or git push", call["argv"][12])
        self.assertEqual((call["trust"], call["model"]), ("1", MODEL_ID))

    # --- done: hand to checkpoint ------------------------------------------

    def test_done_row_with_full_evidence_goes_to_checkpoint(self):
        code, out = self.run_cline()
        self.assertEqual(code, 0, out)
        self.assertIn("cline: exit 0, completed in 61s", out)
        self.assertIn("row: done", out)
        self.assertIn("changed: tracked.txt", out)
        self.assertIn("result: Implemented FIX-DEMO-01.", out)
        self.assertNotIn("gap:", out)
        self.assertTrue(out.rstrip().endswith(f"next: /todo-checkpoint {ID}"))

    def test_job_evidence_is_kept_on_disk(self):
        _, out = self.run_cline()
        job = next(line[5:] for line in out.splitlines() if line.startswith("job: "))
        self.assertTrue(job.startswith(os.path.join(self.jobs, "cline.")))
        with open(os.path.join(job, "cline-exit.txt")) as fh:
            self.assertEqual(fh.read(), "0\n")
        self.assertTrue(os.path.getsize(os.path.join(job, "cline-out.jsonl")))

    def test_done_row_missing_evidence_is_handed_on_with_gaps(self):
        # A done row still goes to checkpoint; the gaps are for it to weigh.
        code, out = self.run_cline("gaps")
        self.assertEqual(code, 0, out)
        self.assertIn("gap: baseline (none) does not resolve", out)
        self.assertIn(f"gap: implemented_by lacks {MODEL_ID}", out)
        self.assertIn("gap: no tree change outside .local/", out)

    # --- failed handoffs ----------------------------------------------------

    def test_failures_are_reported_not_handed_on(self):
        # Exit 0 alone is not completion.
        cases = {
            "untouched": "row is ready, not done",
            "incomplete": "finishReason max_turns",
            "error": "final event is an error",
            "exit3": "cline exited 3",
        }
        for mode, reason in cases.items():
            with self.subTest(mode=mode):
                self.tearDown()  # a fresh scratch repo per case
                self.setUp()
                code, out = self.run_cline(mode)
                self.assertEqual(code, 1, out)
                self.assertIn(reason, out)
                self.assertNotIn("next: /todo-checkpoint", out)

    # --- refusals: Cline never starts ---------------------------------------

    def assert_refused(self, code, out, text):
        self.assertEqual(code, 2, out)
        self.assertIn(text, out)
        self.assertFalse(os.path.exists(self.calls))

    def test_plan_not_local_yes_is_refused(self):
        self.plan("local: no — open design choice")
        self.assert_refused(*self.run_cline(), "local: no")

    def test_in_progress_row_is_refused_as_a_hand_retry(self):
        self.tracker(f"| {ID} | P2 | bug | in progress | Light | — | demo |\n")
        self.assert_refused(*self.run_cline(), "in Cline by hand for a retry")

    def test_dirty_tree_is_refused(self):
        write(os.path.join(self.repo, "tracked.txt"), "dirty\n")
        self.assert_refused(*self.run_cline(), "uncommitted change: tracked.txt")

    def test_running_cline_is_refused(self):
        self.assert_refused(*self.run_cline(pgrep="0"), "Cline is already running")

    def test_failing_busy_check_is_refused(self):
        self.assert_refused(*self.run_cline(pgrep="3"), "pgrep failed (3)")

    def test_no_id_picks_the_ready_local_item(self):
        code, out = self.run_cline("done", "--jobs", self.jobs)
        self.assertEqual(code, 0, out)
        self.assertIn(f"id: {ID}", out)

    def test_no_id_and_no_eligible_item_is_refused(self):
        self.plan("local: no — open design choice")
        code, out = self.run_cline("done", "--jobs", self.jobs)
        self.assert_refused(code, out, "No ready item is marked local: yes.")

    def test_unknown_option_is_a_usage_error(self):
        code, _ = self.run_cline("done", "--bogus", ID)
        self.assertEqual(code, 64)
        self.assertFalse(os.path.exists(self.calls))


if __name__ == "__main__":
    unittest.main()
