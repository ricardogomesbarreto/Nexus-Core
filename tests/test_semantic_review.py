import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).parent / "acceptance" / "semantic_review.py"


class SemanticReviewTest(unittest.TestCase):
    def invoke(self, data=None, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], input=data,
                              encoding="utf-8", capture_output=True, check=False)

    def setUp(self):
        cases = self.invoke(None, "--cases")
        self.assertEqual(cases.returncode, 0)
        self.report = {p: dict.fromkeys(json.loads(cases.stdout), "correct") for p in ("eco", "balanced")}

    def test_valid(self):
        self.report["eco"]["sum"] = "minor"
        r = self.invoke(json.dumps(self.report))
        self.assertEqual(r.returncode, 0)
        self.assertTrue(json.loads(r.stdout)["passed_human_review"])

    def test_critical_and_minors(self):
        for profile, failures in (("eco", {"sum": "critical"}), ("balanced", {"sum": "minor", "missing": "minor"})):
            with self.subTest(profile=profile):
                report = {p: dict(r) for p, r in self.report.items()}
                report[profile].update(failures)
                r = self.invoke(json.dumps(report))
                self.assertEqual(r.returncode, 1)
                self.assertFalse(json.loads(r.stdout)["passed_human_review"])

    def test_missing_unknown_or_duplicate(self):
        encoded = json.dumps(self.report)
        for invalid in (encoded.replace('"sum": "correct", ', "", 1),
                        encoded.replace('"sum": "correct"', '"sum": "wrong"', 1),
                        encoded.replace('"sum": "correct"', '"sum": "critical", "sum": "correct"', 1)):
            with self.subTest(invalid=invalid):
                r = self.invoke(invalid)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
