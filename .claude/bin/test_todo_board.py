"""Tests for todo-board, run as a real process in a scratch repo.

`ssh`, `hermes` and `systemd-run` are fakes on PATH. The fake `ssh` runs the
command in a scratch "host" home, so the host side of todo-board runs for
real. The fake `hermes` keeps a board in a JSON file, and fails a call on
demand (see `faults`). Both `hermes` and `systemctl` log to one file, so the
order of their calls can be checked.

Run: python3 -B -m unittest discover -s .claude/bin -p 'test_todo_board.py'
"""
from importlib.machinery import SourceFileLoader
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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
code = subprocess.run(["bash", "-c", sys.argv[-1]], cwd=env["HOME"], env=env).returncode
if env.get("SSH_DROP") and env["SSH_DROP"] in sys.argv[-1]:
    sys.exit("Connection closed")  # the command ran; its reply is lost
sys.exit(code)
"""

FAKE_HERMES = r"""#!/usr/bin/env python3
import json, os, re, sys
db = os.environ["BOARD_DB"]
board = json.load(open(db)) if os.path.exists(db) else {}
_, _, verb, *rest = sys.argv  # hermes kanban <verb> ...
def flag(name):
    return rest[rest.index(name) + 1] if name in rest else None
line = " ".join([verb, *rest])
open(os.environ["SYSTEMD_LOG"], "a").write("hermes %s\n" % line)
print("Vaultwarden: noise before the JSON", file=sys.stderr)
faults = json.load(open(db + ".faults")) if os.path.exists(db + ".faults") else {}
lost = False  # the call takes effect and then reports a failure
for pattern, left in faults.items():
    if left and re.search(pattern.removeprefix("after "), line):
        faults[pattern] = left - 1
        json.dump(faults, open(db + ".faults", "w"))
        if not pattern.startswith("after "):
            sys.exit("injected failure")
        lost = True
        break
if verb == "create":
    key = flag("--idempotency-key")
    same = [c for c, t in board.items() if t["key"] == key and t["status"] != "archived"]
    body = sys.stdin.read()
    card = same[0] if same else "t_%d" % (len(board) + 1)
    if not same:
        board[card] = {"status": "ready", "assignee": None, "title": rest[0],
                       "model_override": flag("--model"), "provider": flag("--provider"),
                       "body": body, "workspace": flag("--workspace"), "key": key}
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
        if board[card]["status"] == "archived":
            sys.exit("already archived")
        board[card]["status"] = "archived"
elif verb == "complete":
    if board[rest[0]]["status"] == "running" and "--force" not in rest:
        sys.exit("task is running under a live claim")
    board[rest[0]]["status"] = "done"
elif verb == "comment":
    board[rest[0]]["comment"] = rest[1]
json.dump(board, open(db, "w"))
if lost:
    sys.exit("injected failure after the call")
