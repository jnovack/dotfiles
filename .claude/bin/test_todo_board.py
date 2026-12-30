"""Tests for todo-board, run as a real process in a scratch repo.

`ssh`, `hermes` and `systemd-run` are fakes on PATH. The fake `ssh` runs the
command in a scratch "host" home, so the host side of todo-board runs for
real. The fake `hermes` keeps a board in a JSON file.

Run: python3 -B -m unittest discover -s .claude/bin -p 'test_todo_board.py'
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BIN = Path(__file__).resolve().parent
RUN = BIN / "todo-board"
ID = "FEAT-DEMO-01"
PLAN = """# plan

## Steps

Not a card.

## Cards

Shared goal.

### Card 1: first

- model: small@tinkaton
- verify: `cat one.txt`
- expect: `^one$`

Create one.txt.

```md
## not a section
### Card 9: not a card
```

### Card 2: second

- verify: `cat two.txt`
- expect: `^two$`

Create two.txt.

## DoD Checklist
"""

FAKE_SSH = r"""#!/usr/bin/env python3
import os, subprocess, sys
open(os.environ["SSH_LOG"], "a").write(sys.argv[-1] + "\n")
env = dict(os.environ, HOME=os.environ["HOST_HOME"])
sys.exit(subprocess.run(["bash", "-c", sys.argv[-1]], cwd=env["HOME"], env=env).returncode)
"""

FAKE_HERMES = r"""#!/usr/bin/env python3
import json, os, sys
db = os.environ["BOARD_DB"]
board = json.load(open(db)) if os.path.exists(db) else {}
_, _, verb, *rest = sys.argv  # hermes kanban <verb> ...
def flag(name):
    return rest[rest.index(name) + 1] if name in rest else None
print("Vaultwarden: noise before the JSON", file=sys.stderr)
if verb == "create":
    key = flag("--idempotency-key")
    card = "t_%d" % (len(board) + 1)
    board[card] = {"status": "ready", "assignee": None, "title": rest[0],
                   "model_override": flag("--model"), "provider": flag("--provider"),
                   "body": sys.stdin.read(), "workspace": flag("--workspace"), "key": key}
    print("notice on stdout")
    print(json.dumps({"id": card}))
elif verb == "assign":
    board[rest[0]]["assignee"] = None if rest[1] == "none" else rest[1]
elif verb == "show":
    print(json.dumps({"task": board[rest[0]]}))
elif verb == "runs":
    print(json.dumps([{"started_at": 100, "ended_at": 130}]))
elif verb == "archive":
    for card in rest:
        board[card]["status"] = "archived"
elif verb == "complete":
    if board[rest[0]]["status"] == "running" and "--force" not in rest:
        sys.exit("task is running under a live claim")
    board[rest[0]]["status"] = "done"
elif verb == "comment":
    board[rest[0]]["comment"] = rest[1]
