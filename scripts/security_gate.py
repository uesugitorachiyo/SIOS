"""Run security checks against the exact checked-out Git revision."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], encoding="utf-8").strip()


def check(*args: str) -> None:
    subprocess.run(args, check=True)


def object_id(value: str) -> str:
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value):
        raise ValueError("Expected a full Git object ID.")
    return value


def hook_range(remote: str, url: str) -> tuple[str, str]:
    updates = [line.split() for line in sys.stdin if line.strip()]
    if not updates:
        raise SystemExit(0)
    if remote != "origin" or url != git("remote", "get-url", "--push", "--all", "origin"):
        raise ValueError("The installed gate supports the enrolled origin.")
    if len(updates) != 1 or len(updates[0]) != 4:
        raise ValueError("Push one reviewed branch at a time.")
    _, head, destination, base = updates[0]
    head, base = object_id(head), object_id(base)
    if not destination.startswith("refs/heads/") or not head.strip("0"):
        raise ValueError("This gate supports branch creation and fast-forward updates.")
    check("git", "check-ref-format", destination)
    if destination == "refs/heads/main":
        raise ValueError("Use a reviewed pull request for main.")
    if len(head) != len(base):
        raise ValueError("Inconsistent object ID lengths.")
    if not base.strip("0"):
        remote_head = git("ls-remote", "--exit-code", url, "HEAD").split()
        if len(remote_head) != 2 or remote_head[1] != "HEAD":
            raise ValueError("Expected the remote default branch tip.")
        base = object_id(remote_head[0])
    return base, head


def verify_review(head: str) -> None:
    trailers = git("show", "-s", "--format=%(trailers:only,unfold)", head).splitlines()
    for field in ("Standards", "Checks", "Fixes", "Remaining", "Gate"):
        key = f"Security-{field}:"
        values = [line[len(key):].strip() for line in trailers if line.lower().startswith(key.lower())]
        if len(values) != 1 or not values[0] or (field == "Gate" and values[0] != "pass"):
            raise ValueError(f"Missing or invalid review trailer {key}")


UV = ("uv", "run", "--isolated", "--no-project", "--no-config", "--python", "3.12", "--no-build")
AUDIT = (*UV, "--with", "pip-audit==2.10.1", "pip-audit", "--strict", "--no-deps", "--disable-pip")


def lock_pins(lines: list[str]) -> set[str]:
    # Audit every pinned version, including versions selected only on another OS.
    pins = {line.partition(";")[0].strip() for line in lines
            if line.strip() and not line.lstrip().startswith("#")}
    if not pins or any(not re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+", pin)
                       for pin in pins):
        raise ValueError("Expected a complete, pinned dependency inventory.")
    return pins


def verify_audit(report: Path, pins: set[str]) -> None:
    def key(pin: str) -> tuple[str, str]:
        name, _, version = pin.partition("==")
        return re.sub(r"[-_.]+", "-", name).lower(), version

    data = json.loads(report.read_bytes())
    entries = data.get("dependencies") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError("Missing dependency audit results.")
    verified = set()
    for package in entries:
        if (not isinstance(package, dict) or package.get("vulns") != [] or "skip_reason" in package
                or not isinstance(package.get("name"), str) or not isinstance(package.get("version"), str)):
            raise ValueError("Vulnerable or unverified dependency.")
        verified.add(key(package["name"] + "==" + package["version"]))
    if verified != {key(pin) for pin in pins} or len(entries) != len(verified):
        raise ValueError("Dependency audit did not cover the exact inventory.")


def audit_dependencies() -> None:
    lock = Path("requirements.basic-memory.lock")
    declared = lock.read_text(encoding="utf-8").splitlines()
    expected = lock_pins(declared)
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    builds = project.get("build-system", {}).get("requires", [])
    if not isinstance(builds, list) or not all(isinstance(item, str) for item in builds):
        raise ValueError("Invalid build requirements.")
    if any(not item or item.lstrip().startswith("#") for item in builds):
        raise ValueError("Invalid build requirement.")
    expected.update(lock_pins(builds))
    with tempfile.TemporaryDirectory() as directory:
        resolved = Path(directory) / "resolved.txt"
        # The current universal inventory has two source-only packages.
        check("uv", "pip", "compile", "--no-config", "--no-sources", "--quiet",
              "--only-binary", ":all:", "--no-binary", "pybars3", "--no-binary", "pymeta3",
              "--universal", "--python-version",
              "3.12", "--all-extras", "--no-header", "--no-annotate",
              "--constraint", str(lock), "--output-file", str(resolved), "pyproject.toml")
        if resolved.read_text(encoding="utf-8").splitlines() != declared:
            raise ValueError("Dependency lock differs from the supported profiles. Regenerate and review it.")
        resolved.write_text("\n".join(sorted(expected)) + "\n", encoding="utf-8")
        report = Path(directory) / "audit.json"
        check(*AUDIT, "-r", str(resolved), "--format", "json", "--output", str(report))
        verify_audit(report, expected)
        print(f"Audited {len(expected)} distinct runtime, optional and build pins.")


def run(base: str, head: str, require_review: bool) -> None:
    base, head = object_id(base), object_id(head)
    if git("rev-parse", "HEAD") != head or git("status", "--porcelain"):
        raise ValueError("Check out the exact outgoing tip in a clean worktree.")
    if base == head or git("rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("Require a nonempty range and complete Git history.")
    check("git", "merge-base", "--is-ancestor", base, head)
    if require_review:
        verify_review(head)
    else:
        parents = git("show", "-s", "--format=%P", head).split()
        if len(parents) != 2 or parents[0] != base:
            raise ValueError("Expected a protected merge from the previous default branch tip.")
        reviewed = object_id(parents[1])
        check("git", "merge-base", "--is-ancestor", base, reviewed)
        if git("rev-parse", head + "^{tree}") != git("rev-parse", reviewed + "^{tree}"):
            raise ValueError("Merge tree differs from the reviewed branch.")
        verify_review(reviewed)
    check(sys.executable, "-B", "scripts/check_public_repo.py", "--range", base, head)
    check(sys.executable, "-B", "scripts/security_scans.py", base, head)
    audit_dependencies()
    check(sys.executable, "-B", "scripts/security_eval.py")
    if git("rev-parse", "HEAD") != head or git("status", "--porcelain"):
        raise ValueError("Checkout changed during security checks.")
    print("Security gate passed.")


def main() -> None:
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest="mode", required=True)
    hook = modes.add_parser("hook")
    hook.add_argument("remote")
    hook.add_argument("url")
    ci = modes.add_parser("ci")
    ci.add_argument("base")
    ci.add_argument("head")
    ci.add_argument("--merged-push", action="store_true")
    args = parser.parse_args()
    try:
        if args.mode == "hook":
            run(*hook_range(args.remote, args.url), require_review=True)
        else:
            run(args.base, args.head, require_review=not args.merged_push)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Security gate blocked ({type(error).__name__}): "
                 + (str(error) if isinstance(error, ValueError) else
                    "a required tool or check failed. See the check output."))


if __name__ == "__main__":
    main()
