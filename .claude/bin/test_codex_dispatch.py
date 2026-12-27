"""Guard the haiku runner prompts in the codex-handoff and cline-handoff
skills and /refactor-loop: each `codex exec` line must give Codex a stdin
that ends, and each Monitor wait must outlast Monitor's own timeout.

Run: python3 -B -m unittest discover -s .claude/bin -p 'test_codex_dispatch.py'
"""
import os
import re
import unittest

BIN = os.path.dirname(os.path.abspath(__file__))
CLAUDE = os.path.join(BIN, os.pardir)
# Dispatch lines each file holds; a line that drifts out of the pattern
# would otherwise escape the stdin check unnoticed.
DISPATCH_FILES = {
    os.path.join("skills", "codex-handoff", "SKILL.md"): 2,
    os.path.join("commands", "refactor-loop.md"): 2,
}
# A stdin redirect (`< /dev/null` or `< <file>`) right before the log redirect.
STDIN_BEFORE_LOG = re.compile(r" < \S+ > <job>/codex-out\.txt ")


def dispatch_lines(relative):
    with open(os.path.join(CLAUDE, relative)) as fh:
        return [line for line in fh
                if "codex exec" in line and "> <job>/codex-out.txt" in line]


class CodexDispatchStdin(unittest.TestCase):
    def test_each_file_has_its_dispatch_lines(self):
        for relative, count in DISPATCH_FILES.items():
            with self.subTest(file=relative):
                self.assertEqual(len(dispatch_lines(relative)), count)

    def test_every_dispatch_line_redirects_stdin(self):
        # Given a prompt argument and a stdin that is not a terminal,
        # `codex exec` appends stdin to the prompt and waits for it to end.
        # A background launch can inherit a stdin that never ends, and the
        # run then hangs.
        for relative in DISPATCH_FILES:
            for line in dispatch_lines(relative):
                with self.subTest(file=relative, line=line.strip()):
                    self.assertRegex(line, STDIN_BEFORE_LOG)


# Every runner prompt whose item 3 waits on a job's exit file with Monitor.
RUNNER_FILES = (
    os.path.join("skills", "codex-handoff", "SKILL.md"),
    os.path.join("commands", "refactor-loop.md"),
    os.path.join("skills", "cline-handoff", "SKILL.md"),
)
# Monitor's timeout_ms defaults to 5 minutes and is capped at 30, so a wait
# without the cap and the re-arm rule can end while the job still runs.
WAIT_RULES = (
    "timeout_ms 1800000",
    "arm the same Monitor again, and keep doing so",
    "Do not end your turn before the file is nonempty",
    "Send no interim reports while waiting",
)


def monitor_wait_lines(relative):
    with open(os.path.join(CLAUDE, relative)) as fh:
        return [line for line in fh if line.strip().startswith("3. Use Monitor")]


class RunnerMonitorWait(unittest.TestCase):
    def test_every_runner_waits_past_the_monitor_timeout(self):
        for relative in RUNNER_FILES:
            with self.subTest(file=relative):
                lines = monitor_wait_lines(relative)
                self.assertEqual(len(lines), 1)
                for rule in WAIT_RULES:
                    self.assertIn(rule, lines[0])


if __name__ == "__main__":
    unittest.main()
