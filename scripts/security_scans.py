"""Run non-interactive scanners without echoing candidate content into CI logs."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


UV = ("uv", "run", "--isolated", "--no-project", "--no-config", "--python", "3.12", "--no-build")


def scan_publication(base: str, head: str) -> None:
    if not all(re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", oid) for oid in (base, head)):
        raise ValueError("Expected full Git object IDs.")
    revisions = f"{base}..{head}"
    with tempfile.TemporaryDirectory() as folder:
        # Use built-in rules even when local configuration or ignore files exist.
        rules = Path(folder) / "rules.toml"
        rules.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
        flags = ["--redact=100", "--no-banner", "--ignore-gitleaks-allow",
                 "--config", str(rules), "--gitleaks-ignore-path", folder]
        subprocess.run(["gitleaks", "git", *flags,
                        f"--log-opts=--diff-merges=separate {revisions}", "."], check=True)
        messages = subprocess.check_output(
            ["git", "log", "--no-show-signature", "--format=%an%n%cn%n%B", revisions])
        subprocess.run(["gitleaks", "stdin", *flags], input=messages, check=True)


def scan_python() -> None:
    result = subprocess.run([*UV, "--with", "bandit==1.9.4", "bandit", "--ignore-nosec",
                             "-q", "-lll", "-f", "json", "-r", "src", "scripts"],
                            capture_output=True, check=False)
    report = json.loads(result.stdout)
    metrics = report["metrics"]
    expected = {p for root in ("src", "scripts") for p in Path(root).rglob("*.py")}
    scanned = {Path(p) for p in metrics if p != "_totals"}
    if not expected or expected - scanned or report["errors"] != []:
        raise ValueError("Bandit did not analyze all Python sources.")
    totals = metrics["_totals"]
    if (result.returncode or report["results"] != [] or totals["SEVERITY.HIGH"] != 0
            or type(totals["SEVERITY.MEDIUM"]) is not int or totals["SEVERITY.MEDIUM"] < 0):
        raise ValueError("Bandit blocked the revision. Review high findings locally.")
    print(f"Bandit checked {len(scanned)} Python files. No high findings. "
          f"Medium flags for manual review: {metrics['_totals']['SEVERITY.MEDIUM']}.")


def scan_workflow() -> None:
    result = subprocess.run([*UV, "--with", "zizmor==1.33.1", "zizmor", "--offline",
                             "--strict-collection", "--no-ignores", "--no-progress",
                             "--min-severity", "medium", "--format", "json",
                             ".github/workflows/security.yml"], capture_output=True, check=True)
    if json.loads(result.stdout) != []:
        raise ValueError("Review GitHub Actions findings locally.")
    print("Workflow scan passed (offline, medium or higher).")


if __name__ == "__main__":
    for stage, args in ((scan_publication, sys.argv[1:]), (scan_python, ()), (scan_workflow, ())):
        try:
            stage(*args)
        except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
            reason = str(error) if type(error) is ValueError else "finding or incomplete scan"
            sys.exit(f"{stage.__name__} blocked: {reason}")
