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
ON_BOARD = "on the Kanban board"
HAS_CARDS = "has board cards"


class PreflightError(ValueError):
    """The requested repository or TODO cannot be established safely."""


class NoEligible(PreflightError):
    """Local selection stopped; carries what was skipped and what blocks."""

    def __init__(self, message, details):
        super().__init__(message)
        self.details = details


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


def status_of(row):
    return row["status"].strip("`").casefold()


def plan_lines(path):
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        raise PreflightError("file is missing") from None
    except (OSError, UnicodeError) as error:
        raise PreflightError(str(error)) from None


def plan_frontmatter(path):
    """Return the plain scalar fields of the plan's opening --- block only.

    Body text quotes `local: yes` as an example, so never scan past the block.
    """
    lines = plan_lines(path)
    if not lines or lines[0].strip() != "---":
        raise PreflightError("no frontmatter block")
    fields = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        if line[:1].isspace() or line.startswith("#") or ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        if key == "local" and key in fields:
            raise PreflightError("duplicate local: field")
        fields[key] = value
    raise PreflightError("frontmatter has no closing ---")


def has_cards(path):
    """True when the plan has a cards section, which only the board builds.

    Must match `parse_cards` in `todo-board`: only an unindented triple
    backtick opens or closes a fence, and only `## Cards` outside one counts.
    """
    fence = False
    for line in plan_lines(path):
        if line.startswith("```"):
            fence = not fence
        if not fence and line.startswith("## ") and line.strip() == "## Cards":
            return True
    return False


def local_value(frontmatter):
    """Only the whole word `yes` opts in; anything unclear means no."""
    if "local" not in frontmatter:
        return False, "no field"
    value = frontmatter["local"].strip()
    eligible = value[:3].casefold() == "yes" and value[3:4] in ("", " ", "\u2014")
    return eligible, value


def prerequisites(row):
    cell = row.get("prerequisite", "\u2014").strip()
    if cell in ("", "\u2014"):
        return []
    ids = [part.strip().strip("`").strip() for part in cell.split(",")]
    # Dropping a bad token would declare that dependency met.
    if not all(re.fullmatch(r"[A-Za-z]+-[A-Za-z0-9]+-[0-9]+", one) for one in ids):
        raise PreflightError("malformed Prerequisite cell")
    return ids


def satisfied(repository, rows, todo_id):
    """Retired means gone from the table and archived; neither alone counts."""
    wanted = todo_id.casefold()
    if any(row["id"].casefold() == wanted for row in rows):
        return False
    completed = repository / ".local" / "completed"
    return completed.is_dir() and any(
        "." in entry.name and entry.name.split(".", 1)[0].casefold() == wanted
        and entry.is_file()
        for entry in completed.iterdir()
    )


