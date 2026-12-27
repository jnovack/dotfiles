"""Guard how the skills, /refactor-loop and the global rule launch Codex and
Cline: through codex-run or cline-run as a background Bash command, never a
bare `codex exec` / `cline` line handed to a waiting haiku subagent. A
waiting subagent costs more tokens in system prompt than the job's report.

Run: python3 -B -m unittest discover -s .claude/bin -p 'test_codex_dispatch.py'
"""
import os
import re
import unittest

BIN = os.path.dirname(os.path.abspath(__file__))
CLAUDE = os.path.join(BIN, os.pardir)
# Each caller and the script it must launch through.
CALLERS = {
    os.path.join("skills", "codex-handoff", "SKILL.md"): "~/.claude/bin/codex-run",
    os.path.join("commands", "refactor-loop.md"): "~/.claude/bin/codex-run",
    os.path.join("skills", "cline-handoff", "SKILL.md"): "~/.claude/bin/cline-run",
    os.path.join("templates", "running-codex.md"): "~/.claude/bin/codex-run",
}
# A launch line written out for the caller to run itself.
BARE_LAUNCH = re.compile(r"^\s*(codex exec\b|cline --act\b|CLINE_\w+=)", re.MULTILINE)
RUNNER_SIGNS = ("model: haiku", "Use Monitor with timeout_ms")


def read(relative):
    with open(os.path.join(CLAUDE, relative)) as fh:
        return fh.read()


class LaunchThroughScripts(unittest.TestCase):
    def test_each_caller_names_its_script_and_a_background_run(self):
        for relative, script in CALLERS.items():
            with self.subTest(file=relative):
                text = read(relative)
                self.assertIn(script, text)
                self.assertIn("run_in_background", text)

    def test_no_caller_writes_out_a_bare_launch_line(self):
        for relative in CALLERS:
            with self.subTest(file=relative):
                self.assertIsNone(BARE_LAUNCH.search(read(relative)))

    def test_no_caller_dispatches_a_waiting_runner(self):
        for relative in CALLERS:
            for sign in RUNNER_SIGNS:
                with self.subTest(file=relative, sign=sign):
                    self.assertNotIn(sign, read(relative))


if __name__ == "__main__":
    unittest.main()
