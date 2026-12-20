"""Exercise the scanners and distinguish missing evidence from a pass."""
import contextlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import yaml

from scripts import security_eval, security_scans


class ScanTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("gitleaks"), "Gitleaks required in the security gate")
    def test_secret_detector_distinguishes_synthetic_and_clean_input(self):
        fixture = b'fixture = "' + b'ghp_' + b'fAkE76543210' * 3 + b'"'
        with tempfile.TemporaryDirectory() as folder:
            for data, expected in ((b"fictional text", 0), (fixture, 23)):
                result = subprocess.run(
                    ["gitleaks", "stdin", "--no-banner", "--redact=100", "--exit-code=23"],
                    cwd=folder, capture_output=True, input=data, check=False)
                self.assertEqual(result.returncode, expected)
                self.assertNotIn(fixture, result.stdout + result.stderr)

    def test_python_scan_rejects_incomplete_or_inconsistent_reports(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            Path("src").mkdir()
            Path("src/sample.py").touch()
            totals = {"SEVERITY.HIGH": 0, "SEVERITY.MEDIUM": 0}
            metrics = {"src/sample.py": {}, "_totals": totals}
            clean = {"metrics": metrics, "results": [], "errors": []}
            for change in ({"errors": ["parse error"]}, {"results": ["finding"]},
                           {"metrics": {"_totals": totals}},
                           {"metrics": {**metrics, "_totals": {**totals, "SEVERITY.HIGH": 1}}}):
                response = subprocess.CompletedProcess([], 0, json.dumps({**clean, **change}))
                with patch.object(subprocess, "run", return_value=response), self.assertRaises(ValueError):
                    security_scans.scan_python()

    def test_unavailable_scanner_blocks(self):
        with patch.object(subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                security_scans.scan_workflow()

    def test_required_workflow_has_no_skip_or_privileged_event(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/security.yml"
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.assertEqual(set(workflow["on"]), {"pull_request", "push"})
        self.assertEqual(workflow["on"]["push"], {"branches": ["**"]})
        self.assertEqual(workflow["on"]["pull_request"], "")
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        job = workflow["jobs"]["security"]
        self.assertEqual(job["name"], "Security gate")
        self.assertNotIn("permissions", job)
        for item in (job, *job["steps"]):
            self.assertNotIn("if", item)
            self.assertNotIn("continue-on-error", item)
            if "uses" in item:
                self.assertRegex(item["uses"], r"^actions/checkout@[0-9a-f]{40}$")
                self.assertEqual(item["with"]["persist-credentials"], "false")
        self.assertIn("scripts/security_gate.py ci", job["steps"][-1]["run"])

    def test_no_cases_skip_and_expected_failure_block(self):
        class Incomplete(unittest.TestCase):
            @unittest.skip("missing prerequisite")
            def test_missing(self):
                pass

            @unittest.expectedFailure
            def test_failure(self):
                self.fail("fixture")

        with patch.dict(security_eval.GROUPS, clear=True), self.assertRaises(SystemExit):
            security_eval.evaluate()
        for case in ("test_missing", "test_failure"):
            selected = unittest.TestSuite([Incomplete(case)])
            with (patch.object(security_eval, "GROUPS", {"fixture": ("sample",)}),
                  patch.object(unittest.defaultTestLoader, "loadTestsFromName", return_value=selected),
                  self.assertRaises(SystemExit)):
                security_eval.evaluate()