"""

FAKE_SYSTEMD = r"""#!/bin/sh
echo "$@" >> "$SYSTEMD_LOG"
exit "${FAKE_SYSTEMD_EXIT:-0}"
"""

FAKE_SYSTEMCTL = r"""#!/bin/sh
echo "systemctl $@" >> "$SYSTEMD_LOG"
if [ "$2" = is-active ]; then echo "${FAKE_UNIT_STATE:-active}"; fi
"""


def load_board():
    """todo-board as a module, for the parts a subprocess cannot reach."""
    loader = SourceFileLoader("todo_board", str(RUN))
    module = importlib.util.module_from_spec(
        importlib.util.spec_from_loader("todo_board", loader))
    loader.exec_module(module)
    return module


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
                           ("systemctl", FAKE_SYSTEMCTL)):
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

    # -- helpers for the failure cases -------------------------------------

    def faults(self, rules):
        """{regex over "<verb> <args>": how many matching calls fail}. A
        leading "after " lets the call take effect before it fails."""
        Path(f"{self.db}.faults").write_text(json.dumps(rules))

    def live_cards(self):
        return {k: c for k, c in self.board().items() if c["status"] != "archived"}

    def board_path(self):
        return self.repo / ".local" / "todos" / f"{ID}.board.json"

    def released(self):
        return json.loads(self.board_path().read_text())["released"]

    def plan(self):
        return self.repo / ".local" / "todos" / f"{ID}.plan.md"

    def log(self):
        path = Path(self.env["SYSTEMD_LOG"])
        return path.read_text() if path.exists() else ""

    def build(self, *names):
        for name in names:
            (self.work() / f"{name}.txt").write_text(f"{name}\n")

    def verdicts(self, state):
        return [c["verify_result"] for c in state["cards"]]

    # -- gate: Hermes failures --------------------------------------------

    def test_gate_retries_a_failed_assign(self):
        self.release()
        self.build("one", "two")
        self.set_status("t_1", "review")
        self.set_status("t_2", "review")
        self.faults({"^assign t_2": 1})
        self.assertEqual(self.gate()["chain"], "passed")
        self.assertEqual(self.board()["t_2"]["assignee"], "default")

    def test_gate_keeps_no_verdict_when_assign_keeps_failing(self):
        self.release()
        self.build("one")
        self.set_status("t_1", "review")
        self.faults({"^assign t_2": 99})
        state = self.gate()
        self.assertEqual(state["chain"], "error")
        self.assertEqual(self.verdicts(state), ["pending", "pending"])

    def count_card_1_verifies(self):
        """Make card 1's verify leave a mark outside the tree on every run."""
        self.plan().write_text(PLAN.replace(
            "`cat one.txt`", "`echo ran >> ../verifies; cat one.txt`"))

    def test_an_assign_that_landed_is_not_followed_by_a_second_verify(self):
        # The next worker may already be editing the tree the verify reads.
        self.count_card_1_verifies()
        for show_fails_too in (False, True):
            with self.subTest(show_fails_too=show_fails_too):
                self.ok("push", ID)
                self.ok("release", ID)
                first, second = self.live_cards()
                self.build("one", "two")
                self.set_status(first, "review")
                self.set_status(second, "review")
                faults = {f"after ^assign {second} default$": 1}
                if show_fails_too:
                    faults[f"^show {second}"] = 1
                self.faults(faults)
                state = self.gate()
                self.assertEqual(state["chain"], "passed")
                self.assertEqual(self.verdicts(state), ["pass", "pass"])
                runs = (self.work().parent / "verifies").read_text().split()
                self.assertEqual(runs, ["ran"])
                self.ok("drop", ID)

    def test_a_failed_comment_never_turns_a_failed_chain_into_passed(self):
        self.release()
        self.build("one")
        self.set_status("t_1", "review")
        self.set_status("t_2", "review")  # two.txt is missing
        self.faults({"^comment": 1})
        state = self.gate()
        self.assertEqual(state["chain"], "failed")
        self.assertEqual(self.verdicts(state), ["pass", "fail"])

    def test_a_comment_that_keeps_failing_does_not_lose_a_failed_verify(self):
        self.release()
        self.set_status("t_1", "done")
        self.faults({"^comment": 99})
        state = self.gate()
        self.assertEqual(state["chain"], "failed")
        self.assertEqual(self.verdicts(state), ["fail", "pending"])
        self.assertIn("not noted on the card", state["reason"])
        self.assertIn("one.txt", self.ok("results", ID))
        self.assertIsNone(self.board()["t_2"]["assignee"])

    def test_a_chain_with_a_failed_card_is_never_passed(self):
        module = load_board()
        state = {"chain": "running", "cards": [{"verify_result": "fail"}]}
        self.assertFalse(module.step(state, self.repo))
        self.assertEqual(state["chain"], "failed")

    def test_an_unexpected_error_ends_the_chain_as_error(self):
        self.release()
        board = self.board()
        del board["t_1"]["status"]
        self.db.write_text(json.dumps(board))
        state = self.gate()
        self.assertEqual(state["chain"], "error")
        self.assertIn("status", state["reason"])

    def test_results_does_not_call_a_dead_gate_running(self):
        self.release()
        self.assertIn("chain: running", self.ok("results", ID))
        for dead in ("inactive", "failed"):
            self.env["FAKE_UNIT_STATE"] = dead
            out = self.ok("results", ID)
            self.assertIn("chain: error", out, dead)
            self.assertIn("gate is not running", out)

    def test_results_keeps_the_verdict_of_a_gate_that_finished(self):
        self.release()
        self.set_status("t_1", "blocked")
        self.gate()
        self.env["FAKE_UNIT_STATE"] = "inactive"
        self.assertIn("chain: blocked", self.ok("results", ID))

    def test_a_hermes_call_that_hangs_or_is_missing_fails(self):
        module = load_board()
        module.HERMES_TIMEOUT = 0.2
        slow = self.repo / "slow-hermes"
        slow.write_text("#!/bin/sh\nexec sleep 10\n")
        slow.chmod(0o755)
        with self.assertRaisesRegex(module.Failed, "no reply"):
            module.hermes(str(slow), "show", "t_1")
        with self.assertRaises(module.Failed):
            module.hermes(str(self.repo / "no-such-hermes"), "show", "t_1")

    # -- verify ------------------------------------------------------------

    def test_verify_gets_only_a_bare_environment(self):
        module = load_board()
        # Named variables, not `env`: only the last lines of output come back.
        card = {"verify": 'echo "$PATH|${SECRET_TOKEN-unset}|${SSH_AUTH_SOCK-unset}"; cat',
                "expect": r"^/usr/local/bin:/usr/bin:/bin\|unset\|unset$"}
        with mock.patch.dict(os.environ, {"SECRET_TOKEN": "s3cret",
                                          "SSH_AUTH_SOCK": "/tmp/agent"}):
            passed, output = module.run_verify(card, self.repo)
        self.assertTrue(passed, output)

    def test_verify_that_runs_too_long_fails(self):
        module = load_board()
        self.assertEqual(module.VERIFY_TIMEOUT, 900)
        module.VERIFY_TIMEOUT = 0.2
        passed, output = module.run_verify(
            {"verify": "echo one; sleep 10", "expect": "one"}, self.repo)
        self.assertFalse(passed)
        self.assertIn("timed out", output)

    # -- release: nothing runs unrecorded or ungated -----------------------

    def test_release_with_a_lost_reply_stays_recorded_as_released(self):
        self.ok("push", ID)
        self.env["SSH_DROP"] = "remote release"
        proc = self.run_board("release", ID)
        self.assertEqual(proc.returncode, 1)
        self.assertIn(f"todo-board drop {ID}", proc.stderr)
        self.assertTrue(self.released())
        self.assertEqual(self.board()["t_1"]["assignee"], "default")

    def test_release_without_systemd_run_assigns_nothing(self):
        self.ok("push", ID)
        # A PATH with no systemd-run at all, the machine's own included.
        tools = self.repo.parent / "tools"
        tools.mkdir()
        for name in ("git", "bash", "python3", "cat", "mkdir", "mv", "env"):
            (tools / name).symlink_to(shutil.which(name))
        fakes = self.repo.parent / "bin"
        (fakes / "systemd-run").unlink()
        self.env["PATH"] = f"{fakes}{os.pathsep}{tools}"
        proc = self.run_board("release", ID)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("cannot start the gate", proc.stderr)
        self.assertIsNone(self.board()["t_1"]["assignee"])
        self.assertFalse(self.released())

    def test_release_whose_assign_fails_stops_the_gate(self):
        self.ok("push", ID)
        self.faults({"after ^assign t_1 default": 1})
        self.assertEqual(self.run_board("release", ID).returncode, 1)
        self.assertIsNone(self.board()["t_1"]["assignee"])
        self.assertIn("systemctl --user stop todo-board-", self.log())
        self.assertFalse(self.released())

    def test_release_keeps_the_gate_for_a_card_it_cannot_unassign(self):
        self.ok("push", ID)
        self.faults({"after ^assign t_1 default": 1, "^assign t_1 none": 1})
        proc = self.run_board("release", ID)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("todo-board drop", proc.stderr)
        self.assertEqual(self.board()["t_1"]["assignee"], "default")
        self.assertNotIn("systemctl --user stop", self.log())
        self.assertTrue(self.released())

    # -- push: no orphan, no stale card -----------------------------------

    def test_a_push_that_fails_part_way_leaves_no_card(self):
        self.faults({"^create .* 2/2": 2})
        self.assertEqual(self.run_board("push", ID).returncode, 1)
        self.assertEqual(self.live_cards(), {})

    def test_push_keeps_the_id_of_a_card_stored_by_a_failed_create(self):
        self.faults({"after ^create .* 2/2": 1})
        self.ok("push", ID)
        self.assertEqual(len(self.board()), 2)

    def test_push_after_a_lost_reply_leaves_no_orphan(self):
        self.env["SSH_DROP"] = "remote push"
        self.assertEqual(self.run_board("push", ID).returncode, 1)
        del self.env["SSH_DROP"]
        self.plan().write_text(PLAN.replace("### Card 1: ", "### Card 1: new "))
        self.ok("push", ID)
        self.assertEqual(len(self.live_cards()), 2)

    def test_a_first_push_with_a_lost_reply_can_still_be_dropped(self):
        self.env["SSH_DROP"] = "remote push"
        self.assertEqual(self.run_board("push", ID).returncode, 1)
        del self.env["SSH_DROP"]
        self.ok("drop", ID)
        self.assertEqual(self.live_cards(), {})

    def test_release_pushes_again_after_a_failed_push(self):
        self.ok("push", ID)
        self.faults({"^create .* 2/2": 2})
        self.assertEqual(self.run_board("push", ID).returncode, 1)
        self.ok("release", ID)
        self.assertEqual([c["assignee"] for c in self.live_cards().values()],
                         ["default", None])

    def test_a_changed_title_or_model_is_not_answered_with_the_old_card(self):
        for old, new, field, value in (
                ("### Card 1: first", "### Card 1: renamed", "title",
                 f"{ID} 1/2: renamed"),
                ("small@tinkaton", "other@tinkaton", "model_override", "other")):
            self.plan().write_text(PLAN)
            self.ok("push", ID)
            # Both records of the old card are lost, so only its key can differ.
            self.board_path().unlink()
            for ledger in (self.host / "todo-board").glob("*.cards.json"):
                ledger.unlink()
            self.plan().write_text(PLAN.replace(old, new))
            self.ok("push", ID)
            record = json.loads(self.board_path().read_text())
            self.assertEqual(self.board()[record["cards"][0]["card"]][field], value)

    def test_drop_skips_cards_that_are_already_archived(self):
        self.release()
        self.set_status("t_1", "archived")
        self.ok("drop", ID)
        self.assertEqual(self.live_cards(), {})

    # -- card metadata -----------------------------------------------------

    def test_keys_are_read_only_from_the_list_under_the_heading(self):
        self.plan().write_text(PLAN.replace(
            "Create one.txt.\n",
            "Create one.txt.\n\n- expect: `^zzz$`\n- model: describe the model\n"))
        self.ok("push", ID)
        card = json.loads(self.board_path().read_text())["cards"][0]
        self.assertEqual((card["expect"], card["model"]), ("^one$", "small"))
        self.assertIn("- expect: `^zzz$`", self.board()["t_1"]["body"])

    def test_push_refuses_a_repeated_key(self):
        self.plan().write_text(PLAN.replace(
            "- expect: `^one$`\n", "- expect: `^one$`\n- verify: `true`\n"))
        proc = self.run_board("push", ID)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("repeats", proc.stderr)
        self.assertFalse(self.ssh_log.exists())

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

    def test_close_stops_the_gate_before_completing_cards(self):
        self.finish()
        self.ok("close", ID)
        log = self.log()
        self.assertLess(log.index("systemctl --user stop todo-board-"),
                        log.index("hermes complete"))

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
