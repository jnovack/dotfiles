"""Tests for todo-board, run as a real process in a scratch repo.

`ssh`, `hermes`, `systemd-run` and Hermes's `gh-pr` are fakes. The fake `ssh`
runs the command in a scratch "host" home, so the host side of todo-board runs
for real. The fake `hermes` keeps a board in a JSON file, builds a card when it
is assigned (see `workers`) and fails a call on demand (see `faults`). Both
`hermes` and `systemctl` log to one file, so the order of their calls can be
checked.

The GitHub URLs are rewritten to a bare repo in the scratch directory by
`url.insteadOf`, and git may use no protocol but `file`, so nothing here can
reach GitHub.

Run: python3 -B -m unittest discover -s tests -p 'test_todo_board.py'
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

RUN = Path(__file__).resolve().parents[1] / "bin" / "todo-board"
ID = "FEAT-DEMO-01"
BRANCH = f"todo/{ID}"
BOT = "bot[bot] <1+bot[bot]@users.noreply.github.com>"
PR = "https://github.com/jnovack/demo/pull/7"
PLAN = """# plan

## Steps

Not a card.

## Cards

Shared goal.

### Card 1: feat: first

- model: small@tinkaton
- verify: `cat one.txt`
- expect: `^one$`

Create one.txt.

```md
## not a section
### Card 9: not a card
```

### Card 2: feat: second

- verify: `cat two.txt`
- expect: `^two$`

Create two.txt.

## DoD Checklist
"""

GOOD = object()  # a worker that writes what its card's verify reads

FAKE_SSH = r"""#!/usr/bin/env python3
import os, subprocess, sys
open(os.environ["SSH_LOG"], "a").write(sys.argv[-1] + "\n")
env = dict(os.environ, HOME=os.environ["HOST_HOME"])
if env.get("HOST_GIT_CONFIG"):
    env["GIT_CONFIG_GLOBAL"] = env["HOST_GIT_CONFIG"]
code = subprocess.run(["bash", "-c", sys.argv[-1]], cwd=env["HOME"], env=env).returncode
if env.get("SSH_DROP") and env["SSH_DROP"] in sys.argv[-1]:
    sys.exit("Connection closed")  # the command ran; its reply is lost
