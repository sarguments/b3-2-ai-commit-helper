"""Regression cases from independent review. No filter command or network exists."""

import subprocess
from pathlib import Path
from unittest.mock import patch

from tests.test_cli import ENDPOINT, Fixture


class ReviewTests(Fixture):
    def guard_git_reads(self, *flags):
        # Permit only the harmless config parser. Never let status/diff run on this metadata.
        original = subprocess.run
        commands = []

        def run(command, *args, **kwargs):
            commands.append(command)
            if "status" in command or "diff" in command:
                raise AssertionError("status/diff reached a repository that must be refused")
            return original(command, *args, **kwargs)

        with patch("subprocess.run", side_effect=run):
            self.assertNotEqual(self.cli("commit", *flags), 0)
        self.assertIn("0회", self.err)
        self.connection.assert_not_called()
        for command in commands:
            self.assertIn("config", command)
            self.assertIn("--no-includes", command)

    def test_refuse_filter_driver_before_change_collection(self):
        self.git("config", "--local", "filter.fixture.required", "true")
        self.guard_git_reads()
        self.assertIn("filter", self.err)

    def test_refuse_direct_and_conditional_config_includes(self):
        for option in ("include.path", "includeIf.gitdir:never-matches.path"):
            with self.subTest(option=option):
                self.git("config", "--local", option, "not-a-real-config")
                self.guard_git_reads()
                self.git("config", "--local", "--unset", option)

    def test_refuse_worktree_indirection_before_change_collection(self):
        self.git("config", "--local", "extensions.worktreeConfig", "true")
        self.guard_git_reads()
        self.git("config", "--local", "--unset", "extensions.worktreeConfig")
        Path(".git/config.worktree").touch()
        self.guard_git_reads()
        Path(".git/config.worktree").unlink()
        Path(".git/commondir").write_text("absent\n")
        self.guard_git_reads()

    def test_refuse_promisor_metadata_without_lazy_fetch(self):
        self.git("config", "--local", "remote.fixture.promisor", "true")
        self.guard_git_reads()

    def test_refuse_api_key_in_endpoint(self):
        escaped = "".join(f"%{ord(c):02x}" for c in self.key)
        for address in (ENDPOINT + "/" + self.key, ENDPOINT + "/" + escaped,
                        ENDPOINT + "/" + escaped.replace("%", "%25"),
                        "https://" + self.key.upper() + ".example.invalid/v1/chat/completions"):
            with self.subTest(encoded=address != ENDPOINT + "/" + self.key):
                self.assertNotEqual(self.cli("pr", "--send", "--endpoint", address), 0)
                self.assertIn("0회", self.err)
                self.connection.assert_not_called()
                self.assertNotIn(escaped.lower(), self.log.lower())
                self.assertNotIn(self.key.upper(), self.log)
