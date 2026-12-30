"""Exercise identity checks without changing a user's repository or tracker."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from preflight import inspect, main, NoEligible, PreflightError, uncommitted


TRACKER = """# TODO

| Summary | Status | ID | Priority |
| --- | --- | --- | --- |
| Verify CI action pins | raw | CI-ACTIONS-01 | P2 |
| Unrelated work | planned | TASK-LIVEVERIFY-01 | P2 |
"""

CARDED = "## Cards\n\n### Card 1: x\n"


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "repo"
        self.root.mkdir()
        subprocess.run(["git", "init", "--quiet"], cwd=self.root, check=True)
        self.tracker = self.root / ".local" / "TODO.md"
        self.tracker.parent.mkdir()
        self.tracker.write_text(TRACKER)

    def test_named_columns_and_unique_case_match(self):
        before = self.tracker.read_bytes()
        report = inspect(self.root, "CI-aCTIONS-01")
        self.assertEqual(report["selected"]["id"], "CI-ACTIONS-01")
        self.assertEqual(report["selected"]["status"], "raw")
        self.assertEqual(report["tracker_sha256"], hashlib.sha256(before).hexdigest())
        self.assertEqual(self.tracker.read_bytes(), before)

    def test_sidecar_paths_use_canonical_id_and_report_existence(self):
        # Guards FIX-TODOPATH-01: the model must get the spec/plan paths from
        # preflight instead of searching the repository for them.
        todos = self.root / ".local" / "todos"
        todos.mkdir()
        (todos / "CI-ACTIONS-01.spec.md").write_text("spec\n")
        sidecars = inspect(self.root, "ci-actions-01")["sidecars"]
        base = self.root.resolve() / ".local" / "todos"
        self.assertEqual(sidecars["spec"], {"path": str(base / "CI-ACTIONS-01.spec.md"),
                                            "exists": True})
        self.assertEqual(sidecars["plan"], {"path": str(base / "CI-ACTIONS-01.plan.md"),
                                            "exists": False})
        self.assertFalse((base / "CI-ACTIONS-01.plan.md").exists())

    def test_missing_todos_directory_reports_sidecars_absent(self):
        sidecars = inspect(self.root, "CI-ACTIONS-01")["sidecars"]
        self.assertFalse(sidecars["spec"]["exists"])
        self.assertFalse(sidecars["plan"]["exists"])
        self.assertFalse((self.root / ".local" / "todos").exists())

    def test_no_id_reports_no_sidecars(self):
        self.assertNotIn("sidecars", inspect(self.root))

    def test_reference_paths_are_absolute_and_exist(self):
        # Guards FIX-TODOPATH-01: relative skill links don't resolve in Cline.
        report = inspect(self.root, "CI-ACTIONS-01")
        for key in ("policy", "templates"):
            with self.subTest(key=key):
                self.assertTrue(Path(report[key]).is_absolute())
                self.assertTrue(Path(report[key]).is_file())

    def test_nested_directory_uses_its_own_repository(self):
        nested = self.root / "internal"
        nested.mkdir()
        self.assertEqual(inspect(nested, "CI-ACTIONS-01")["root"], str(self.root.resolve()))

    def test_missing_tracker_stops_even_if_another_checkout_has_one(self):
        other = Path(self.temporary.name) / "isolated"
        other.mkdir()
        subprocess.run(["git", "init", "--quiet"], cwd=other, check=True)
        with self.assertRaisesRegex(PreflightError, "Missing tracker"):
            inspect(other, "CI-ACTIONS-01")
        self.assertFalse((other / ".local").exists())

    def test_unknown_id_stops(self):
        with self.assertRaisesRegex(PreflightError, "Unknown TODO ID"):
            inspect(self.root, "CI-UNKNOWN-01")

    def test_case_colliding_ids_are_ambiguous(self):
        self.tracker.write_text(TRACKER + "| Other | raw | ci-actions-01 | P2 |\n")
        with self.assertRaisesRegex(PreflightError, "ambiguous"):
            inspect(self.root, "CI-ACTIONS-01")

    def test_malformed_tracker_stops(self):
        for content in ["# No table\n", TRACKER + "| Missing cells |\n"]:
            with self.subTest(content=content):
                self.tracker.write_text(content)
                with self.assertRaises(PreflightError):
                    inspect(self.root, "CI-ACTIONS-01")

    def test_cross_checkout_symlink_stops(self):
        outside = Path(self.temporary.name) / "outside.md"
        outside.write_text(TRACKER)
        self.tracker.unlink()
        self.tracker.symlink_to(outside)
        with self.assertRaisesRegex(PreflightError, "outside this worktree"):
            inspect(self.root, "CI-ACTIONS-01")

    def test_only_initialization_without_an_id_allows_missing_tracker(self):
        self.tracker.unlink()
        self.assertFalse(inspect(self.root, allow_missing=True)["tracker_exists"])
        with self.assertRaisesRegex(PreflightError, "Missing tracker"):
            inspect(self.root, "CI-ACTIONS-01", allow_missing=True)

    def test_non_git_directory_stops(self):
        with self.assertRaisesRegex(PreflightError, "Not a Git worktree"):
            inspect(Path(self.temporary.name), "CI-ACTIONS-01")


class SelectLocalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "repo"
        self.root.mkdir()
        subprocess.run(["git", "init", "--quiet"], cwd=self.root, check=True)
        # Overrides any global ignore, so only the script exempts .local/.
        (self.root / ".git" / "info").mkdir(exist_ok=True)
        (self.root / ".git" / "info" / "exclude").write_text("!.local/\n!.local/**\n")
        self.todos = self.root / ".local" / "todos"
        self.todos.mkdir(parents=True)
        self.data = Path(temporary.name) / "cline-data"
        self.data.mkdir()
        # Never read the real Cline state.
        environment = mock.patch.dict(os.environ, {
            "CLINE_MODEL_ID": "", "CLINE_DATA_DIR": str(self.data)})
        environment.start()
        self.addCleanup(environment.stop)

    def tracker(self, *rows):
        """Each row is (id, status) or (id, status, prerequisite)."""
        lines = ["| ID | Priority | Type | Status | Effort | Prerequisite | Summary |",
                 "| --- | --- | --- | --- | --- | --- | --- |"]
        for todo_id, status, *needs in rows:
            needs = needs[0] if needs else "\u2014"
            lines.append(f"| {todo_id} | P2 | feat | {status} | Light | {needs} | x |")
        (self.root / ".local" / "TODO.md").write_text("\n".join(lines) + "\n")

    def plan(self, todo_id, local=None, body=""):
        field = "" if local is None else f"local: {local}\n"
        (self.todos / f"{todo_id}.plan.md").write_text(
            f"---\nid: {todo_id}\n{field}---\nlocal: yes\n{body}")

    def archive(self, todo_id):
        completed = self.root / ".local" / "completed"
        completed.mkdir(exist_ok=True)
        (completed / f"{todo_id}.plan.md").write_text("done\n")

    def refused(self, requested_id=None):
        with self.assertRaises(NoEligible) as caught:
            inspect(self.root, requested_id, select="local")
        return caught.exception

    def reasons(self, error):
        return {entry["id"]: entry["reason"] for entry in error.details["skipped"]}

    def test_local_yes_picked_over_earlier_no(self):
        self.tracker(("FEAT-ALPHA-01", "ready"), ("FEAT-BETA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "no \u2014 opus")
        self.plan("FEAT-BETA-01", "yes \u2014 haiku")
        report = inspect(self.root, select="local")
        self.assertEqual(report["selected"]["id"], "FEAT-BETA-01")
        self.assertEqual(report["skipped"], [
            {"id": "FEAT-ALPHA-01", "reason": "local: no \u2014 opus"}])
        self.assertEqual(report["blockers"], [])
        self.assertTrue(report["sidecars"]["plan"]["path"].endswith("FEAT-BETA-01.plan.md"))

    def test_item_on_the_board_is_not_built_twice(self):
        self.tracker(("FEAT-ALPHA-01", "ready", "—"), ("FEAT-BETA-01", "ready", "—"))
        self.plan("FEAT-ALPHA-01", "yes")
        self.plan("FEAT-BETA-01", "yes")
        (self.todos / "FEAT-ALPHA-01.board.json").write_text("{}")
        report = inspect(self.root, select="local")
        self.assertEqual(report["selected"]["id"], "FEAT-BETA-01")
        self.assertEqual(report["skipped"], [
            {"id": "FEAT-ALPHA-01", "reason": "on the Kanban board"}])

    def test_plan_with_cards_is_left_to_the_board(self):
        self.tracker(("FEAT-ALPHA-01", "ready"), ("FEAT-BETA-01", "ready"))
        self.plan("FEAT-BETA-01", "yes")
        for name, body in {
            "carded": CARDED,
            "heading alone": "## Cards\n",
            "trailing whitespace": "## Cards  \n\n### Card 1: x\n",
            "after a closed fence": "```sh\ntrue\n```\n" + CARDED,
            "after an indented fence": "    ```\n" + CARDED,
        }.items():
            with self.subTest(name):
                self.plan("FEAT-ALPHA-01", "yes", body)
                report = inspect(self.root, select="local")
                self.assertEqual(report["selected"]["id"], "FEAT-BETA-01")
                self.assertEqual(report["skipped"], [
                    {"id": "FEAT-ALPHA-01", "reason": "has board cards"}])

    def test_cards_outrank_a_local_no(self):
        # The hint must never tell the operator to flip a carded plan.
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "no \u2014 opus", CARDED)
        error = self.refused()
        self.assertEqual(self.reasons(error), {"FEAT-ALPHA-01": "has board cards"})
        self.assertNotIn("set local: yes", str(error))

    def test_retry_of_a_carded_plan_is_refused(self):
        self.tracker(("FEAT-ALPHA-01", "in progress"))
        self.plan("FEAT-ALPHA-01", "yes", CARDED)
        error = self.refused("FEAT-ALPHA-01")
        self.assertEqual(self.reasons(error), {"FEAT-ALPHA-01": "has board cards"})
        self.assertIn("FEAT-ALPHA-01 is not eligible for Cline", str(error))

    def test_quoted_or_lookalike_heading_is_not_cards(self):
        self.tracker(("FEAT-ALPHA-01", "ready"), ("FEAT-BETA-01", "ready"))
        self.plan("FEAT-BETA-01", "yes")
        for name, body in {
            "fenced": "```text\n" + CARDED + "```\n",
            "longer title": "## Cards to draw\n",
            "lower level": "### Cards\n",
            "indented": "  ## Cards\n",
            "mid-sentence": "The ## Cards section is optional.\n",
        }.items():
            with self.subTest(name):
                self.plan("FEAT-ALPHA-01", "yes", body)
                report = inspect(self.root, select="local")
                self.assertEqual(report["selected"]["id"], "FEAT-ALPHA-01")
                self.assertEqual(report["skipped"], [])

    def test_refusal_caused_by_cards_does_not_blame_local(self):
        plain = "No ready item is eligible for Cline."
        sidecar = self.todos / "FEAT-ALPHA-01.board.json"
        self.tracker(("FEAT-ALPHA-01", "ready"))
        with self.subTest("cards"):
            self.plan("FEAT-ALPHA-01", "yes", CARDED)
            self.assertEqual(str(self.refused()), plain)
        with self.subTest("board sidecar"):
            self.plan("FEAT-ALPHA-01", "yes")
            sidecar.write_text("{}")
            message = str(self.refused())
            # Before the assertion, so a failure here cannot leak into the next case.
            sidecar.unlink()
            self.assertEqual(message, plain)
        with self.subTest("local: no only"):
            self.plan("FEAT-ALPHA-01", "no \u2014 opus")
            message = str(self.refused())
            self.assertTrue(message.startswith("No ready item is marked local: yes."))
            self.assertIn("set local: yes", message)
        with self.subTest("cards and local: no"):
            self.tracker(("FEAT-ALPHA-01", "ready"), ("FEAT-BETA-01", "ready"))
            self.plan("FEAT-ALPHA-01", "yes", CARDED)
            self.plan("FEAT-BETA-01", "no \u2014 opus")
            error = self.refused()
            self.assertTrue(str(error).startswith(plain))
            self.assertIn("set local: yes", str(error))
            self.assertEqual(self.reasons(error), {
                "FEAT-ALPHA-01": "has board cards",
                "FEAT-BETA-01": "local: no \u2014 opus"})

    def test_missing_field_is_no(self):
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01")
        self.assertEqual(self.reasons(self.refused()), {"FEAT-ALPHA-01": "local: no field"})

    def test_yesterday_is_not_yes(self):
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "yesterday")
        self.assertEqual(self.reasons(self.refused()), {"FEAT-ALPHA-01": "local: yesterday"})

    def test_duplicate_local_field_is_unreadable(self):
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "no\nlocal: yes")
        self.assertIn("duplicate local:", self.reasons(self.refused())["FEAT-ALPHA-01"])

    def test_unmet_prerequisite(self):
        self.tracker(("FEAT-ALPHA-01", "raw"), ("FEAT-BETA-01", "ready", "FEAT-ALPHA-01"))
        self.plan("FEAT-BETA-01", "yes")
        error = self.refused()
        self.assertEqual(self.reasons(error),
                         {"FEAT-BETA-01": "prerequisite FEAT-ALPHA-01 not met"})
        self.assertNotIn("set local: yes", str(error))

    def test_prerequisite_in_table_is_unmet_even_if_archived(self):
        self.tracker(("FEAT-ALPHA-01", "raw"), ("FEAT-BETA-01", "ready", "FEAT-ALPHA-01"))
        self.plan("FEAT-BETA-01", "yes")
        self.archive("FEAT-ALPHA-01")
        self.assertEqual(self.reasons(self.refused()),
                         {"FEAT-BETA-01": "prerequisite FEAT-ALPHA-01 not met"})

    def test_prerequisite_satisfied_through_completed(self):
        self.tracker(("FEAT-BETA-01", "ready", "`FEAT-GONE-01`"))
        self.plan("FEAT-BETA-01", "yes")
        self.archive("FEAT-GONE-01")
        report = inspect(self.root, select="local")
        self.assertEqual(report["selected"]["id"], "FEAT-BETA-01")

    def test_malformed_prerequisite_is_not_met(self):
        self.tracker(("FEAT-BETA-01", "ready", "see notes"))
        self.plan("FEAT-BETA-01", "yes")
        self.assertEqual(self.reasons(self.refused()),
                         {"FEAT-BETA-01": "malformed Prerequisite cell"})

    def test_nothing_eligible_reports_every_skip(self):
        self.tracker(("FEAT-ALPHA-01", "ready"), ("FEAT-BETA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "no \u2014 opus")
        self.plan("FEAT-BETA-01", "no \u2014 live service")
        self.assertEqual(set(self.reasons(self.refused())),
                         {"FEAT-ALPHA-01", "FEAT-BETA-01"})

    def test_missing_and_malformed_plan_are_skipped(self):
        self.tracker(("FEAT-ALPHA-01", "ready"), ("FEAT-BETA-01", "ready"))
        (self.todos / "FEAT-BETA-01.plan.md").write_text("---\nlocal: yes\n")
        reasons = self.reasons(self.refused())
        self.assertEqual(reasons["FEAT-ALPHA-01"], "no plan file")
        self.assertTrue(reasons["FEAT-BETA-01"].startswith("plan unreadable: "))

    def test_explicit_id_not_local_stops(self):
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "no \u2014 opus")
        self.assertIn("set local: yes", str(self.refused("FEAT-ALPHA-01")))

    def test_explicit_id_in_another_state_is_refused(self):
        self.tracker(("FEAT-ALPHA-01", "planned"))
        self.plan("FEAT-ALPHA-01", "yes")
        self.assertEqual(self.reasons(self.refused("FEAT-ALPHA-01")),
                         {"FEAT-ALPHA-01": "status is planned, not ready"})

    def test_done_row_blocks(self):
        self.tracker(("FEAT-ALPHA-01", "done"), ("FEAT-BETA-01", "ready"))
        self.plan("FEAT-BETA-01", "yes")
        self.assertIn("FEAT-ALPHA-01 is done", self.refused().details["blockers"])

    def test_in_progress_row_blocks(self):
        self.tracker(("FEAT-ALPHA-01", "in progress"), ("FEAT-BETA-01", "ready"))
        self.plan("FEAT-BETA-01", "yes")
        self.assertIn("FEAT-ALPHA-01 is in progress", self.refused().details["blockers"])

    def test_dirty_tree_blocks(self):
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "yes")
        (self.root / "notes.txt").write_text("x\n")
        self.assertEqual(self.refused().details["blockers"],
                         ["uncommitted change: notes.txt"])

    def test_rename_reports_both_paths(self):
        # A real rename needs a commit, so feed the porcelain -z records.
        output = b"R  .local/new.md\0old name.txt\0?? .local-notes/x\0 M .local/y\0"
        completed = subprocess.CompletedProcess([], 0, stdout=output)
        with mock.patch("preflight.subprocess.run", return_value=completed):
            self.assertEqual(uncommitted(self.root, {}),
                             ["old name.txt", ".local-notes/x"])

    def test_failed_git_status_is_not_clean(self):
        completed = subprocess.CompletedProcess([], 128, stdout=b"")
        with mock.patch("preflight.subprocess.run", return_value=completed):
            with self.assertRaisesRegex(PreflightError, "git status failed"):
                uncommitted(self.root, {})

    def test_retry_of_own_in_progress_row_is_allowed(self):
        self.tracker(("FEAT-ALPHA-01", "in progress"))
        self.plan("FEAT-ALPHA-01", "yes")
        (self.root / "notes.txt").write_text("x\n")
        report = inspect(self.root, "feat-alpha-01", select="local")
        self.assertEqual(report["selected"]["id"], "FEAT-ALPHA-01")
        self.assertEqual(report["blockers"], [])

    def attribution(self):
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01", "yes")
        return inspect(self.root, select="local")["implemented_by"]

    def state(self, content):
        (self.data / "globalState.json").write_text(json.dumps(content))

    def test_implemented_by_env(self):
        with mock.patch.dict(os.environ, {"CLINE_MODEL_ID": "x"}):
            self.assertEqual(self.attribution(), "x")

    def test_implemented_by_global_state(self):
        self.state({"actModeApiProvider": "lmstudio", "actModeApiModelId": "stale",
                    "actModeLmStudioModelId": "m"})
        self.assertEqual(self.attribution(), "lmstudio:m")

    def test_implemented_by_unknown(self):
        self.assertEqual(self.attribution(), "unknown")

    def test_implemented_by_unusable_state_is_unknown(self):
        for content in [[], {"actModeApiProvider": "lmstudio"},
                        {"actModeApiProvider": "lmstudio", "actModeApiModelId": "stale",
                         "actModeLmStudioModelId": ""}]:
            with self.subTest(content=content):
                self.state(content)
                self.assertEqual(self.attribution(), "unknown")

    def test_cli_refusal_prints_skips_and_exits_2(self):
        # The skill reads these keys from stdout; a traceback would hide them.
        self.tracker(("FEAT-ALPHA-01", "ready"))
        self.plan("FEAT-ALPHA-01")
        output = io.StringIO()
        argv = ["preflight.py", "--root", str(self.root), "--select", "local"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(output):
            self.assertEqual(main(), 2)
        report = json.loads(output.getvalue())
        self.assertFalse(report["ok"])
        self.assertEqual(report["blockers"], [])
        self.assertEqual(report["skipped"],
                         [{"id": "FEAT-ALPHA-01", "reason": "local: no field"}])

    def test_without_select_report_unchanged(self):
        self.tracker(("FEAT-ALPHA-01", "ready"))
        report = inspect(self.root)
        for key in ("implemented_by", "skipped", "blockers"):
            self.assertNotIn(key, report)

    def test_select_rejects_allow_missing_tracker(self):
        with self.assertRaisesRegex(PreflightError, "cannot be combined"):
            inspect(self.root, allow_missing=True, select="local")


if __name__ == "__main__":
    unittest.main()
