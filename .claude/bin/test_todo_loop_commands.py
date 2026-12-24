"""Tests for the verification commands written in commands/todo-loop.md, run
exactly as the loop runs them: taken from the file's bash block, not copied.

Run: python3 -m unittest discover -s .claude/bin -p 'test_*.py'
"""
import os
import re
import subprocess
import tempfile
import unittest

BIN = os.path.dirname(os.path.abspath(__file__))
TODO_LOOP = os.path.join(BIN, os.pardir, "commands", "todo-loop.md")


def load_commands():
    """Map each label ("Row", "Status now", ...) to its commands. A label is
    the first comment line of a run, up to the first "(" or ":"."""
    with open(TODO_LOOP) as fh:
        text = fh.read()
    block = next(b for b in re.findall(r"```bash\n(.*?)```", text, re.S)
                 if b.startswith("# Status snapshot"))
    commands, label, in_comment = {}, None, False
    for line in block.splitlines():
        if line.startswith("#"):
            if not in_comment:
                label = re.split(r"[(:]", line[1:])[0].strip()
                commands[label] = []
            in_comment = True
        else:
            commands[label].append(line)
            in_comment = False
    return commands


COMMANDS = load_commands()


def shell(command, cwd, env=None):
    proc = subprocess.run(["bash", "-c", command], cwd=cwd, env=env,
                          capture_output=True, text=True, timeout=30)
    return proc.returncode, proc.stdout.strip()


class TrackerCommands(unittest.TestCase):
    HEADER = ("| ID | Priority | Type | Status | Effort | Prerequisite | Summary |\n"
              "| --- | --- | --- | --- | --- | --- | --- |\n")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.mkdir(os.path.join(self.root, ".local"))

    def tearDown(self):
        self.tmp.cleanup()

    def write_tracker(self, text):
        with open(os.path.join(self.root, ".local", "TODO.md"), "w") as fh:
            fh.write("# TODO\n\n" + text)

    def output(self, label, item=""):
        (command,) = COMMANDS[label]
        command = command.replace("<sp>", self.root).replace("<ID>", item)
        code, out = shell(command, self.root)
        self.assertEqual(code, 0)
        if label == "Status snapshot":
            with open(os.path.join(self.root, "todo-status-base.txt")) as fh:
                out = fh.read().strip()
        return out

    def test_every_priority_is_listed(self):
        # Operators use P4 although the policy table stops at P3. A row these
        # commands skip stops the loop before dispatch and hides a demotion.
        self.write_tracker(self.HEADER + "".join(
            "| FIX-A-0%d | P%d | bug | ready | Light | — | Text |\n" % (n, n) for n in range(5)))
        expected = "\n".join("FIX-A-0%d|ready" % n for n in range(5))
        for label in ("Status snapshot", "Status now"):
            with self.subTest(label=label):
                self.assertEqual(self.output(label), expected)
        for n in range(5):
            with self.subTest(row=n):
                self.assertIn("| P%d |" % n, self.output("Row", "FIX-A-0%d" % n))

    def test_duplicate_ids_are_reported_at_every_priority(self):
        for n in range(5):
            with self.subTest(priority=n):
                self.write_tracker(
                    self.HEADER + "| FIX-A-01 | P%d | bug | ready | — | — | Text |\n" % n * 2)
                self.assertEqual(self.output("Duplicate IDs"), "FIX-A-01")

    def test_unique_ids_report_nothing(self):
        # Any output here stops the loop, so a correct tracker must print none.
        self.write_tracker(self.HEADER
                           + "| FIX-A-01 | P1 | bug | ready | — | — | Text |\n"
                           + "| FIX-A-02 | P1 | bug | ready | — | — | Text |\n")
        self.assertEqual(self.output("Duplicate IDs"), "")

    def test_a_later_table_is_not_read(self):
        # Its cells would be read with the tracker's column positions, adding
        # rows to the snapshot or reporting a false duplicate.
        row = "| FIX-A-01 | P1 | bug | ready | — | — | Text |\n"
        self.write_tracker(self.HEADER + row
                           + "\n## Notes\n\n| Key | Value |\n| --- | --- |\n| FIX-A-01 | x |\n")
        for label in ("Status snapshot", "Status now"):
            with self.subTest(label=label):
                self.assertEqual(self.output(label), "FIX-A-01|ready")
        self.assertEqual(self.output("Duplicate IDs"), "")
        self.assertEqual(self.output("Row", "FIX-A-01"), row.strip())

    def test_older_column_orders(self):
        # Trackers in other repos still lead with Priority, or Order.
        for header, row in (
            ("| Priority | ID | Type | Status | Summary |", "| P4 | FIX-A-01 | bug | raw | Text |"),
            ("| Order | Priority | ID | Type | Status | Summary |", "| 16 | P4 | FIX-A-01 | bug | raw | Text |"),
        ):
            with self.subTest(header=header):
                rule = "| --- " * (header.count("|") - 1) + "|"
                self.write_tracker("\n".join((header, rule, row)) + "\n")
                for label in ("Status snapshot", "Status now"):
                    self.assertEqual(self.output(label), "FIX-A-01|raw")
                self.assertEqual(self.output("Row", "FIX-A-01"), row)
                self.write_tracker("\n".join((header, rule, row, row)) + "\n")
                self.assertEqual(self.output("Duplicate IDs"), "FIX-A-01")

    def test_row_ignores_a_prerequisite_mention(self):
        self.write_tracker(self.HEADER + "| FIX-B-01 | P4 | bug | raw | — | FIX-A-01 | Text |\n")
        self.assertEqual(self.output("Row", "FIX-A-01"), "")
        self.assertIn("| FIX-B-01 |", self.output("Row", "FIX-B-01"))


