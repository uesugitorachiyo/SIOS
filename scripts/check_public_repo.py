"""Fail closed on unexpected files and obvious local data before publishing."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = {
    ".gitattributes", ".gitignore", "LICENSE", "README.md", "THIRD_PARTY_NOTICES.md",
    "pyproject.toml", "requirements.basic-memory.lock",
    "Start Evidence Search.cmd", "Start Evidence Search.command",
}
POLICY_FILES = {
    "AGENTS.md", "SECURITY.md", ".github/workflows/security.yml",
    "scripts/pre-push", "scripts/install-pre-push.sh",
}
SOURCE_PREFIXES = ("src/aios/", "docs/", "templates/", "tests/", "scripts/")
ALLOWED_SUFFIXES = {".py", ".md", ".json", ".ps1", ".toml", ".lock", ".txt"}
FORBIDDEN_NAMES = (
    ".env", ".mcp.json", "AGENTS.md", "CLAUDE.md", "config.local",
    "credential", "secret", ".pem", ".key", ".p12", ".pfx",
    ".sqlite", ".db", ".log", ".enc", ".bundle", ".dpapi", "config.toml",
)
CONTENT_RULES = {
    "home directory": re.compile(
        r"/" + r"Users/[^/\s]+/|" + r"/" + r"home/[^/\s]+/|"
        + r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+[\\/]"
    ),
    "email address": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "private network address": re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"),
}


MAX_BYTES = 2_000_000


def content_issue(text: str) -> str | None:
    if "\0" in text:
        return "binary data"
    return next((label for label, pattern in CONTENT_RULES.items() if pattern.search(text)), None)


def path_issue(name: str) -> str | None:
    relative = PurePosixPath(name)
    if "\\" in name or not name.isprintable() or content_issue(name):
        return "unsafe publish path"
    if name in POLICY_FILES or name in ROOT_FILES:
        return None
    if not name.startswith(SOURCE_PREFIXES):
        return "unexpected publish path"
    if (any(part.startswith(".") for part in relative.parts[1:])
            or any(forbidden.lower() in name.lower() for forbidden in FORBIDDEN_NAMES)):
        return "private or generated path"
    if (relative.suffix not in ALLOWED_SUFFIXES and
            name not in {"src/aios/evidence_search_ui.html", "tests/test_evidence_search_render.cjs"}):
        return "unexpected file type"
    return None


def output(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def check_metadata(commit: str) -> None:
    # Use the original identities, without mailmap rewriting. Never log the values.
    raw = output("show", "-s", "--no-show-signature", "--format=%ae%x00%ce%x00%an%n%cn%n%B", commit)
    author, committer, text = raw.decode("utf-8").split("\0", 2)
    for role, address in (("author", author), ("committer", committer)):
        if not re.fullmatch(r"(?:[A-Za-z0-9+_.-]+@users\.noreply\.github\.com|noreply@github\.com)", address):
            raise ValueError(f"{commit}: use a public GitHub no-reply {role} address")
    text = re.sub(r"(?im)^(Co-authored-by|Signed-off-by): ([^<>\r\n]+) "
                  r"<[a-z0-9+_.-]+@users\.noreply\.github\.com>$", r"\1: \2", text)
    issue = content_issue(text)
    if issue:
        raise ValueError(f"{commit}: {issue} in commit metadata")


def check_history(base: str, head: str) -> None:
    """Check Git objects, including merges, renames and files absent at the tip."""
    commits = output("rev-list", "--reverse", f"{base}..{head}").decode("ascii").splitlines()
    if not commits:
        raise ValueError("Empty publication range")
    seen = set()
    for commit in commits:
        check_metadata(commit)
        tree = output("ls-tree", "--full-tree", "-rlz", commit)
        for entry in tree.split(b"\0"):
            if not entry or entry in seen:
                continue
            header, raw_name = entry.split(b"\t", 1)
            mode, kind, oid, size = header.split()
            issue = path_issue(raw_name.decode("utf-8"))
            if mode not in (b"100644", b"100755") or kind != b"blob":
                issue = "linked or non-regular file"
            elif int(size) > MAX_BYTES:
                issue = "oversized file"
            if not issue:
                data = output("cat-file", "blob", oid.decode("ascii"))
                issue = content_issue(data.decode("utf-8"))
            if issue:
                raise ValueError(f"{commit}: {issue} in outgoing tree")
            seen.add(entry)
    print(f"Publication history passed for {len(commits)} commits and {len(seen)} file versions.")


def main() -> int:
    raw = output("ls-files", "--cached", "--others", "--exclude-standard", "-z")
    paths = sorted({part.decode("utf-8") for part in raw.split(b"\0") if part})
    for name in paths:
        path = ROOT / name
        issue = path_issue(name)
        if not issue:
            if path.is_symlink() or not path.is_file():
                issue = "missing or linked file"
            elif path.stat().st_size > MAX_BYTES:
                issue = "oversized file"
            else:
                try:
                    issue = content_issue(path.read_text(encoding="utf-8"))
                except UnicodeError:
                    issue = "binary or invalid UTF-8"
        if issue:
            print(f"Public repository check failed: {issue}", file=sys.stderr)
            return 1
    print(f"Public repository check passed for {len(paths)} files.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--range", nargs=2, metavar=("BASE", "HEAD"))
    args = parser.parse_args()
    if args.range:
        try:
            if not all(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", oid) for oid in args.range):
                raise ValueError("Full object IDs required")
            check_history(*args.range)
        except UnicodeError:
            sys.exit("Non-UTF-8 data in outgoing history")
        except ValueError as error:
            sys.exit(str(error))
    raise SystemExit(main())
