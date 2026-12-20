"""Run required security cases in an isolated Python environment."""
from __future__ import annotations

import io
import os
from pathlib import Path
import subprocess
import sys
import unittest


GROUPS = {
    "push and review": ("test_security_gate",),
    "scan controls": ("test_security_scans",),
    "publication": ("test_public_repo_guard", "test_public_history"),
    "access": ("test_memory_scopes", "test_mission_write_names", "test_identity", "test_brain_boundary"),
    "evidence": ("test_qa_coverage", "test_sios_qa_evidence"),
    "cryptography": ("test_backup", "test_pg_auth"),
}


def evaluate() -> int:
    total = 0
    for label, modules in GROUPS.items():
        suite = unittest.TestSuite()
        for module in modules:
            tests = unittest.defaultTestLoader.loadTestsFromName("tests." + module)
            if not tests.countTestCases():
                sys.exit(f"Missing cases for {module}")
            suite.addTests(tests)
        expected = suite.countTestCases()
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        if (not expected or not result.wasSuccessful() or result.skipped
                or result.expectedFailures or result.testsRun != expected):
            sys.exit(f"Security evaluation failed or incomplete: {label}")
        print(f"{label}: {result.testsRun}/{expected} passed", flush=True)
        total += expected
    if not total:
        sys.exit("No security cases selected")
    print(f"Security evaluation passed: {total} tests, no failures or skips.")
    return 0


if __name__ == "__main__":
    # Git hook variables must never point a synthetic test repository at the real checkout.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))}
    env["PYTHONUTF8"] = "1"
    env["PYTHONPATH"] = str(Path("src").resolve())
    sys.exit(subprocess.run(
        ["uv", "run", "--isolated", "--no-config", "--no-project", "--python", "3.12",
         "--no-build", "--with-requirements", "-", "python", "-B", "-c",
         "from scripts.security_eval import evaluate; raise SystemExit(evaluate())"],
        input="-c requirements.basic-memory.lock\npyyaml\ncryptography\ntzdata\n",
        text=True, env=env, check=False,
    ).returncode)
