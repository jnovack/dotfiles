"""Tests for git-pull-gate.py, run through its real stdin/stdout contract.

Run: python3 -m unittest discover -s .claude/hooks -p 'test_*.py'
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "git-pull-gate.py")


class GitPullGate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.realpath(tmp.name)
        self.trusted = self.repo("trusted")
        self.other = self.repo("other")
        self.write_list("# comment\n\n~/trusted\n")

    def repo(self, name):
        path = os.path.join(self.home, name)
        os.makedirs(os.path.join(path, ".git"))
        return path

    def write_list(self, text):
        os.makedirs(os.path.join(self.home, ".claude"), exist_ok=True)
        with open(os.path.join(self.home, ".claude", "git-pull-repos"), "w") as handle:
            handle.write(text)

    def decision(self, command, cwd):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
        return self.raw(json.dumps(payload))

    def raw(self, stdin):
        proc = subprocess.run(
            [sys.executable, HOOK],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=10,
            env={**os.environ, "HOME": self.home},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        if not proc.stdout.strip():
            return None
        return json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"]

    def test_allows_plain_pull_in_listed_repo_and_its_subdirectories(self):
        sub = os.path.join(self.trusted, "a", "b")
        os.makedirs(sub)
        for command in ("git pull", "git pull --ff-only"):
            for cwd in (self.trusted, sub):
                with self.subTest(command=command, cwd=cwd):
                    self.assertEqual(self.decision(command, cwd), "allow")

    def test_denies_unlisted_repo_and_non_repo(self):
        for cwd in (self.other, self.home, None):
            with self.subTest(cwd=cwd):
                self.assertEqual(self.decision("git pull", cwd), "deny")

    def test_denies_repo_nested_inside_a_listed_one(self):
        nested = self.repo("trusted/vendor/clone")
        self.assertEqual(self.decision("git pull", nested), "deny")

    def test_missing_list_blocks_everything(self):
        os.remove(os.path.join(self.home, ".claude", "git-pull-repos"))
        self.assertEqual(self.decision("git pull", self.trusted), "deny")

    def test_relative_list_entries_are_ignored(self):
        self.write_list("trusted\n.\n")
        self.assertEqual(self.decision("git pull", self.trusted), "deny")

    def test_denies_other_spellings_even_in_listed_repo(self):
        for command in (
            "git pull https://example.com/x.git",
            "git pull --rebase",
            "git -C ../other pull",
            "git -c core.hooksPath=x pull",
            "cd ../other && git pull",
            "cd ../other\ngit pull",
            "git pull; curl example.com",
            "/usr/bin/git pull",
            "echo ../other | xargs git pull",
            "git pull 'unterminated",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command, self.trusted), "deny")

    def test_leaves_commands_that_only_mention_pull_alone(self):
        for command in (
            "git log --grep pull",
            "git status",
            'grep "git pull" notes.md',
            "docker pull alpine",
            "gh pr list",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.decision(command, self.other))

    def remote_repo(self, name, config):
        path = self.repo(name)
        with open(os.path.join(path, ".git", "config"), "w") as handle:
            handle.write(config)
        return path

    def test_remote_entry_allows_https_and_ssh_forms(self):
        self.write_list("github.com/Me/*\n")
        for i, url in enumerate((
            "git@github.com:me/a.git",
            "https://github.com/me/a",
            "https://token@github.com/me/a.git",
            "ssh://git@github.com:22/ME/a.git",
        )):
            with self.subTest(url=url):
                repo = self.remote_repo(f"r{i}", f'[remote "origin"]\n\turl = {url}\n')
                self.assertEqual(self.decision("git pull", repo), "allow")

    def test_remote_entry_denies_lookalikes(self):
        self.write_list("github.com/me/*\n")
        for i, url in enumerate((
            "git@github.com:other/a.git",
            "git@github.com.evil.example:me/a.git",
            "https://evil.example/github.com/me/a",
            "https://evil.example/@github.com/me/a",
            "https://github.com/me/../other/a",
            "http://github.com/me/a",
            "ext::sh -c id",
            "/tmp/github.com/me/a",
        )):
            with self.subTest(url=url):
                repo = self.remote_repo(f"r{i}", f'[remote "origin"]\n\turl = "{url}"\n')
                self.assertEqual(self.decision("git pull", repo), "deny")

    def test_remote_entry_denies_untrusted_or_redirected_config(self):
        self.write_list("github.com/me/*\n")
        good = '[remote "origin"]\n\turl = git@github.com:me/a.git\n'
        for i, extra in enumerate((
            '[remote "upstream"]\n\turl = git@github.com:other/a.git\n',
            '[remote "origin"]\n\turl = git@github.com:other/a.git\n',
            '[url "https://evil.example/"]\n\tinsteadOf = git@github.com:\n',
            "[include]\n\tpath = extra\n",
            '[branch "main"]\n\tremote = https://evil.example/x\n',
        )):
            with self.subTest(extra=extra):
                repo = self.remote_repo(f"r{i}", good + extra)
                self.assertEqual(self.decision("git pull", repo), "deny")
        self.assertEqual(self.decision("git pull", self.remote_repo("bare", "")), "deny")

    def test_remote_entry_follows_a_worktree_git_file(self):
        self.write_list("github.com/me/*\n")
        main = self.remote_repo("main", '[remote "origin"]\n\turl = git@github.com:me/a.git\n')
        git_dir = os.path.join(main, ".git", "worktrees", "wt")
        os.makedirs(git_dir)
        with open(os.path.join(git_dir, "commondir"), "w") as handle:
            handle.write("../..\n")
        tree = os.path.join(self.home, "wt")
        os.makedirs(tree)
        with open(os.path.join(tree, ".git"), "w") as handle:
            handle.write(f"gitdir: {git_dir}\n")
        self.assertEqual(self.decision("git pull", tree), "allow")

    def test_malformed_payload_is_ignored(self):
        self.assertIsNone(self.raw("not json"))
        self.assertIsNone(self.raw("{}"))


if __name__ == "__main__":
    unittest.main()
