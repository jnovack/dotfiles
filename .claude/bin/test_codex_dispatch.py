"""Guard the `codex exec` dispatch lines in the codex-handoff skill and
/refactor-loop: each must give Codex a stdin that ends.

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


if __name__ == "__main__":
    unittest.main()
