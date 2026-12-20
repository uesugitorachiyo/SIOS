"""Synthetic outgoing history, including content removed from the tip."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import check_public_repo as guard


class PublicHistoryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="gate 文 ")))
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture" + "@users.noreply.github.com")
        self.edit("README.md", "public")
        self.base = self.commit()
        self.private = "fixture" + "@example.invalid"

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, encoding="utf-8").strip()

    def edit(self, name, text):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text, encoding="utf-8")
        self.git("add", "-f", name)
        return path

    def commit(self, message="Public fixture"):
        self.git("commit", "-qm", message, "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def decision(self, blocked, reason=""):
        with patch.object(guard, "ROOT", self.root):
            if blocked:
                with self.assertRaisesRegex(ValueError, reason) as caught:
                    guard.check_history(self.base, self.git("rev-parse", "HEAD"))
                self.assertNotIn(self.private, str(caught.exception))
            else:
                guard.check_history(self.base, self.git("rev-parse", "HEAD"))

    def test_safe_history_including_rename_and_unicode(self):
        self.edit("docs/first file.md", "public")
        self.commit()
        self.git("mv", "docs/first file.md", "docs/第二.md")
        self.commit()
        self.decision(False)

    def test_removed_file_still_blocks(self):
        self.edit("templates/config.toml", "synthetic")
        self.commit()
        self.git("rm", "-q", "templates/config.toml")
        self.commit()
        self.decision(True, "private or generated")

    def test_reverted_content_still_blocks(self):
        self.edit("README.md", self.private)
        self.commit()
        self.edit("README.md", "public")
        self.commit()
        self.decision(True, "email address")

    def test_public_coauthor_trailer_is_allowed(self):
        self.commit("Doc\n\nCo-authored-by: Example <fixture" + "@users.noreply.github.com>")
        self.decision(False)

    def test_message_is_checked_before_the_tip(self):
        self.commit(self.private)
        self.commit()
        self.decision(True, "email address")

    def test_private_author_is_rejected_even_on_a_merge(self):
        other = self.commit()
        with patch.dict(os.environ, GIT_AUTHOR_EMAIL=self.private):
            merge = self.git("commit-tree", "HEAD^{tree}", "-p", self.base, "-p", other, "-m", "Merge")
        self.git("update-ref", "HEAD", merge)
        self.decision(True, "author")

    def test_private_committer_is_rejected(self):
        with patch.dict(os.environ, GIT_COMMITTER_EMAIL=self.private):
            self.commit()
        self.decision(True, "committer")

    def test_link_is_rejected_without_following_it(self):
        oid = self.git("rev-parse", "HEAD:README.md")
        self.git("update-index", "--add", "--cacheinfo", "120000," + oid + ",docs/link.md")
        self.commit()
        self.decision(True, "linked")

    def test_content_boundaries(self):
        for text in ("C:" + "\\Users\\fixture\\demo", "172." + "20.1.5", "text\0data"):
            with self.subTest(text=text):
                self.assertIsNotNone(guard.content_issue(text))
        self.assertIsNone(guard.content_issue("172." + "32.1.5"))
