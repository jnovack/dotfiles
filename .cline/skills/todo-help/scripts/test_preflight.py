"""Exercise identity checks without changing a user's repository or tracker."""

import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from preflight import inspect, PreflightError


TRACKER = """# TODO

| Summary | Status | ID | Priority |
| --- | --- | --- | --- |
| Verify CI action pins | raw | CI-ACTIONS-01 | P2 |
| Unrelated work | planned | TASK-LIVEVERIFY-01 | P2 |
"""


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


if __name__ == "__main__":
    unittest.main()