json.dump(board, open(db, "w"))
"""

FAKE_SYSTEMD = r"""#!/bin/sh
echo "$@" >> "$SYSTEMD_LOG"
exit "${FAKE_SYSTEMD_EXIT:-0}"
"""


class BoardTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        top = Path(temp.name).resolve()
        self.repo, self.host, bin_dir = top / "repo", top / "host", top / "bin"
        for path in (self.repo, self.host, bin_dir):
            path.mkdir()
        for name, text in (("ssh", FAKE_SSH), ("hermes", FAKE_HERMES),
                           ("systemd-run", FAKE_SYSTEMD),
                           ("systemctl", FAKE_SYSTEMD)):
            (bin_dir / name).write_text(text)
            (bin_dir / name).chmod(0o755)
        self.config = top / "config.json"
        self.db, self.ssh_log = top / "board.json", top / "ssh.log"
        self.env = dict(
            os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            HOME=str(top), HOST_HOME=str(self.host), BOARD_DB=str(self.db),
            SSH_LOG=str(self.ssh_log), SYSTEMD_LOG=str(top / "systemd.log"),
            TODO_BOARD_CONFIG=str(self.config), TODO_BOARD_INTERVAL="0",
            GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        self.configure(repos=[str(self.repo)], hermes=str(bin_dir / "hermes"))
        todos = self.repo / ".local" / "todos"
        todos.mkdir(parents=True)
        (self.repo / ".gitignore").write_text(".local/\n*.log\n")
        (self.repo / "keep.txt").write_text("kept\n")
        (todos / f"{ID}.plan.md").write_text(PLAN)
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def configure(self, **extra):
        self.config.write_text(json.dumps(dict(
            {"ssh": "me@host", "default_model": "big",
             "default_provider": "lmstudio"}, **extra)))

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True)

    def run_board(self, *args):
        return subprocess.run([sys.executable, str(RUN), *args], cwd=self.repo,
                              env=self.env, capture_output=True, text=True)

    def ok(self, *args):
        proc = self.run_board(*args)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def board(self):
        return json.loads(self.db.read_text())

    def set_status(self, card, status):
        board = self.board()
        board[card]["status"] = status
        self.db.write_text(json.dumps(board))

    def work(self):
        return next((self.host / "todo-board").glob("*/work"))

    def gate(self):
        """Run the host gate until it stops; returns its state."""
        key = self.work().parent.name
        subprocess.run([sys.executable, str(RUN), "remote", "gate", key],
                       env=dict(self.env, HOME=str(self.host)), check=True,
                       timeout=30)
        return json.loads((self.work().parent / "state.json").read_text())

    def release(self):
        self.ok("push", ID)
        self.ok("release", ID)

    # -- off means no network --------------------------------------------

    def assert_off(self):
        self.assertIn("board: off", self.ok("status"))
        for command in ("push", "release", "results", "pull", "close", "drop"):
            self.assertEqual(self.run_board(command, ID).returncode, 2, command)
        self.assertFalse(self.ssh_log.exists(), "ssh ran with the board off")

    def test_no_config_file_means_no_connection(self):
        self.config.unlink()
        self.assert_off()

    def test_unlisted_repo_means_no_connection(self):
        self.configure(repos=["/somewhere/else"])
        self.assert_off()

    def test_broken_config_is_reported_not_treated_as_off(self):
        self.config.write_text("{")
        proc = self.run_board("status")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("board: broken", proc.stdout)
        self.assertFalse(self.ssh_log.exists())

    # -- push -------------------------------------------------------------

    def test_push_creates_unassigned_cards_with_the_planned_model(self):
        self.ok("push", ID)
        first, second = self.board().values()
        self.assertEqual((first["assignee"], second["assignee"]), (None, None))
        self.assertEqual((first["model_override"], first["provider"]), ("small", "tinkaton"))
        self.assertEqual((second["model_override"], second["provider"]), ("big", "lmstudio"))
        self.assertTrue(first["body"].startswith("Shared goal."))
        self.assertIn("### Card 9: not a card", first["body"])
        self.assertNotIn("DoD", second["body"])

    def test_push_again_archives_the_old_cards(self):
        self.ok("push", ID)
        self.ok("push", ID)
        self.assertEqual([c["status"] for c in self.board().values()],
                         ["archived", "archived", "ready", "ready"])

    def test_push_refuses_bad_cards_before_connecting(self):
        plan = self.repo / ".local" / "todos" / f"{ID}.plan.md"
        for bad in ("## Steps\n",
                    PLAN.replace("### Card 2:", "### Card 3:"),
                    PLAN.replace("- expect: `^two$`\n", ""),
                    PLAN.replace("`^two$`", "`(`")):
            plan.write_text(bad)
            self.assertEqual(self.run_board("push", ID).returncode, 2, bad)
        self.assertFalse(self.ssh_log.exists())

    def test_bad_id_is_refused(self):
        self.assertEqual(self.run_board("push", "../x").returncode, 2)

    # -- release ----------------------------------------------------------

    def test_release_assigns_only_the_first_card_and_starts_the_gate(self):
        self.release()
        self.assertEqual([c["assignee"] for c in self.board().values()],
                         ["default", None])
        self.assertEqual((self.work() / "keep.txt").read_text(), "kept\n")
        self.assertIn("remote gate", Path(self.env["SYSTEMD_LOG"]).read_text())

    def test_release_refuses_a_dirty_tree(self):
        self.ok("push", ID)
        (self.repo / "keep.txt").write_text("edited\n")
        self.assertEqual(self.run_board("release", ID).returncode, 2)
        self.assertIsNone(self.board()["t_1"]["assignee"])

    def test_release_takes_the_assignee_back_when_the_gate_cannot_start(self):
        self.ok("push", ID)
        self.env["FAKE_SYSTEMD_EXIT"] = "1"
        self.assertEqual(self.run_board("release", ID).returncode, 1)
        self.assertIsNone(self.board()["t_1"]["assignee"])

    # -- gate -------------------------------------------------------------

    def test_gate_releases_the_next_card_only_after_verify_passes(self):
        self.release()
        (self.work() / "one.txt").write_text("one\n")
        (self.work() / "two.txt").write_text("two\n")
        self.set_status("t_1", "review")
        self.set_status("t_2", "review")
        state = self.gate()
        self.assertEqual(state["chain"], "passed")
        self.assertEqual(self.board()["t_2"]["assignee"], "default")
        self.assertEqual(state["cards"][0]["seconds"], 30)

    def test_gate_stops_on_a_false_done(self):
        self.release()
        self.set_status("t_1", "done")
        state = self.gate()
        self.assertEqual(state["chain"], "failed")
        self.assertIsNone(self.board()["t_2"]["assignee"])
        self.assertIn("verify failed", self.board()["t_1"]["comment"])

    def test_gate_stops_when_exit_is_zero_but_expect_does_not_match(self):
        self.release()
        (self.work() / "one.txt").write_text("no tests ran\n")
        self.set_status("t_1", "review")
        self.assertEqual(self.gate()["chain"], "failed")

    def test_gate_stops_on_a_blocked_card(self):
        self.release()
        self.set_status("t_1", "blocked")
        state = self.gate()
        self.assertEqual(state["chain"], "blocked")
        self.assertIsNone(self.board()["t_2"]["assignee"])

    # -- pull and close ----------------------------------------------------

    def finish(self):
        self.release()
        (self.work() / "one.txt").write_text("one\n")
        (self.work() / "two.txt").write_text("two\n")
        (self.work() / "noise.log").write_text("ignored\n")
        (self.work() / "keep.txt").unlink()
        self.set_status("t_1", "review")
        self.set_status("t_2", "review")
        self.gate()

    def test_pull_writes_changes_and_skips_ignored_files(self):
        self.finish()
        out = self.ok("pull", ID)
        self.assertEqual((self.repo / "one.txt").read_text(), "one\n")
        self.assertFalse((self.repo / "keep.txt").exists())
        self.assertFalse((self.repo / "noise.log").exists())
        self.assertIn("baseline: ", out)

    def test_pull_refuses_an_unfinished_chain(self):
        self.release()
        self.assertEqual(self.run_board("pull", ID).returncode, 2)

    def test_pull_refuses_to_overwrite_a_file_committed_since_release(self):
        self.finish()
        (self.repo / "keep.txt").write_text("mine\n")
        self.git("commit", "-qam", "mine")
        self.assertEqual(self.run_board("pull", ID).returncode, 2)
        self.assertEqual((self.repo / "keep.txt").read_text(), "mine\n")
        self.assertFalse((self.repo / "one.txt").exists())

    def test_pull_refuses_to_write_under_local(self):
        self.finish()
        (self.work() / ".local").mkdir()
        (self.work() / ".local" / "TODO.md").write_text("owned\n")
        self.git("rm", "-q", "--cached", ".gitignore")
        (self.repo / ".gitignore").unlink()
        self.git("commit", "-qm", "no ignore")
        self.assertEqual(self.run_board("pull", ID).returncode, 1)
        self.assertFalse((self.repo / ".local" / "TODO.md").exists())

    def test_drop_archives_the_cards_so_the_item_can_be_built_elsewhere(self):
        self.release()
        self.ok("drop", ID)
        self.assertEqual({c["status"] for c in self.board().values()}, {"archived"})
        self.assertFalse(
            (self.repo / ".local" / "todos" / f"{ID}.board.json").exists())
        self.assertIn("stop todo-board-", Path(self.env["SYSTEMD_LOG"]).read_text())

    def test_push_refuses_to_archive_a_released_chain(self):
        self.release()
        before = self.board()
        out = self.run_board("push", ID)
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("released", out.stderr)
        self.assertEqual(self.board(), before)

    def test_release_rebuilds_cards_when_the_plan_changed_since_push(self):
        self.ok("push", ID)
        first = set(self.board())
        plan = self.repo / ".local" / "todos" / f"{ID}.plan.md"
        text = plan.read_text()
        plan.write_text(text.replace("### Card 1: ", "### Card 1: new "))
        self.ok("release", ID)
        cards = self.board()
        self.assertEqual({cards[c]["status"] for c in first}, {"archived"})
        live = [c for c in cards.values() if c["status"] != "archived"]
        self.assertEqual([bool(c.get("assignee")) for c in live], [True, False])

    def test_release_pushes_a_plan_that_was_never_pushed(self):
        self.ok("release", ID)
        self.assertEqual(len(self.board()), 2)

    def test_close_marks_cards_done_and_removes_the_host_copy(self):
        self.finish()
        self.set_status("t_1", "running")  # Hermes's reviewer holds it
        (self.host / "todo-board" / "todo-board").write_text("stale copy")
        self.ok("close", ID)
        self.assertEqual({c["status"] for c in self.board().values()}, {"done"})
        self.assertEqual(list((self.host / "todo-board").glob("*/work")), [])
        self.assertFalse(
            (self.repo / ".local" / "todos" / f"{ID}.board.json").exists())


if __name__ == "__main__":
    unittest.main()
