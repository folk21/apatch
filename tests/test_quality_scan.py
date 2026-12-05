"""Read-only architecture and maintainability scanner regression tests."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from apatch_lib.mo_review.api import ReviewProvider, ScannerPolicy
from apatch_lib.mo_review.quality_baseline import QualityInputError, baseline_document, load_baseline
from apatch_lib.mo_review.quality_scan import report, scan
from apatch_lib.mo_review.review_normalizer import normalize_report


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_quality.py"


class QualityReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "apatch_lib").mkdir()
        (self.root / "apatch_lib" / "__init__.py").write_text("", encoding="utf-8")

    def write(self, name, text):
        target = self.root / "apatch_lib" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def execute(self, *arguments):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "--root", str(self.root),
                               *arguments], cwd=self.root, capture_output=True, text=True,
                              timeout=20, check=False)

    def test_architecture_cycle_and_forbidden_import_are_advisory(self):
        self.write("mo_storage/api.py", "from apatch_lib.mo_workflows import api\n")
        self.write("mo_workflows/api.py", "from ..mo_storage import api\n")
        diagnostics = scan(self.root)
        codes = {item.code for item in diagnostics}
        self.assertIn("ARCH001", codes)
        self.assertIn("ARCH002", codes)
        self.assertTrue(all(item.path.startswith("apatch_lib/") for item in diagnostics))
        payload = report(diagnostics, set())
        provider = ReviewProvider("quality", "script", ("tool",), report_format="apatch-json-v1",
                                  scanners=(ScannerPolicy("architecture", "sarif-2.1.0", False),
                                            ScannerPolicy("maintainability", "sarif-2.1.0", False)))
        normalized = normalize_report(self.root, provider, json.dumps(payload).encode(),
                                      "a" * 64, ("branch", "head", "index", "paths", "policy"))
        self.assertEqual(normalized["verdict"], "PASS")
        self.assertEqual(normalized["findings_unique"], 3)
        self.assertEqual(normalized["tools"][0]["status"], "FINDINGS")

    def test_maintainability_finds_complex_long_duplicate_and_magic_values(self):
        busy = "def busy(value):\n" + "".join(
            f"    if value == {i}:\n        return value\n" for i in range(3, 23))
        clone = "def duplicate_{}(item):\n" + "".join(
            "    item += 1\n" for _ in range(12)) + "    return item\n"
        self.write("mo_a/a.py", busy + "\n" + clone.format("one"))
        self.write("mo_b/b.py", clone.format("two"))
        self.write("mo_c/big.py", "# filler\n" * 502)
        results = scan(self.root)
        codes = {item.code for item in results}
        self.assertTrue({"MAINT001", "MAINT002", "MAINT004", "MAINT005"} <= codes)
        self.assertFalse(any(item.code == "ARCH002" for item in results))

    def test_baseline_filter_is_stable_across_line_shifts_and_read_only(self):
        self.write("mo_storage/api.py", "from apatch_lib.mo_workflows import api\n")
        first = self.execute("--emit-baseline")
        self.assertEqual(first.returncode, 0, first.stderr)
        data = json.loads(first.stdout)
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["fingerprints"], sorted(set(data["fingerprints"])))
        baseline = self.root / "quality-baseline.json"
        baseline.write_text(first.stdout, encoding="utf-8")
        self.write("mo_storage/api.py", "\n\nfrom apatch_lib.mo_workflows import api\n")
        second = self.execute("--baseline", "quality-baseline.json")
        self.assertEqual(second.returncode, 0, second.stderr)
        payload = json.loads(second.stdout)
        self.assertTrue(all(tool["status"] == "SUCCEEDED" for tool in payload["tools"]))
        self.assertEqual(payload["tools"][0]["report"]["runs"][0]["properties"]["baseline_matched"], 1)
        self.assertEqual(baseline.read_text(), first.stdout)

    def test_baseline_does_not_hide_increased_complexity(self):
        self.write("mo_a/api.py", "def f(x):\n" + "    if x: return 1\n" * 16)
        before = scan(self.root)
        baseline = baseline_document({item.signature for item in before})
        self.write("mo_a/api.py", "def f(x):\n" + "    if x: return 1\n" * 17)
        after = scan(self.root)
        new = report(after, set(baseline["fingerprints"]))
        self.assertTrue(any(item["ruleId"] == "MAINT002" for item in
                            new["tools"][1]["report"]["runs"][0]["results"]))

    def test_invalid_baselines_and_symlinked_source_fail_closed(self):
        self.write("mo_storage/api.py", "x = 1\n")
        outside = self.root.parent / "quality-nonexistent-outside.json"
        (self.root / "quality-baseline.json").symlink_to(outside)
        for name in ("../outside.json", "/etc/passwd", "quality-baseline.json"):
            with self.subTest(name=name), self.assertRaises(QualityInputError):
                load_baseline(self.root, name)
        (self.root / "quality-baseline.json").unlink()
        (self.root / "quality-baseline.json").write_text(
            '{"schema_version":1,"schema_version":1,"fingerprints":[]}', encoding="utf-8")
        self.assertEqual(self.execute("--baseline", "quality-baseline.json").returncode, 2)
        (self.root / "apatch_lib" / "mo_storage" / "api.py").unlink()
        (self.root / "apatch_lib" / "mo_storage" / "api.py").symlink_to(SCRIPT)
        failed = self.execute()
        self.assertEqual(failed.returncode, 2)
        self.assertIn("QUALITY_SCAN_INCOMPLETE", failed.stderr)
        self.assertFalse(failed.stdout)

    def test_nested_symlinked_source_directory_cannot_be_skipped(self):
        self.write("mo_a/api.py", "x = 1\n")
        (self.root / "apatch_lib" / "mo_b").symlink_to(self.root, target_is_directory=True)
        failed = self.execute()
        self.assertEqual(failed.returncode, 2)
        self.assertIn("Source package contains a symlink", failed.stderr)

    def test_invalid_python_source_reports_failure_not_empty_success(self):
        self.write("mo_a/api.py", "def broken(:\n")
        result = self.execute()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)
        self.assertIn("Cannot parse", result.stderr)


if __name__ == "__main__":
    unittest.main()
