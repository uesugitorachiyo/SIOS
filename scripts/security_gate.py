"""Run security checks against the exact checked-out Git revision."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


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
    if remote != "origin" or url != git("remote", "get-url", "--push", "origin"):
        raise ValueError("The installed gate supports the enrolled origin.")
    if len(updates) != 1 or len(updates[0]) != 4:
        raise ValueError("Push one reviewed branch at a time.")
    _, head, destination, base = updates[0]
    head, base = object_id(head), object_id(base)
    if not destination.startswith("refs/heads/") or not head.strip("0"):
        raise ValueError("This gate supports branch creation and fast-forward updates.")
    if not base.strip("0"):
        remote_head = git("ls-remote", "--exit-code", url, "HEAD").split()
        base = object_id(remote_head[0])
    return base, head


def verify_review(head: str) -> None:
    trailers = git("show", "-s", "--format=%(trailers:only,unfold)", head).splitlines()
    for field in ("Standards", "Checks", "Fixes", "Remaining", "Gate"):
        key = f"Security-{field}:"
        values = [line[len(key):].strip() for line in trailers if line.startswith(key)]
        if len(values) != 1 or not values[0] or (field == "Gate" and values[0] != "pass"):
            raise ValueError(f"Missing or invalid review trailer {key}")


UV = ("uv", "run", "--isolated", "--no-project", "--no-config", "--python", "3.12")
AUDIT = (*UV, "--with", "pip-audit==2.10.0", "pip-audit", "--strict", "--no-deps")


def audit_dependencies(head: str) -> None:
    check(*AUDIT, "-r", "requirements.basic-memory.lock")
    inventory = """
import importlib.metadata as metadata
for distribution in metadata.distributions():
    name = distribution.metadata["Name"]
    if name.lower().replace("_", "-") != "sios-core":
        print(f"{name}=={distribution.version}")
"""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        archive = root / "source.tar"
        check("git", "archive", "--format=tar", f"--output={archive}", head)
        source = root / "source"
        with tarfile.open(archive) as snapshot:
            snapshot.extractall(source, filter="data")
        path = root / "requirements.txt"
        for extras in ("agent,hindsight,index,backup,verification",
                       "agent,hindsight,index100,backup,verification"):
            requirements = subprocess.check_output(
                [*UV, "--prerelease=if-necessary-or-explicit", "--with",
                 f"{source}[{extras}]", "python", "-c", inventory], text=True,
            )
            if not requirements.strip():
                raise ValueError("Resolved dependency inventory was empty.")
            path.write_text(requirements, encoding="utf-8")
            check(*AUDIT, "-r", str(path))


def run(base: str, head: str, require_review: bool) -> None:
    base, head = object_id(base), object_id(head)
    if git("rev-parse", "HEAD") != head or git("status", "--porcelain"):
        raise ValueError("Check out the exact outgoing tip in a clean worktree.")
    check("git", "merge-base", "--is-ancestor", base, head)
    if require_review:
        verify_review(head)
    check(sys.executable, "scripts/check_public_repo.py")
    check("gitleaks", "git", "--redact=100", "--no-banner",
          f"--log-opts={base}..{head}", ".")
    audit_dependencies(head)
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
