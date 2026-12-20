"""Offline decisions of the pre-push and CI gate, using fictional Git history."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import security_gate as gate


REVIEW = """Fixture review

Security-Standards: test standard
Security-Checks: test checks
Security-Fixes: none required
Security-Remaining: none
Security-Gate: pass"""


class GateTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="gate test ")))
        checkout = root / "sample"
        checkout.mkdir()
        self.enterContext(contextlib.chdir(checkout))
        # An invoking hook can export repository-specific Git variables.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(HOME=str(root), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.enterContext(patch.dict(os.environ, env, clear=True))
        gate.git("init", "-q", "-b", "main")
        gate.git("config", "user.name", "Fixture")
        gate.git("config", "user.email", "fixture" + "@users.noreply.github.com")
        self.base = self.commit("Base")
        self.url = (root / "origin.git").as_posix()
        gate.git("remote", "add", "origin", self.url)
        self.head = self.commit(REVIEW)
        self.update = f"HEAD {self.head} refs/heads/topic {self.base}\n"
        self.zero = "0" * len(self.head)
        self.enterContext(patch.object(gate, "audit_dependencies", side_effect=AssertionError("offline")))

    def assert_local_rejection(self, *command):
        if command[0] != "git":
            self.fail("Invalid range reached external checks")
        subprocess.run(command, check=True)

    def commit(self, message):
        gate.git("commit", "-q", "--allow-empty", "-m", message)
        return gate.git("rev-parse", "HEAD")

    def test_existing_and_new_branch_require_review_of_the_same_range(self):
        git = gate.git

        def local_git(*args):
            if args == ("ls-remote", "--exit-code", self.url, "HEAD"):
                return self.base + "\tHEAD"
            return git(*args)

        self.enterContext(patch.object(gate, "git", local_git))
        for before in (self.base, self.zero):
            line = self.update.replace(self.base, before)
            with (
                self.subTest(before=before),
                patch("sys.stdin", io.StringIO(line)),
                patch.object(sys, "argv", ["gate", "hook", "origin", self.url]),
                patch.object(gate, "run") as run,
            ):
                gate.main()
                run.assert_called_once_with(self.base, self.head, require_review=True)

    def test_reject_unreviewed_destinations_and_invalid_updates(self):
        for remote, url, line in [
            ("other", self.url, self.update),
            ("origin", self.url, self.update.replace("topic", "main")),
            ("origin", self.url + ".other", self.update),
            ("origin", self.url, self.update * 2),
            ("origin", self.url, self.update.replace(self.head, self.zero)),
            ("origin", self.url, self.update.replace("refs/heads", "refs/tags")),
            ("origin", self.url, self.update.replace("topic", "bad..ref")),
            ("origin", self.url, self.update.replace(self.head, self.head[:8])),
            ("origin", self.url, self.update.replace(self.base, "z" * len(self.base))),
        ]:
            with (
                self.subTest(remote=remote, url=url, line=line),
                patch("sys.stdin", io.StringIO(line)),
                self.assertRaises((ValueError, subprocess.CalledProcessError)),
            ):
                gate.hook_range(remote, url)

    def test_outgoing_tip_must_be_clean_and_exact(self):
        with self.assertRaisesRegex(ValueError, "clean worktree"):
            gate.run(self.head, self.base, require_review=True)
        Path("extra.txt").write_text("untracked", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "clean worktree"):
            gate.run(self.base, self.head, require_review=True)

    def test_empty_range_does_not_count_as_a_scan(self):
        with patch.object(gate, "check", self.assert_local_rejection), self.assertRaises(ValueError):
            gate.run(self.head, self.head, require_review=True)

    def test_non_ancestor_update_blocks_ci(self):
        gate.git("switch", "-q", "-c", "topic", self.base)
        sibling = self.commit("Sibling " + REVIEW)
        self.assertNotEqual(self.head, sibling)
        with (
            patch.object(gate, "check", self.assert_local_rejection),
            patch.object(sys, "argv", ["gate", "ci", self.head, sibling]),
            self.assertRaisesRegex(SystemExit, "Security gate blocked"),
        ):
            gate.main()

    def merged_ci(self, base, head):
        with (
            patch.object(sys, "argv", ["gate", "ci", base, head, "--merged-push"]),
            patch.object(gate, "check"),
            patch.object(gate, "audit_dependencies"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            gate.main()

    def merge(self, first, second):
        tree = gate.git("rev-parse", "HEAD^{tree}")
        tip = gate.git("commit-tree", tree, "-p", first, "-p", second, "-m", "Merge fixture")
        gate.git("update-ref", "HEAD", tip)
        return tip

    def test_merged_push_requires_correct_first_parent(self):
        reviewed = self.commit("Another " + REVIEW)
        with self.assertRaisesRegex(SystemExit, "Security gate blocked"):
            self.merged_ci(self.base, self.merge(self.head, reviewed))

    def test_merged_tree_must_equal_the_reviewed_tree(self):
        Path("file").write_text("merge-only text", encoding="utf-8")
        gate.git("add", "file")
        self.commit("Unreviewed content")
        with self.assertRaisesRegex(SystemExit, "Security gate blocked"):
            self.merged_ci(self.base, self.merge(self.base, self.head))

    def test_merged_push_checks_review_on_second_parent(self):
        self.merged_ci(self.base, self.merge(self.base, self.head))
        unreviewed = self.commit("No trailers")
        with self.assertRaisesRegex(SystemExit, "Security gate blocked"):
            self.merged_ci(self.base, self.merge(self.base, unreviewed))

    def test_non_merge_cannot_use_merged_push(self):
        with self.assertRaisesRegex(SystemExit, "Security gate blocked"):
            self.merged_ci(self.base, self.head)

    def test_review_must_be_complete_unambiguous_and_pass(self):
        gate.verify_review(self.head)
        for message in [
            REVIEW.replace("Security-Checks: test checks\n", ""),
            REVIEW.replace("test standard", ""),
            REVIEW.replace("Gate: pass", "Gate: fail"),
            REVIEW + "\nSecurity-Gate: pass",
            REVIEW + "\nsecurity-gate: fail",
        ]:
            with self.subTest(message=message), self.assertRaises(ValueError):
                gate.verify_review(self.commit(message))


class DependencyTests(unittest.TestCase):
    lock = 'fixture==1.2\noptional==3.4 ; sys_platform == "win32"\n'

    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(root))
        Path("requirements.basic-memory.lock").write_text(self.lock, encoding="utf-8")
        Path("pyproject.toml").write_text(
            '[build-system]\nrequires = ["setuptools==84.0.0"]\n', encoding="utf-8")
        self.audited = set()

    def tool(self, *command):
        if "--output-file" in command:
            path = Path(command[command.index("--output-file") + 1])
            path.write_text(self.lock, encoding="utf-8")
        elif "pip-audit" in command:
            path = Path(command[command.index("-r") + 1])
            self.audited.update(path.read_text(encoding="utf-8").splitlines())
            rows = [{"name": name, "version": version, "vulns": []}
                    for name, version in (pin.split("==") for pin in self.audited)]
            Path(command[command.index("--output") + 1]).write_text(
                json.dumps({"dependencies": rows}), encoding="utf-8")
        else:
            self.fail("Unexpected dependency tool")

    def test_includes_other_platforms_and_build_requirements(self):
        with patch.object(gate, "check", self.tool):
            gate.audit_dependencies()
        self.assertEqual(self.audited, {"fixture==1.2", "optional==3.4", "setuptools==84.0.0"})

    def test_dependency_lock_drift_blocks(self):
        self.lock += "unexpected==5.6\n"
        with patch.object(gate, "check", self.tool), self.assertRaises(ValueError):
            gate.audit_dependencies()

    def test_unpinned_build_requirement_blocks(self):
        Path("pyproject.toml").write_text(
            '[build-system]\nrequires = ["setuptools>=80"]\n', encoding="utf-8")
        with patch.object(gate, "check", self.tool), self.assertRaises(ValueError):
            gate.audit_dependencies()

    def test_audit_must_return_the_complete_clean_inventory(self):
        clean = {"name": "fixture", "version": "1.2", "vulns": []}
        report = Path("audit.json")
        for rows in ([], [clean, clean], [dict(clean, version="1.1")],
                     [dict(clean, skip_reason="unavailable")], [dict(clean, vulns=[{"id": "example"}])]):
            report.write_text(json.dumps({"dependencies": rows}), encoding="utf-8")
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                gate.verify_audit(report, {"fixture==1.2"})

    def test_audit_error_blocks(self):
        def failing_tool(*command):
            if "pip-audit" in command:
                raise subprocess.CalledProcessError(1, command)
            self.tool(*command)

        with patch.object(gate, "check", failing_tool), self.assertRaises(subprocess.CalledProcessError):
            gate.audit_dependencies()