def implemented_by():
    """Name the running model mechanically: Cline's prompt does not tell it.

    Reads only globalState.json; the data directory also holds secrets.
    """
    override = os.environ.get("CLINE_MODEL_ID")
    if override:
        return override
    directory = os.environ.get("CLINE_DATA_DIR", "").strip()
    try:
        data = Path(directory) if directory else Path.home() / ".cline" / "data"
        state = json.loads((data / "globalState.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, RuntimeError):
        return "unknown"
    if not isinstance(state, dict):
        return "unknown"
    provider = state.get("actModeApiProvider")
    if not isinstance(provider, str) or not provider:
        return "unknown"
    key = "actModeApiModelId"
    for name in state:
        match = re.fullmatch(r"actMode(.+)ModelId", name)
        if match and match.group(1).lower() == provider:
            # An empty provider key must not fall back to a stale generic one.
            key = name
            break
    model = state.get(key)
    if not isinstance(model, str) or not model:
        return "unknown"
    return f"{provider}:{model}"


def uncommitted(repository, env):
    """List changed paths outside .local/, including both ends of a rename."""
    result = subprocess.run(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
        cwd=repository, env=env, capture_output=True, check=False,
    )
    if result.returncode:
        raise PreflightError("git status failed; cannot establish a clean start.")
    records = iter(os.fsdecode(result.stdout).split("\0"))
    paths = []
    for record in records:
        if not record:
            continue
        paths.append(record[3:])
        if "R" in record[:2] or "C" in record[:2]:
            paths.append(next(records))
    return [path for path in paths if not path.startswith(".local/")]


def skip_reason(repository, rows, row):
    todos = repository / ".local" / "todos"
    # A ready item with a board sidecar is on the Kanban board (todo-board).
    if status_of(row) == "ready" and (todos / f"{row['id']}.board.json").is_file():
        return ON_BOARD
    plan = todos / f"{row['id']}.plan.md"
    if not plan.is_file():
        return "no plan file"
    try:
        frontmatter = plan_frontmatter(plan)
        # Cards are sized one at a time, so a carded plan may be too big for one
        # session: it stays the board's whatever its status or local: says.
        if has_cards(plan):
            return HAS_CARDS
        eligible, value = local_value(frontmatter)
    except PreflightError as error:
        return f"plan unreadable: {error}"
    if not eligible:
        return f"local: {value}"
    try:
        needed = prerequisites(row)
    except PreflightError as error:
        return str(error)
    for todo_id in needed:
        if not satisfied(repository, rows, todo_id):
            return f"prerequisite {todo_id} not met"
    return None


def select_local(repository, rows, requested_id=None, env=None):
    wanted = None if requested_id is None else requested_id.casefold()
    blockers = [f"{row['id']} is {status_of(row)}" for row in rows
                if row["id"].casefold() != wanted
                and status_of(row) in ("done", "in progress")]
    # A retry of the item's own failed run expects its uncommitted work.
    retry = any(row["id"].casefold() == wanted and status_of(row) == "in progress"
                for row in rows)
    if not retry:
        blockers += [f"uncommitted change: {path}"
                     for path in uncommitted(repository, env)]
    if blockers:
        return {"selected": None, "skipped": [], "blockers": blockers}
    skipped = []
    for row in rows:
        if wanted is None:
            if status_of(row) != "ready":
                continue
        elif row["id"].casefold() != wanted:
            continue
        if status_of(row) not in ("ready", "in progress"):
            reason = f"status is {status_of(row)}, not ready"
        else:
            reason = skip_reason(repository, rows, row)
        if reason is None:
            return {"selected": row, "skipped": skipped, "blockers": []}
        skipped.append({"id": row["id"], "reason": reason})
    return {"selected": None, "skipped": skipped, "blockers": []}


def refusal(selection, requested_id):
    if selection["blockers"]:
        return f"Blocked: {selection['blockers'][0]}"
    skipped = selection["skipped"]
    if requested_id is None:
        # A skip for the board's sake may hide an item that is marked yes.
        if any(entry["reason"] in (HAS_CARDS, ON_BOARD) for entry in skipped):
            message = "No ready item is eligible for Cline."
        else:
            message = "No ready item is marked local: yes."
    else:
        message = f"{requested_id} is not eligible for Cline: {skipped[0]['reason']}."
    # Only a readable plan's verdict is the operator's to flip.
    if any(entry["reason"].startswith("local: ") for entry in skipped):
        message += " To let Qwen4 take it, set local: yes in its plan at /todo-ready."
    return message


def inspect(root, requested_id=None, allow_missing=False, select=None):
    if select and allow_missing:
        raise PreflightError("--select cannot be combined with --allow-missing-tracker.")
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
    if select == "local":
        canonical = report["selected"]["id"] if requested_id is not None else None
        selection = select_local(repository, rows, canonical, env)
        report.pop("sidecars", None)
        report.update(selection, implemented_by=implemented_by())
        if selection["selected"] is None:
            raise NoEligible(refusal(selection, canonical),
                             {key: selection[key] for key in ("skipped", "blockers")})
        report["sidecars"] = sidecars(repository, selection["selected"]["id"])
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
    parser.add_argument("--select", choices=["local"],
                        help="Select an item Cline may implement (plan says local: yes)")
    args = parser.parse_args()
    try:
        report = inspect(args.root, args.id, args.allow_missing_tracker, args.select)
    except NoEligible as error:
        print(json.dumps(dict(ok=False, error=str(error), **error.details)))
        return 2
    except (PreflightError, OSError, UnicodeError, subprocess.SubprocessError) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps(dict(ok=True, **report), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