sys.exit(code)
"""

FAKE_HERMES = r"""#!/usr/bin/env python3
import json, os, re, subprocess, sys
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
    skip, left = left if isinstance(left, list) else (0, left)
    if left and re.search(pattern.removeprefix("after "), line):
        faults[pattern] = [skip - 1, left] if skip else [0, left - 1]
        json.dump(faults, open(db + ".faults", "w"))
        if skip:
            continue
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
    card = board[rest[0]]
    card["assignee"] = None if rest[1] == "none" else rest[1]
    jobs = json.load(open(db + ".worker")) if os.path.exists(db + ".worker") else {}
    job = jobs.get(re.search(r" (\d+)/\d+: ", card["title"])[1])
    if job and card["assignee"]:
        work = card["workspace"].removeprefix("dir:")
        for name, text in job["files"].items():
            path = os.path.join(work, name)
            if text is None:
                os.unlink(path)
            else:
                open(path, "w").write(text)
        if job["run"]:
            subprocess.run(["bash", "-c", job["run"]], cwd=work, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        card["status"] = "review"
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

# Models the installed script's interface and the checks the board relies on.
# After <sub> takes effect, GHPR_LOSE loses its reply and GHPR_KILL kills the
# gate that asked.
FAKE_GH_PR = r"""#!/usr/bin/env python3
import os, pathlib, re, signal, subprocess, sys
BOT_NAME='bot[bot]'
BOT_EMAIL='1+bot[bot]@users.noreply.github.com'
CREDENTIAL_HELPER="/nonexistent/helper"
sub, *args = sys.argv[1:]
open(os.environ["GHPR_LOG"], "a").write(" ".join([sub, *args]) + "\n")
def die(why):
    sys.exit("gh-pr: REFUSED: " + why)
def git(*args):
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE,
                          text=True).stdout
allowed = os.environ.get("GHPR_ALLOWED", "demo")
if os.environ.get("GHPR_FAIL") == sub:
    die("injected " + sub)
if sub == "start":
    if args[0] != allowed:
        die("'%s' is not an allowed repo" % args[0])
    os.chdir(os.path.join(os.environ["GH_PR_SRC"], args[0]))
    git("fetch", "--prune", "--quiet", "origin")
    git("switch", "--quiet", "--no-track", "-c", args[1], "origin/main")
    pathlib.Path(".git/HERMES_PR_BRANCH").write_text(args[1])
else:
    if "GH_PR_REPO" in os.environ:
        die("GH_PR_REPO is set")
    if os.getcwd() != os.path.join(os.environ["GH_PR_SRC"], allowed):
        die("cannot infer repo")
    branch = pathlib.Path(".git/HERMES_PR_BRANCH").read_text()
if sub == "commit":
    if (git("config", "user.name").strip(), git("config", "user.email").strip()) != (
            BOT_NAME, BOT_EMAIL):
        die("commit identity")
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        die("nothing staged")
    git("commit", "--quiet", "-m", " ".join(args))
if sub == "push":
    helpers = git("config", "--get-all", "credential.helper").split("\n")[:-1]
    if "" in helpers:
        helpers = helpers[len(helpers) - helpers[::-1].index(""):]
    if helpers != [CREDENTIAL_HELPER]:
        die("credential.helper resolves to %s" % helpers)
    git("push", "--quiet", "origin", "HEAD:refs/heads/" + branch)
if sub == "pr":
    pathlib.Path(os.environ["GHPR_LOG"] + ".body").write_text(
        pathlib.Path(args[0]).read_text())
    if "GHPR_NO_URL" not in os.environ:
        print("https://github.com/jnovack/demo/pull/7")
if os.environ.get("GHPR_KILL") == sub:
    os.kill(os.getppid(), signal.SIGKILL)
if os.environ.get("GHPR_LOSE") == sub:
    sys.exit("error: connection reset")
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
        self.origin, self.gh_pr_log = top / "origin.git", top / "gh-pr.log"
        self.worktrees = top / "worktrees"
        self.gh_pr = self.host / ".hermes/skills/github-pr/scripts/gh-pr"
        self.gh_pr.parent.mkdir(parents=True)
        self.gh_pr.write_text(FAKE_GH_PR)
        self.gh_pr.chmod(0o755)
        # No inherited GIT_*: one could point these commands at a real repo, or
        # give the host's commits an identity of its own.
        self.env = dict(
            {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GH"))},
            PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            HOME=str(top), HOST_HOME=str(self.host), BOARD_DB=str(self.db),
            SSH_LOG=str(self.ssh_log), SYSTEMD_LOG=str(top / "systemd.log"),
            GHPR_LOG=str(self.gh_pr_log),
            TODO_BOARD_CONFIG=str(self.config), TODO_BOARD_INTERVAL="0",
            TODO_BOARD_WORKTREES=str(self.worktrees),
            GIT_CONFIG_GLOBAL=str(self.git_config("gitconfig", self.origin)),
            GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")
        self.configure(repos=[str(self.repo)], hermes=str(bin_dir / "hermes"))
        todos = self.repo / ".local" / "todos"
        todos.mkdir(parents=True)
        (self.repo / ".gitignore").write_text(".local/\n*.log\n")
        (self.repo / "keep.txt").write_text("kept\n")
        (todos / f"{ID}.plan.md").write_text(PLAN)
        self.git("init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git("init", "-q", "-b", "main")
        self.set_origin("git@github.com:jnovack/demo.git")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("push", "-q", "origin", "main")

    def git_config(self, name, target):
        """A global git config that sends the GitHub URLs to `target`."""
        path = self.repo.parent / name
        urls = "".join(f"\tinsteadOf = {url}\n" for url in (
            "https://github.com/jnovack/demo", "https://github.com/jnovack/demo.git",
            "git@github.com:jnovack/demo.git", "git@github.com:JNovack/demo.git"))
        path.write_text(f'[url "{target}"]\n{urls}'
                        "[user]\n\tname = t\n\temail = t@t\n"
                        "[commit]\n\tgpgsign = false\n"
                        "[credential]\n\thelper = /nonexistent/global\n")
        return path

    def set_origin(self, url):
        self.git("config", "remote.origin.url", url)

    def configure(self, **extra):
        self.config.write_text(json.dumps(dict(
            {"ssh": "me@host", "default_model": "big",
             "default_provider": "lmstudio"}, **extra)))

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env,
                              check=True, stdout=subprocess.PIPE, text=True).stdout

    def run_board(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(RUN), *args], cwd=cwd or self.repo,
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
        return next((self.host / "todo-board").glob("*/demo"))

    def gate(self, check=True):
        """Run the host gate until it stops; returns its state."""
        key = self.work().parent.name
        subprocess.run([sys.executable, str(RUN), "remote", "gate", key],
                       env=dict(self.env, HOME=str(self.host)), check=check,
                       timeout=30)
        return json.loads((self.work().parent / "state.json").read_text())

    def release(self):
        self.ok("push", ID)
        self.ok("release", ID)

    # -- off means no network --------------------------------------------

    def assert_off(self):
        self.assertIn("board: off", self.ok("status"))
        for command in ("push", "release", "results", "changes", "worktree", "close",
                        "drop"):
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

    def test_a_card_gets_90_minutes_a_run(self):
        # A local model can spend most of a run in generation gaps of 15
        # minutes or more.
        self.ok("push", ID)
        log = Path(self.env["SYSTEMD_LOG"]).read_text()
        self.assertEqual(log.count("--max-runtime 90m "), 2, log)

    def test_the_chain_deadline_covers_every_run_of_every_card(self):
        board = load_board()
        one_card = 2 * 90 * 60 + board.VERIFY_TIMEOUT
        self.assertEqual(board.chain_limit(1), one_card)
        self.assertEqual(board.chain_limit(10), 10 * one_card)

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
        self.workers(GOOD, GOOD)
        self.release()
        self.assertIsNone(self.board()["t_2"]["assignee"])
        state = self.gate()
        self.assertEqual(state["chain"], "passed")
        self.assertEqual(self.board()["t_2"]["assignee"], "default")
        self.assertEqual(state["cards"][0]["seconds"], 30)

    def test_gate_stops_on_a_false_done(self):
        self.release()
        self.set_status("t_1", "done")
        head = self.head()
        state = self.gate()
        self.assertEqual(self.head(), head)
        self.assertEqual(state["chain"], "failed")
        self.assertIsNone(self.board()["t_2"]["assignee"])
        self.assertIn("verify failed", self.board()["t_1"]["comment"])

    def test_gate_stops_when_exit_is_zero_but_expect_does_not_match(self):
        self.release()
        (self.work() / "one.txt").write_text("no tests ran\n")
        self.set_status("t_1", "review")
        head = self.head()
        self.assertEqual(self.gate()["chain"], "failed")
        self.assertEqual(self.head(), head)

    def test_gate_stops_on_a_blocked_card(self):
        self.release()
        self.set_status("t_1", "blocked")
        state = self.gate()
        self.assertEqual(state["chain"], "blocked")
        self.assertIsNone(self.board()["t_2"]["assignee"])

    # -- helpers for the failure cases -------------------------------------

    def faults(self, rules):
        """{regex over "<verb> <args>": how many matching calls fail, or
        [how many pass first, how many then fail]}. A leading "after " lets the
        call take effect before it fails."""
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

    def workers(self, *jobs):
        """What each card's worker does when it is assigned: a dict of files to
        write (None deletes), a shell command, a pair of both, or GOOD."""
        entries = {}
        for n, job in enumerate(jobs, 1):
            if job is GOOD:
                job = {("one.txt", "two.txt")[n - 1]: ("one\n", "two\n")[n - 1]}
            files, command = job if isinstance(job, tuple) else (
                ({}, job) if isinstance(job, str) else (job, ""))
            entries[n] = {"files": files, "run": command}
        Path(f"{self.db}.worker").write_text(json.dumps(entries))

    def set_verify(self, n, command):
        name = ("one", "two")[n - 1]
        self.plan().write_text(self.plan().read_text().replace(
            f"- verify: `cat {name}.txt`", f"- verify: `{command}`"))

    def head(self, cwd=None):
        return self.git("rev-parse", "HEAD", cwd=cwd or self.work()).strip()

    def commits(self, cwd=None, ref="HEAD"):
        """[[subject, author, *files]] of what the branch adds, oldest first."""
        log = self.git("log", "--reverse", "--name-only", "--format=%x00%s%n%an <%ae>",
                       f"main..{ref}", cwd=cwd or self.work())
        return [[line for line in entry.splitlines() if line]
                for entry in log.split("\0")[1:]]

    def on_origin(self, branch=BRANCH):
        return bool(self.git("branch", "--list", branch, cwd=self.origin).strip())

    def gh_pr_calls(self, sub):
        lines = self.gh_pr_log.read_text().splitlines()
        return [line for line in lines if line.split()[0] == sub]

    def verdicts(self, state):
        return [c["verify_result"] for c in state["cards"]]

    # -- gate: Hermes failures --------------------------------------------

    def test_gate_retries_a_failed_assign(self):
        self.workers(GOOD, GOOD)
        self.release()
        self.faults({"^assign t_2": 1})
        self.assertEqual(self.gate()["chain"], "passed")
        self.assertEqual(self.board()["t_2"]["assignee"], "default")
        self.assertEqual(len(self.commits()), 2)

    def test_an_assign_that_keeps_failing_keeps_the_commit_and_its_pass(self):
        self.workers(GOOD, GOOD)
        self.release()
        self.faults({"^assign t_2": 99})
        state = self.gate()
        self.assertEqual(state["chain"], "error")
        self.assertEqual(self.verdicts(state), ["pass", "pending"])
        self.assertEqual(len(self.commits()), 1)
        self.assertFalse(self.on_origin())

    def count_card_1_verifies(self):
        """Make card 1's verify leave a mark outside the tree on every run."""
        self.plan().write_text(PLAN.replace(
            "`cat one.txt`", "`echo ran >> ../verifies; cat one.txt`"))

    def test_an_assign_that_landed_is_not_followed_by_a_second_verify(self):
        # The next worker may already be editing the tree the verify reads.
        self.count_card_1_verifies()
        self.workers(GOOD, GOOD)
        for show_fails_too in (False, True):
            with self.subTest(show_fails_too=show_fails_too):
                self.ok("push", ID)
                self.ok("release", ID)
                _, second = self.live_cards()
                faults = {f"after ^assign {second} default$": 1}
                if show_fails_too:
                    faults[f"^show {second}"] = [1, 1]
                self.faults(faults)
                state = self.gate()
                self.assertEqual(state["chain"], "passed")
                self.assertEqual(self.verdicts(state), ["pass", "pass"])
                runs = (self.work().parent / "verifies").read_text().split()
                self.assertEqual(runs, ["ran"])
                self.assertEqual(len(self.commits()), 2)
                self.ok("drop", ID)
                self.git("push", "-q", "origin", "--delete", BRANCH)

    def test_a_failed_comment_never_turns_a_failed_chain_into_passed(self):
        self.workers(GOOD, {})  # two.txt is missing
        self.release()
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

    def test_a_process_verify_leaves_running_cannot_reach_a_later_commit(self):
        self.set_verify(1, "(sleep 1; echo x > late.txt) >/dev/null 2>&1 & cat one.txt")
        self.workers(GOOD, ({"two.txt": "two\n"}, "sleep 2"))
        self.release()
        self.assertEqual(self.gate()["chain"], "passed")
        self.assertEqual(self.commits()[1][2:], ["two.txt"])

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
        self.plan().write_text(PLAN.replace("feat: first", "feat: new first"))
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
                ("### Card 1: feat: first", "### Card 1: feat: renamed", "title",
                 f"{ID} 1/2: feat: renamed"),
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

    # -- close and drop ----------------------------------------------------

    def finish(self):
        self.workers(GOOD, GOOD)
        self.release()
        self.assertEqual(self.gate()["chain"], "passed")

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
        plan.write_text(text.replace("feat: first", "feat: new first"))
        self.ok("release", ID)
        cards = self.board()
        self.assertEqual({cards[c]["status"] for c in first}, {"archived"})
        live = [c for c in cards.values() if c["status"] != "archived"]
        self.assertEqual([bool(c.get("assignee")) for c in live], [True, False])

    def test_release_pushes_a_plan_that_was_never_pushed(self):
        self.ok("release", ID)
        self.assertEqual(len(self.board()), 2)

    def test_close_archives_the_cards_and_removes_the_host_copy(self):
        self.finish()
        self.set_status("t_1", "running")  # Hermes's reviewer holds it
        (self.host / "todo-board" / "todo-board").write_text("stale copy")
        self.ok("close", ID)
        self.assertEqual({c["status"] for c in self.board().values()}, {"archived"})
        log = self.log()  # done first, so the verdict is on the card
        self.assertLess(log.rindex("hermes complete"), log.index("hermes archive"))
        self.assertEqual(list((self.host / "todo-board").glob("*/demo")), [])
        self.assertFalse(
            (self.repo / ".local" / "todos" / f"{ID}.board.json").exists())

    # -- on only for our GitHub repos --------------------------------------

    def test_an_origin_gh_pr_does_not_serve_means_no_connection(self):
        self.git("config", "--unset", "remote.origin.url")
        self.assert_off()
        for url in ("git@gitlab.com:jnovack/demo", "https://github.com/someone/demo",
                    "https://github.com.evil.example/jnovack/demo",
                    "https://github.com/jnovack/demo/extra",
                    "git@github.com:jnovack/..", "https://github.com/jnovack/."):
            with self.subTest(url=url):
                self.set_origin(url)
                self.assert_off()
        self.set_origin("https://me:s3cret@github.com/jnovack/demo")
        self.assert_off()
        self.assertNotIn("s3cret", self.ok("status"))

    def test_every_form_of_our_github_origin_turns_the_board_on(self):
        for url in ("git@github.com:jnovack/demo.git", "ssh://git@github.com/jnovack/demo",
                    "https://github.com/jnovack/demo", "https://github.com/jnovack/demo.git",
                    "https://github.com/TicklemeOzmo/demo/"):
            with self.subTest(url=url):
                self.set_origin(url)
                self.assertEqual(self.ok("status"), "board: on\n")
                self.assertEqual(load_board().github_repo(self.repo)[1], "demo")

    # -- release: what is cloned is what was approved ----------------------

    def assert_release_refused(self, reason):
        proc = self.run_board("release", ID)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn(reason, proc.stderr)
        self.assertEqual({c["assignee"] for c in self.board().values()}, {None})
        self.assertEqual(list((self.host / "todo-board").glob("*/")), [])

    def test_release_refuses_a_head_that_is_not_on_origin(self):
        self.ok("push", ID)
        self.git("commit", "-q", "--allow-empty", "-m", "local")
        self.assert_release_refused("is not origin's main")

    def test_release_refuses_when_origin_is_ahead(self):
        self.ok("push", ID)
        self.git("commit", "-q", "--allow-empty", "-m", "theirs")
        self.git("push", "-q", "origin", "main")
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assert_release_refused("is not origin's main")

    def test_release_refuses_a_branch_that_is_already_on_origin(self):
        self.ok("push", ID)
        self.git("push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}")
        self.assert_release_refused(f"{BRANCH} already exists")

    def test_release_builds_in_a_fresh_clone_that_gh_pr_accepts(self):
        self.set_origin("git@github.com:JNovack/demo.git")
        self.env["GH_PR_REPO"] = "terraform"
        self.workers(GOOD, GOOD)
        self.ok("push", ID)
        key = json.loads(self.board_path().read_text())["key"]
        stale = self.host / "todo-board" / key / "stale"
        stale.parent.mkdir()
        stale.write_text("from an earlier chain\n")
        self.ok("release", ID)
        self.assertFalse(stale.exists())
        clone = self.host / "todo-board" / key / "demo"
        self.assertEqual(self.work(), clone)
        self.assertFalse(clone.is_relative_to(self.host / "src"))

        def config(name):
            return self.git("config", "--local", "--get-all", name,
                            cwd=clone).split("\n")[:-1]
        self.assertEqual(config("remote.origin.url"), ["https://github.com/jnovack/demo"])
        self.assertEqual(config("credential.helper"), ["", "/nonexistent/helper"])
        self.assertEqual(config("credential.useHttpPath"), ["true"])
        self.assertEqual(f"{config('user.name')[0]} <{config('user.email')[0]}>", BOT)
        self.assertEqual(self.git("branch", "--show-current", cwd=clone).strip(), BRANCH)
        self.assertEqual({c["workspace"] for c in self.board().values()}, {f"dir:{clone}"})
        record = json.loads(self.board_path().read_text())
        self.assertEqual((record["branch"], record["baseline"]),
                         (BRANCH, self.head(self.repo)))
        self.assertEqual(self.gate()["chain"], "passed")

    def test_a_release_that_cannot_clone_assigns_nothing(self):
        moved = self.repo.parent / "moved.git"
        self.git("clone", "-q", "--bare", str(self.origin), str(moved))
        self.git("push", "-q", str(moved), "+" + self.git(
            "commit-tree", "-m", "moved", "HEAD^{tree}").strip() + ":refs/heads/main")
        self.ok("push", ID)

        def unset_email():
            self.gh_pr.write_text(FAKE_GH_PR.replace("BOT_EMAIL=", "OTHER="))
        for name, line, env, arrange in (
                ("repo gh-pr refuses", "gh-pr: REFUSED: 'demo' is not an allowed repo",
                 {"GHPR_ALLOWED": "other"}, None),
                ("clone fails", "git clone: fatal:", {"HOST_GIT_CONFIG": str(
                    self.git_config("missing", self.repo.parent / "none.git"))}, None),
                ("origin moved", "origin moved", {"HOST_GIT_CONFIG": str(
                    self.git_config("moved", moved))}, None),
                ("no BOT_EMAIL", "BOT_EMAIL", {}, unset_email),
                ("no gh-pr", "cannot read gh-pr", {}, self.gh_pr.unlink)):
            with self.subTest(name):
                if arrange:
                    arrange()
                with mock.patch.dict(self.env, env):
                    proc = self.run_board("release", ID)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertIn(line, proc.stderr)
                self.assertEqual({c["assignee"] for c in self.board().values()}, {None})
                self.assertFalse(self.released())

    def test_an_unreleased_record_without_a_clone_is_pushed_again(self):
        self.ok("push", ID)
        for change in ({"format": None}, {"repo": "jnovack/other"}):
            with self.subTest(change):
                old = self.live_cards()
                board = self.board()
                for card in old:
                    board[card]["workspace"] = "dir:/elsewhere/work"
                self.db.write_text(json.dumps(board))
                record = json.loads(self.board_path().read_text())
                self.board_path().write_text(json.dumps(dict(record, **change)))
                self.ok("release", ID)
                self.assertEqual({self.board()[c]["status"] for c in old}, {"archived"})
                cards = list(self.live_cards().values())
                self.assertEqual([c["workspace"] for c in cards], [f"dir:{self.work()}"] * 2)
                self.assertEqual([c["assignee"] for c in cards], ["default", None])
                record = json.loads(self.board_path().read_text())
                self.board_path().write_text(json.dumps(dict(record, released=False)))

    def test_a_released_record_without_a_clone_can_only_be_dropped(self):
        self.ok("push", ID)
        record = json.loads(self.board_path().read_text())
        del record["format"], record["repo"]
        self.board_path().write_text(json.dumps(dict(record, released=True)))
        chain = self.host / "todo-board" / record["key"]
        (chain / "work").mkdir(parents=True)
        (chain / "state.json").write_text(json.dumps({"chain": "passed", "cards": []}))
        self.ssh_log.unlink()
        for command in ("release", "results", "changes", "close"):
            proc = self.run_board(command, ID)
            self.assertEqual(proc.returncode, 2, command)
            self.assertIn(f"todo-board drop {ID}", proc.stderr)
        self.assertFalse(self.ssh_log.exists())
        self.assertTrue(self.board_path().exists() and (chain / "work").exists())
        self.ok("drop", ID)
        self.assertEqual(self.live_cards(), {})
        self.assertFalse(chain.exists() or self.board_path().exists())

    # -- gate: one commit per card, then one PR ----------------------------

    def test_a_chain_is_one_commit_per_card_and_one_pull_request(self):
        self.workers(GOOD, GOOD)
        self.release()
        self.assertNotIn("pr:", self.ok("results", ID))
        state = self.gate()
        self.assertEqual((state["chain"], state.get("pr")), ("passed", PR))
        self.git("fetch", "-q", "origin", BRANCH)
        self.assertEqual(self.commits(self.repo, "FETCH_HEAD"),
                         [["feat: first", BOT, "one.txt"], ["feat: second", BOT, "two.txt"]])
        self.assertEqual((len(self.gh_pr_calls("push")), len(self.gh_pr_calls("pr"))), (1, 1))
        body = Path(f"{self.gh_pr_log}.body").read_text()
        for part in (ID, "feat: first", "`cat one.txt`", "feat: second", "`cat two.txt`"):
            self.assertIn(part, body)
        out = self.ok("results", ID)
        for line in (f"branch: {BRANCH}", f"clone: {self.work()}", f"pr: {PR}"):
            self.assertIn(line + "\n", out)

    def test_nothing_verify_writes_is_ever_committed(self):
        self.set_verify(1, "echo x > junk.txt; echo x > junk.log; echo edited > keep.txt; "
                           "echo x > third.txt; git add third.txt; cat one.txt")
        self.workers(GOOD, {".gitignore": ".local/\n", "two.txt": "two\n"})
        self.release()
        self.assertEqual(self.gate()["chain"], "passed")
        self.assertEqual([c[2:] for c in self.commits()],
                         [["one.txt"], [".gitignore", "two.txt"]])
        self.assertEqual({p.name for p in self.work().iterdir()} - {".git"},
                         {".gitignore", "keep.txt", "one.txt", "two.txt"})
        self.assertEqual((self.work() / "keep.txt").read_text(), "kept\n")

    def test_verify_leftovers_that_cannot_be_removed_end_the_chain(self):
        # A retry would stage them.
        self.set_verify(1, "mkdir d; echo x > d/x; chmod 500 d; cat one.txt")
        self.workers(GOOD, GOOD)
        self.release()
        state = self.gate()
        (self.work() / "d").chmod(0o700)
        self.assertEqual(state["chain"], "error")
        self.assertEqual(self.commits(), [])

    def test_a_card_that_changed_nothing_fails(self):
        self.plan().write_text(PLAN.replace("`cat one.txt`", "`cat keep.txt`")
                               .replace("`^one$`", "`^kept$`"))
        self.workers({}, GOOD)
        self.release()
        head = self.head()
        state = self.gate()
        self.assertEqual(state["chain"], "failed")
        self.assertIn("nothing to commit", state["reason"])
        self.assertEqual(self.head(), head)
        self.assertEqual(self.gh_pr_calls("push"), [])

    def test_git_run_by_a_worker_or_by_verify_ends_the_chain(self):
        one = {"one.txt": "one\n"}
        committed, switched = "a commit the gate did not make", f"not on {BRANCH}"
        for name, worker, verify, reason in (
                ("commit", ({}, "echo x > a.txt; git add a.txt; git commit -qm mine; "
                                "echo one > one.txt"), None, committed),
                ("switch", (one, "git switch -qc other"), None, switched),
                ("detach", (one, "git checkout -q --detach"), None, switched),
                ("verify commits", one, "git commit --allow-empty -qm x; cat one.txt",
                 committed),
                ("verify switches", one, "git switch -qc other; cat one.txt", switched)):
            with self.subTest(name):
                self.forget()
                self.plan().write_text(PLAN)
                if verify:
                    self.set_verify(1, verify)
                self.workers(worker, GOOD)
                self.ok("release", ID)
                state = self.gate()
                self.assertEqual(state["chain"], "failed")
                self.assertIn(reason, state["reason"])
                self.assertEqual(self.gh_pr_calls("commit"), [])
                self.assertEqual(self.gh_pr_calls("push"), [])
                self.assertIsNone(list(self.live_cards().values())[1]["assignee"])

    # -- gate: a git action is never repeated ------------------------------

    def forget(self):
        """Remove what an earlier subtest's chain left, however it ended."""
        if self.board_path().exists():
            self.ok("drop", ID)
        if self.on_origin():
            self.git("push", "-q", "origin", "--delete", BRANCH)
        for path in (self.gh_pr_log, self.db):
            path.unlink(missing_ok=True)

    def rebuild(self):
        """Release a chain with good workers."""
        self.forget()
        self.workers(GOOD, GOOD)
        self.ok("release", ID)

    def test_a_refused_gh_pr_call_ends_the_chain_with_its_line(self):
        for sub, commits in (("commit", 0), ("push", 2), ("pr", 2)):
            with self.subTest(sub):
                self.rebuild()
                with mock.patch.dict(self.env, GHPR_FAIL=sub):
                    state = self.gate()
                self.assertEqual(state["chain"], "error")
                self.assertIn(f"gh-pr: REFUSED: injected {sub}", state["reason"])
                self.assertEqual(len(self.gh_pr_calls(sub)), 1)
                self.assertEqual(len(self.commits()), commits)

    def test_a_pr_with_no_url_is_not_reported_as_open(self):
        self.rebuild()
        with mock.patch.dict(self.env, GHPR_NO_URL="1"):
            state = self.gate()
        self.assertEqual(state["chain"], "error")
        self.assertIn("no PR URL", state["reason"])
        out = self.ok("results", ID)
        self.assertNotIn("pr:", out)
        self.assertIn("a PR may be", out)

    def test_an_action_with_an_unknown_outcome_is_not_repeated(self):
        # LOSE: gh-pr acts and its reply is lost. KILL: the gate dies there.
        for how in ("GHPR_LOSE", "GHPR_KILL"):
            for sub, commits, unknown in (
                    ("commit", 1, None), ("push", 2, f"{BRANCH} may be on GitHub"),
                    ("pr", 2, f"{BRANCH} is on GitHub, and a PR may be")):
                with self.subTest(how=how, sub=sub):
                    self.rebuild()
                    with mock.patch.dict(self.env, {how: sub}):
                        self.gate(check=how == "GHPR_LOSE")
                    calls = self.gh_pr_log.read_text()
                    state = self.gate()
                    self.assertEqual(state["chain"], "error")
                    self.assertEqual(self.gh_pr_log.read_text(), calls)
                    self.assertEqual(len(self.gh_pr_calls(sub)), 1)
                    self.assertEqual(len(self.commits()), commits)
                    second = list(self.live_cards().values())[1]
                    self.assertEqual(second["assignee"], "default" if commits == 2 else None)
                    results, dropped = self.ok("results", ID), self.ok("drop", ID)
                    for out in (results, dropped):
                        if unknown:
                            self.assertIn(unknown, out)
                        else:
                            self.assertNotIn("GitHub", out)

    def test_a_failure_before_the_push_never_reaches_gh_pr(self):
        self.rebuild()
        (self.work().parent / "pr-body.md").mkdir()
        self.assertEqual(self.gate()["chain"], "error")
        self.assertEqual(self.gh_pr_calls("push") + self.gh_pr_calls("pr"), [])

    def test_a_finished_chain_does_nothing_when_its_gate_restarts(self):
        for fail, chain in (("", "passed"), ("push", "error")):
            with self.subTest(chain):
                self.rebuild()
                with mock.patch.dict(self.env, GHPR_FAIL=fail):
                    self.assertEqual(self.gate()["chain"], chain)
                before = self.gh_pr_log.read_text(), self.log()
                self.assertEqual(self.gate()["chain"], chain)
                self.assertEqual((self.gh_pr_log.read_text(), self.log()), before)

    # -- changes: what a switch to the branch would do here ----------------

    def built(self, *names):
        """Put a branch that adds these files on origin; returns its tip."""
        clone = self.work()
        for name in names:
            path = clone / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("built\n")
        self.git("add", "-Af", cwd=clone)
        self.git("commit", "-qm", "built", cwd=clone)
        self.git("push", "-qf", "origin", f"HEAD:refs/heads/{BRANCH}", cwd=clone)
        return self.head(clone)

    def test_changes_names_what_needs_approval(self):
        self.release()
        base = self.head(self.repo)
        tip = self.built("a.py")
        self.assertEqual(self.ok("changes", ID).splitlines(), [
            f"baseline: {base}", f"branch: {BRANCH}", "default: main", f"tip: {tip}",
            "changed: a.py"])
        config = (".claude/s.json", "sub/CLAUDE.md", "Agents.MD", ".clinerules",
                  ".MCP.json", ".vscode/x", ".envrc", ".codex/c")
        self.built(*config)
        out = self.ok("changes", ID).splitlines()[4:]
        self.assertEqual(sorted(out), sorted(
            ["changed: a.py", *(f"approve: {name}" for name in config)]))

    def test_changes_shows_a_control_character_escaped(self):
        self.release()
        self.built("a\nchanged: b\x1b.py", " .envrc")
        self.assertIn("changed: a\\nchanged: b\\x1b.py\n", self.ok("changes", ID))
        self.assertIn("changed:  .envrc\n", self.ok("changes", ID))

    def assert_changes_refused(self, reason):
        proc = self.run_board("changes", ID)
        self.assertEqual((proc.returncode, proc.stdout), (2, ""), proc.stderr)
        self.assertIn(reason, proc.stderr)

    def test_changes_refuses_a_branch_it_must_not_switch_to(self):
        self.ok("push", ID)
        self.assert_changes_refused("not released")
        self.ok("release", ID)
        self.assert_changes_refused(f"{BRANCH} is not on origin")
        for name in (".Local/TODO.md", ".local/x"):
            with self.subTest(name):
                self.built(name)
                self.assert_changes_refused("changes .local/")
                self.git("reset", "-q", "--hard", "HEAD~1", cwd=self.work())
        tip = self.built("a.py")
        self.git("branch", BRANCH, "main")
        self.assert_changes_refused("differs from origin's")
        self.git("branch", "-qf", BRANCH, tip)
        self.assertIn("changed: a.py", self.ok("changes", ID))

    def test_changes_screens_what_the_branch_built_even_if_it_landed_here(self):
        self.release()
        self.built(".envrc")
        (self.repo / ".envrc").write_text("built\n")
        self.git("add", "-f", ".envrc")
        self.git("commit", "-qm", "landed")
        self.git("push", "-q", "origin", "main")
        self.assertIn("approve: .envrc\n", self.ok("changes", ID))

    def test_changes_lists_only_what_the_branch_built(self):
        # Nothing here is switched, so what landed here since release stays.
        self.release()
        self.built("a.py")
        (self.repo / ".envrc").write_text("landed\n")
        self.git("add", "-f", ".envrc")
        self.git("commit", "-qm", "landed")
        self.git("push", "-q", "origin", "main")
        self.assertEqual(self.ok("changes", ID).splitlines()[4:], ["changed: a.py"])

    def test_changes_screens_the_commit_it_names_when_origin_moves(self):
        self.release()
        later = self.built("a.py", ".envrc")
        self.git("reset", "-q", "--hard", "HEAD~1", cwd=self.work())
        tip = self.built("a.py")
        self.git("push", "-q", "origin", f"{later}:refs/heads/other", cwd=self.work())
        real = shutil.which("git", path=os.environ["PATH"])
        wrapper = self.repo.parent / "bin" / "git"
        wrapper.write_text(f"""#!/bin/sh
"{real}" "$@" || exit
case " $* " in *" fetch "*)
    exec "{real}" --git-dir "{self.origin}" update-ref "refs/heads/{BRANCH}" {later};;
esac
""")
        wrapper.chmod(0o755)
        out = self.ok("changes", ID)
        wrapper.unlink()
        self.assertEqual(self.git("rev-parse", BRANCH, cwd=self.origin).strip(), later)
        self.assertEqual(out.splitlines()[3:], [f"tip: {tip}", "changed: a.py"])

    # -- the checkpoint's worktree -----------------------------------------

    def screened(self):
        """A built branch that `changes` has listed; returns its tip."""
        self.release()
        tip = self.built("a.py")
        self.ok("changes", ID)
        return tip

    def checkout(self, tip):
        out = self.ok("worktree", ID, tip)
        return Path(out.strip().removeprefix("worktree: "))

    def current_branch(self, cwd=None):
        return self.git("symbolic-ref", "--short", "HEAD", cwd=cwd).strip()

    def test_worktree_checks_out_the_branch_and_leaves_the_main_checkout(self):
        tip = self.screened()
        (self.repo / "keep.txt").write_text("operator edit\n")
        path = self.checkout(tip)
        self.assertEqual(path.parent, self.worktrees)
        self.assertEqual((self.current_branch(path), self.head(path)), (BRANCH, tip))
        self.assertTrue((path / "a.py").is_file())
        self.assertEqual(self.current_branch(), "main")
        self.assertEqual((self.repo / "keep.txt").read_text(), "operator edit\n")
        self.assertEqual((path / ".local" / ".gitignore").read_text(), "*\n")
        self.assertEqual(self.git("status", "--porcelain", cwd=path), "")

    def test_worktree_is_reused_with_its_uncommitted_work(self):
        path = self.checkout(self.screened())
        (path / "a.py").write_text("fix\n")
        self.assertEqual(self.ok("worktree", ID), f"worktree: {path}\n")
        self.assertEqual((path / "a.py").read_text(), "fix\n")

    def test_worktree_comes_back_after_tmp_is_cleared(self):
        tip = self.screened()
        path = self.checkout(tip)
        shutil.rmtree(self.worktrees)
        proc = self.run_board("worktree", ID)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(self.checkout(tip), path)
        self.assertEqual(self.head(path), tip)

    def test_worktree_takes_only_the_screened_tip(self):
        tip = self.screened()
        for args in ((), (self.head(self.repo),), (tip[:12],)):
            with self.subTest(args=args):
                proc = self.run_board("worktree", ID, *args)
                self.assertEqual(proc.returncode, 2, proc.stdout)
                self.assertIn("changes", proc.stderr)
        self.git("branch", BRANCH, "main")
        proc = self.run_board("worktree", ID, tip)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("differs from origin's", proc.stderr)
        self.assertFalse(self.worktrees.exists())

    def test_worktree_refuses_a_link_where_its_directory_goes(self):
        tip = self.screened()
        elsewhere = self.repo.parent / "elsewhere"
        elsewhere.mkdir()
        self.worktrees.symlink_to(elsewhere)
        proc = self.run_board("worktree", ID, tip)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_worktree_needs_a_released_item(self):
        self.ok("push", ID)
        proc = self.run_board("worktree", ID)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("not released", proc.stderr)

    def test_only_worktree_takes_a_second_argument(self):
        for command in ("push", "close", "changes"):
            proc = self.run_board(command, ID, "extra")
            self.assertEqual(proc.returncode, 2, command)
            self.assertIn("Usage: todo-board", proc.stderr)
        self.assertFalse(self.ssh_log.exists())

    def test_close_from_the_worktree_removes_it_and_keeps_the_commits(self):
        path = self.checkout(self.screened())
        (path / "a.py").write_text("fix\n")
        self.git("commit", "-qam", "fix: review", cwd=path)
        fixed = self.head(path)
        proc = self.run_board("close", ID, cwd=path)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"removed worktree {path}", proc.stdout)
        self.assertFalse(path.exists() or self.board_path().exists())
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), fixed)

    def test_close_forgets_a_worktree_that_tmp_lost(self):
        path = self.checkout(self.screened())
        shutil.rmtree(self.worktrees)
        self.ok("close", ID)
        self.assertNotIn(str(path), self.git("worktree", "list"))

    def test_a_branch_switched_to_by_hand_is_used_where_it_is(self):
        tip = self.screened()
        self.git("switch", "-q", "--no-track", "-c", BRANCH, tip)
        self.assertEqual(self.ok("worktree", ID), f"worktree: {self.repo}\n")
        self.ok("close", ID)
        self.assertEqual((self.current_branch(), self.head(self.repo)), (BRANCH, tip))

    def test_close_and_drop_keep_a_worktree_with_uncommitted_work(self):
        for command in ("close", "drop"):
            with self.subTest(command):
                tip = self.screened()
                path = self.checkout(tip)
                (path / "new.py").write_text("unfinished\n")
                out = self.ok(command, ID)
                self.assertIn(f"kept worktree {path}", out)
                self.assertEqual((path / "new.py").read_text(), "unfinished\n")
                self.assertFalse(self.board_path().exists())
                self.git("worktree", "remove", "--force", str(path))
                self.git("branch", "-qD", BRANCH)
                self.git("push", "-q", "origin", f":{BRANCH}")

    # -- drop and close: what stays, and a removal that fails --------------

    def test_drop_says_what_is_still_on_github(self):
        for fail, wanted in (("", (PR, BRANCH)), ("pr", (BRANCH,)), ("push", ())):
            with self.subTest(fail=fail):
                self.rebuild()
                with mock.patch.dict(self.env, GHPR_FAIL=fail):
                    self.gate()
                chain = self.work().parent
                out = self.ok("drop", ID)
                for text in (PR, BRANCH):
                    (self.assertIn if text in wanted else self.assertNotIn)(text, out)
                self.assertFalse(chain.exists())
                self.assertEqual(self.live_cards(), {})

    def test_a_clone_that_cannot_be_removed_keeps_the_record(self):
        for command, verb in (("close", "complete"), ("drop", "archive")):
            with self.subTest(command):
                self.rebuild()
                self.assertEqual(self.gate()["chain"], "passed")
                chain = self.work().parent
                self.work().chmod(0o500)
                proc = self.run_board(command, ID)
                self.work().chmod(0o700)
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertTrue(self.board_path().exists() and chain.exists())
                calls = self.log().count(f"hermes {verb}")
                out = self.ok(command, ID)
                self.assertEqual(self.log().count(f"hermes {verb}"), calls)
                self.assertFalse(chain.exists() or self.board_path().exists())
                if command == "drop":
                    self.assertIn(PR, out)

    # -- titles and commands -----------------------------------------------

    def test_push_takes_only_commit_subjects_as_titles(self):
        for title in ("first", "Feat: x", "feat:x"):
            self.plan().write_text(PLAN.replace("feat: first", title))
            proc = self.run_board("push", ID)
            self.assertEqual(proc.returncode, 2, title)
            self.assertIn("card 1 title", proc.stderr)
        self.assertFalse(self.ssh_log.exists())
        self.plan().write_text(PLAN.replace("feat: first", "fix(a)!: x"))
        self.ok("push", ID)

    def test_pull_is_not_a_command(self):
        proc = self.run_board("pull", ID)  # `todo-board pull`
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Usage: todo-board", proc.stderr)


if __name__ == "__main__":
    unittest.main()
