"""Bound private file families, hostile text and input-error diagnostics."""

import contextlib
import io
import os
import sys
import unittest
from unittest.mock import patch

import main
from draft_api import render
from git_input import allowed, mask


class BoundaryTests(unittest.TestCase):
    def test_excludes_environment_and_auth_files(self):
        for path in (".envrc", "ops/.env.dev", "site/.htpasswd", ".docker/config.json",
                     "secrets.json", "server.key", ".ssh/config", ".aws/config"):
            with self.subTest(path=path):
                self.assertFalse(allowed(path, ""))

    def test_filter_password_shorthand(self):
        for text in ("PWD=sensitive", "client_secret: sensitive",
                     "auth_token = 'sensitive'", "bearer sensitive"):
            with self.subTest(text=text):
                self.assertNotIn("sensitive", mask(text, ""))

    def test_unrecognized_key_flag_is_not_echoed(self):
        err = io.StringIO()
        with (patch.object(sys, "argv", ["main.py", "commit", "--api-key", "marker-never-log"]),
              patch.dict(os.environ, {}, clear=True), contextlib.redirect_stderr(err)):
            with self.assertRaises(SystemExit):
                main.main()
        self.assertNotIn("marker-never-log", err.getvalue())
        self.assertIn("0회", err.getvalue())

    def test_oversized_single_response_field_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "응답"):
            render("commit", {"title": "OK", "changes": ["a" * 2049]}, "")
