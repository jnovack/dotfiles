#!/usr/bin/env python3
"""Read-only repository and tracker checks for the Cline TODO skills."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


REFERENCES = Path(__file__).resolve().parent.parent / "references"


class PreflightError(ValueError):
    """The requested repository or TODO cannot be established safely."""


def cells(line):
    return [part.strip() for part in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def read_rows(text):
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        headers = [value.strip("`").lower() for value in cells(line)]
        if not {"id", "status", "summary"}.issubset(headers):
            continue
        if len(headers) != len(set(headers)):
            raise PreflightError("Tracker has duplicate column names.")
        if index + 1 >= len(lines):
            break
        separator = cells(lines[index + 1])
        if len(separator) != len(headers) or not all(
            re.fullmatch(r":?-{3,}:?", value) for value in separator
        ):
            raise PreflightError("Tracker table separator is malformed.")
        rows = []
        seen = set()
        for number, entry in enumerate(lines[index + 2:], start=index + 3):
            if not entry.strip().startswith("|"):
                break
            values = cells(entry)
            if len(values) != len(headers):
                raise PreflightError(f"Malformed tracker row at line {number}.")
            row = dict(zip(headers, values))
            row["id"] = row["id"].strip("`")
            identity = row["id"].casefold()
            if not identity or identity in seen:
                raise PreflightError(f"Empty or ambiguous TODO ID at line {number}.")
            seen.add(identity)
            rows.append(row)
        return rows
    raise PreflightError("No tracker table with ID, Status and Summary columns.")


def inspect(root, requested_id=None, allow_missing=False):
    cwd = Path(root).resolve(strict=True)
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=cwd, env=env,
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise PreflightError(f"Not a Git worktree: {cwd}")
    repository = Path(result.stdout.strip()).resolve(strict=True)
    tracker = repository / ".local" / "TODO.md"
    if not tracker.resolve().is_relative_to(repository):
        raise PreflightError("Tracker resolves outside this worktree; do not switch checkouts.")
    # Absolute reference paths: Cline cannot resolve the skills' relative links.
    report = {"root": str(repository), "tracker": str(tracker),
              "policy": str(REFERENCES / "queue-policy.md"),
              "templates": str(REFERENCES / "templates.md")}
    if not tracker.exists():
        if allow_missing and requested_id is None:
            return dict(report, tracker_exists=False)
        raise PreflightError(
            f"Missing tracker: {tracker}. Stop here; open the intended checkout "
            "or ask the user to establish this worktree's tracker."
        )
    raw = tracker.read_bytes()
    rows = read_rows(raw.decode("utf-8"))
    report.update(tracker_exists=True, tracker_sha256=hashlib.sha256(raw).hexdigest(),
                  row_count=len(rows))
    if requested_id is not None:
        matches = [row for row in rows if row["id"].casefold() == requested_id.casefold()]
        if len(matches) != 1:
            raise PreflightError(f"Unknown TODO ID in this tracker: {requested_id}")
        report.update(requested_id=requested_id, selected=matches[0],
                      sidecars=sidecars(repository, matches[0]["id"]))
    return report


def sidecars(repository, todo_id):
    """Name the item's spec/plan paths so the model never searches for them.

    Cline gives a skill no folder path, so the skills' relative links to the
    queue policy (where these paths are defined) do not resolve; without this
    the model hunts the repo for them (Cline session 1796686850907_8sppo).
    Uses the tracker's canonical ID, not the spelling the user typed.
    """
    todos = repository / ".local" / "todos"
    return {kind: {"path": str(todos / f"{todo_id}.{kind}.md"),
                   "exists": (todos / f"{todo_id}.{kind}.md").is_file()}
            for kind in ("spec", "plan")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=os.getcwd(), help="Session cwd; defaults to cwd")
    parser.add_argument("--id", help="Explicit TODO ID; a unique case-insensitive match is allowed")
    parser.add_argument("--allow-missing-tracker", action="store_true",
                        help="Read-only initialization check for todo-add only")
    args = parser.parse_args()
    try:
        report = inspect(args.root, args.id, args.allow_missing_tracker)
    except (PreflightError, OSError, UnicodeError, subprocess.SubprocessError) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps(dict(ok=True, **report), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