class UpstreamOnly(unittest.TestCase):
    """The commit=nothing check when HEAD has moved past the item's baseline."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # Drop every inherited GIT_*: GIT_DIR would send these commits, checkouts
        # and resets to the caller's repository, and GIT_CONFIG_PARAMETERS would
        # bring its signing config back.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for role in ("AUTHOR", "COMMITTER"):
            self.env["GIT_%s_NAME" % role] = "t"
            self.env["GIT_%s_EMAIL" % role] = "t@example.invalid"
        self.other = os.path.join(self.tmp.name, "other")
        self.repo = os.path.join(self.tmp.name, "repo")
        self.git(self.tmp.name, "init -q --bare -b main remote.git")
        self.git(self.tmp.name, "clone -q remote.git other")
        self.git(self.other, "checkout -q -B main")
        self.commit(self.other)
        self.git(self.other, "push -q -u origin main")
        self.git(self.tmp.name, "clone -q remote.git repo")
        self.baseline = self.git(self.repo, "rev-parse HEAD")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, cwd, args):
        code, out = shell("git " + args, cwd, self.env)
        self.assertEqual(code, 0, args)
        return out

    def commit(self, cwd):
        self.git(cwd, "commit -q --allow-empty -m change")

    def sync(self):
        """The item's work is committed elsewhere, pushed, then pulled here."""
        self.commit(self.other)
        self.git(self.other, "push -q")
        self.git(self.repo, "pull -q --ff-only")

    def accepted(self):
        """The rule in todo-loop.md: every command exits 0 and prints nothing."""
        results = [shell(c.replace("<baseline>", self.baseline), self.repo, self.env)
                   for c in COMMANDS["Upstream only"]]
        self.assertEqual(len(results), 2)
        return all(result == (0, "") for result in results)

    def test_pulled_commit_is_accepted(self):
        # hermes-skills TASK-LONEAST-01, 2026-12-24: requiring baseline == HEAD
        # stopped the loop on an item the checkpoint had passed and retired.
        self.sync()
        self.assertTrue(self.accepted())

    def test_local_commit_is_rejected(self):
        self.commit(self.repo)
        self.assertFalse(self.accepted())

    def test_local_commit_on_top_of_a_pull_is_rejected(self):
        self.sync()
        self.commit(self.repo)
        self.assertFalse(self.accepted())

    def test_local_merge_of_upstream_work_is_rejected(self):
        # Every parent is upstream, but the merge commit itself is not.
        self.commit(self.other)
        self.git(self.other, "push -q")
        self.git(self.repo, "fetch -q")
        self.git(self.repo, "merge -q --no-ff -m merge origin/main")
        self.assertFalse(self.accepted())

    def test_commit_pushed_to_another_branch_is_rejected(self):
        # On the remote, but not on the upstream branch: excluding every remote
        # ref (--remotes) instead of only @{u} would accept it.
        self.commit(self.repo)
        self.git(self.repo, "push -q origin HEAD:side")
        self.assertFalse(self.accepted())

    def test_commit_on_a_push_remote_is_rejected(self):
        # @{push} differs from @{u} when the clone pushes to a fork.
        self.git(self.tmp.name, "init -q --bare -b main fork.git")
        self.git(self.repo, "remote add fork ../fork.git")
        self.git(self.repo, "config remote.pushDefault fork")
        self.git(self.repo, "config push.default current")
        self.commit(self.repo)
        self.git(self.repo, "push -q")
        self.assertFalse(self.accepted())

    def test_check_does_not_fetch(self):
        # A fetch could bring in the commit that makes a stopped check pass.
        self.sync()
        self.commit(self.other)
        self.git(self.other, "push -q")
        before = self.git(self.repo, "rev-parse origin/main")
        self.accepted()
        self.assertEqual(self.git(self.repo, "rev-parse origin/main"), before)

    def test_missing_upstream_is_rejected(self):
        self.sync()
        self.git(self.repo, "branch --unset-upstream")
        self.assertFalse(self.accepted())

    def test_baseline_outside_history_is_rejected(self):
        # rev-list alone prints nothing here; only the ancestor check fails.
        self.git(self.repo, "commit -q --allow-empty -m discarded")
        self.baseline = self.git(self.repo, "rev-parse HEAD")
        self.git(self.repo, "reset -q --hard origin/main")
        self.sync()
        self.assertFalse(self.accepted())


if __name__ == "__main__":
    unittest.main()
