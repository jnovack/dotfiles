#!/usr/bin/env python3
"""PreToolUse gate: allow `git pull` only in repos the operator listed.

The list is `~/.claude/git-pull-repos`, one entry per line, of two kinds:

    # a repository root: absolute, or starting with `~`
    ~/Source/dotfiles
    # a remote: host/owner/* for all of an owner's repos, or host/owner/repo
    github.com/someone/*

A path entry has no globs and no prefix matching: a repo nested inside a listed
one has its own root and needs its own line. A remote entry trusts a repo only
when EVERY remote URL in its config matches some entry, over https or ssh.
A missing or empty list blocks every pull.

Design choices (the failure modes a naive change would reintroduce):
  * The list lives in the user's home, never in a repo. A repo's own
    `.claude/settings.json` can carry allow rules, so a per-repo grant would
    let an untrusted repo vouch for itself.
  * This replaces a `Bash(git pull *)` deny rule. A deny rule overrides a hook's
    `allow`, so restoring it silently disables this list.
  * Only the exact commands in ALLOWED_COMMANDS are allowed. `git pull <url>`
    would fetch from anywhere, and a compound command would ride along on the
    `allow`. Every other spelling of pull is denied, listed repo or not.
  * Remote trust requires all remotes, not just `origin`: a bare pull follows
    the branch's upstream, which may be any of them. It is also refused when the
    repo config could redirect a URL (`url.*.insteadOf`, `include*`, or a
    branch whose upstream is a raw URL).
  * The repo root is found by looking for `.git` on disk, without running git
    inside a directory that is not yet known to be trusted.
  * It is a guardrail, not a sandbox: `bash -c`, git aliases and scripts that
    call git are not detected.
"""
import json
import os
import re
import shlex
import subprocess
import sys

LIST_PATH = "~/.claude/git-pull-repos"
ALLOWED_COMMANDS = (["git", "pull"], ["git", "pull", "--ff-only"])
# git's global options that take their value as the next word
VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}


def words(command):
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    return list(lexer)


def runs_pull(command):
    try:
        tokens = words(command)
    except ValueError:  # unbalanced quotes: fall back to the cautious match
        return re.search(r"\bgit\b.*\bpull\b", command, re.S) is not None
    for i, token in enumerate(tokens):
        if os.path.basename(token) != "git":
            continue
        rest = iter(tokens[i + 1 :])
        for word in rest:
            if word in VALUE_OPTIONS:
                next(rest, None)
            elif not word.startswith("-"):
                if word == "pull":
                    return True
                break
    return False


def repo_root(path):
    path = os.path.realpath(path)
    while not os.path.exists(os.path.join(path, ".git")):
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent
    return path


def entries():
    try:
        with open(os.path.expanduser(LIST_PATH), encoding="utf-8") as handle:
            lines = [line.strip() for line in handle]
    except OSError:
        return set(), []
    paths, remotes = set(), []
    for line in lines:
        if not line or line.startswith("#"):
            continue
        expanded = os.path.expanduser(line)
        if os.path.isabs(expanded):
            paths.add(os.path.realpath(expanded))
        elif line.count("/") == 2:
            remotes.append(line.lower().split("/"))
    return paths, remotes


def remote_parts(url):
    """[host, owner, repo] for an https or ssh URL, else None."""
    found = re.match(r"(?:https|ssh)://(?:[^/@]*@)?([^/:@]+)(?::\d+)?/(.+)$", url) or (
        None if "://" in url else re.match(r"(?:[\w.-]+@)?([\w.-]+):(?!:)/?(.+)$", url)
    )
    if not found:
        return None
    path = found.group(2).rstrip("/").removesuffix(".git")
    parts = [found.group(1), *path.split("/")]
    if len(parts) != 3 or any(part in ("", ".", "..") for part in parts):
        return None
    return [part.lower() for part in parts]


def config_path(root):
    """The repo's config file, following the `.git` file of a worktree or submodule."""
    git_dir = os.path.join(root, ".git")
    if os.path.isfile(git_dir):
        with open(git_dir, encoding="utf-8") as handle:
            git_dir = os.path.join(root, handle.read().removeprefix("gitdir:").strip())
        common = os.path.join(git_dir, "commondir")
        if os.path.isfile(common):
            with open(common, encoding="utf-8") as handle:
                git_dir = os.path.join(git_dir, handle.read().strip())
    return os.path.join(git_dir, "config")


def remotes_trusted(root, patterns):
    if not patterns:
        return False
    try:
        # `config --file` only parses the file; it runs nothing from the repo
        output = subprocess.run(
            ["git", "config", "--file", config_path(root), "--null", "--list"],
            cwd="/", capture_output=True, text=True, check=True, timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    urls, names, upstreams = [], {"."}, []
    for item in output.split("\0"):
        key, _, value = item.partition("\n")
        if key.startswith(("url.", "include.", "includeif.")):
            return False
        if key.startswith("remote.") and key.endswith(".url"):
            names.add(key[len("remote.") : -len(".url")])
            urls.append(value)
        if key.startswith("branch.") and key.endswith(".remote"):
            upstreams.append(value)
    if not urls or any(name not in names for name in upstreams):
        return False
    return all(
        (parts := remote_parts(url)) is not None
        and any(
            all(want in ("*", got) if i == 2 else want == got
                for i, (want, got) in enumerate(zip(pattern, parts)))
            for pattern in patterns
        )
        for url in urls
    )


def trusted(root):
    paths, patterns = entries()
    return root in paths or remotes_trusted(root, patterns)


def decide(command, cwd):
    """Return (decision, reason), or None to leave the command alone."""
    if not runs_pull(command):
        return None
    root = repo_root(cwd) if cwd else None
    if root is None or not trusted(root):
        return "deny", (
            "Blocked: git pull is allowed only in repositories trusted by "
            + LIST_PATH + " (by path, or with every remote matching), and "
            + (root or cwd or "this directory") + " is not one. Do not work around this with fetch, merge or rebase, and do not "
            "edit the list. Tell the user; they can add an entry."
        )
    try:
        exact = words(command) in ALLOWED_COMMANDS
    except ValueError:
        exact = False
    if not exact:
        return "deny", (
            "Blocked: run exactly `git pull` or `git pull --ff-only` as its own "
            "command, with no other arguments. To pull another listed repo, `cd` "
            "there in a separate call first."
        )
    return "allow", root + " is trusted by " + LIST_PATH


def main():
    try:
        data = json.load(sys.stdin)
        command = data["tool_input"]["command"]
    except Exception:
        return  # fail-open on a malformed payload: no rule allows pull by itself
    result = decide(command, data.get("cwd"))
    if result:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": result[0],
                        "permissionDecisionReason": result[1],
                    }
                }
            )
        )


if __name__ == "__main__":
    main()
