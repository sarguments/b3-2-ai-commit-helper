"""임시 Git 저장소에서 실제 진입점을 실행하되 네트워크는 사용하지 않는다."""

import io
import json
import os
import runpy
import secrets
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://draft.example.invalid/v1/chat/completions"
SEND = ["--send", "--endpoint", ENDPOINT]
DRAFT = {
    "title": "fix: 빈 이름 처리",
    "changes": ["입력값 공백 제거", "빈 이름 거부"],
    "why": ["빈 이름 저장 방지"],
    "tests": ["공백만 입력해 거부되는지 확인"],
}


def completion(draft):
    content = json.dumps(draft, ensure_ascii=False)
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


def context(payload):
    return json.loads(payload["messages"][1]["content"])


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.key = secrets.token_hex(16)  # 이 로컬 테스트에서만 쓰는 임의 표식이다.
        environment = {
            "PATH": os.environ["PATH"],
            "HOME": temp.name,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "AI_API_KEY": self.key,
        }
        env = patch.dict(os.environ, environment, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.git("init", "-q")
        self.file = Path("hello file.py")
        self.file.write_text("name = 'stage'\n", encoding="utf-8")
        self.git("add", "--", str(self.file))
        self.file.write_text("name = 'worktree'\n", encoding="utf-8")

    def git(self, *args):
        return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)

    def cli(self, *args, status=200, draft=DRAFT, body=None, fault=None):
        """통신 부분만 대역으로 바꾸고 요청 변환과 응답 해석은 실제 코드를 사용한다."""
        output, errors = io.StringIO(), io.StringIO()
        argv = [str(ROOT / "main.py"), *args]
        with (
            patch.object(sys, "argv", argv),
            patch.object(sys, "path", [str(ROOT), *sys.path]),
            patch("socket.create_connection", side_effect=AssertionError("No network")),
            patch("http.client.HTTPSConnection") as connection,
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            self.connection = connection
            self.http = connection.return_value
            response = io.BytesIO(body if body is not None else completion(draft))
            response.status = status
            self.http.getresponse.return_value = response
            self.http.request.side_effect = fault
            try:
                runpy.run_path(argv[0], run_name="__main__")
                code = 0
            except SystemExit as end:
                code = end.code
        self.out, self.err = output.getvalue(), errors.getvalue()
        self.log = self.out + self.err
        self.assertNotIn(self.key, self.log)
        self.assertNotIn("Traceback", self.log)
        return code

    def preview(self, *options):
        self.assertEqual(self.cli("commit", *options), 0, self.log)
        self.connection.assert_not_called()
        self.assertIn("0회", self.err)
        return json.loads(self.out)

    def sent(self):
        self.http.request.assert_called_once()
        self.assertIn("1회", self.err)
        call = self.http.request.call_args
        self.assertEqual(call.args[:2], ("POST", "/v1/chat/completions"))
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer " + self.key)
        self.assertIn("application/json", call.kwargs["headers"]["Content-Type"])
        self.assertNotIn(self.key.encode(), call.kwargs["body"])
        return json.loads(call.kwargs["body"])


class GitTests(Fixture):
    def test_staged_and_unstaged_without_initial_commit_are_read_only(self):
        Path("new.txt").write_text("NEVER_READ_UNTRACKED")
        index = Path(".git/index").read_bytes()
        files = context(self.preview())["files"]
        by_name = {f["path"]: f for f in files}
        self.assertEqual(set(by_name), {str(self.file), "new.txt"})
        self.assertIn("+name = 'stage'", by_name[str(self.file)]["staged"])
        self.assertIn("+name = 'worktree'", by_name[str(self.file)]["unstaged"])
        self.assertIn("hello file.py", self.err)
        self.assertNotIn("NEVER_READ_UNTRACKED", self.log)
        self.assertEqual(index, Path(".git/index").read_bytes())
        self.assertEqual(self.file.read_text(), "name = 'worktree'\n")
        self.assertFalse(Path(".git/refs/heads/main").exists())

    def test_clean_repository_exits_before_auth(self):
        self.git("-c", "user.email=test@example.invalid", "-c", "user.name=Fixture",
                 "commit", "-qam", "local fixture")
        del os.environ["AI_API_KEY"]
        self.assertEqual(self.cli("pr", *SEND), 0)
        self.assertIn("변경 사항이 없습니다", self.log)
        self.assertIn("0회", self.log)
        self.connection.assert_not_called()

    def test_only_untracked_files_stay_in_preview_without_sending(self):
        self.git("add", "--", str(self.file))
        self.git("-c", "user.email=test@example.invalid", "-c", "user.name=Fixture",
                 "commit", "-qm", "local fixture")
        Path("new.txt").write_text("new content")
        files = context(self.preview())["files"]
        self.assertEqual(files, [{"path": "new.txt", "status": "??",
                                  "staged": "", "unstaged": ""}])
        for command in ("commit", "pr"):
            with self.subTest(command=command):
                self.assertEqual(self.cli(command, *SEND), 0, self.log)
                self.connection.assert_not_called()
                self.assertIn("보낼 diff가 없습니다", self.log)
                self.assertIn("0회", self.err)

    def test_subdirectory_and_non_repository_fail(self):
        Path("src").mkdir()
        os.chdir("src")
        self.assertNotEqual(self.cli("commit", *SEND), 0)
        self.assertIn("루트", self.err)
        self.connection.assert_not_called()
        Path(".git").mkdir()
        self.assertNotEqual(self.cli("commit", *SEND), 0)
        self.connection.assert_not_called()

    def test_paths_are_literal_not_git_globs(self):
        Path("*.py").write_text("allowed")
        Path("credentials.py").write_text("must_not_leak")
        self.git("add", "-A")
        self.preview()
        self.assertNotIn("must_not_leak", self.log)
        self.assertNotIn("credentials.py", self.log)


class SafetyTests(Fixture):
    def test_masks_entire_request_including_reason_and_requirements(self):
        Path(".env.local").write_text("PRIVATE_FILE_ONLY\n")
        Path("signing.pem").write_text("PRIVATE_PEM_ONLY\n")
        self.file.write_text(
            'api_key = "DUMMY_VALUE"\n'
            'user = "nobody@example.invalid"\n'
            'Authorization: Bearer HEADER_VALUE\n'
            f'print("{self.key}")\n'
            'print("sk-abcdefghijklmnopqrstuv")\n'
            'print("public")\n'
        )
        self.git("add", "-A")
        flags = ["--why", "contact fake@host.invalid", "--requirements", "password=FAKE_PASS"]
        preview = self.preview(*flags)
        self.assertIn("public", self.out)
        for secret in (".env.local", "signing.pem", "PRIVATE_FILE_ONLY", "PRIVATE_PEM_ONLY",
                       "DUMMY_VALUE", "nobody@", "HEADER_VALUE", "sk-abc", "fake@", "FAKE_PASS"):
            self.assertNotIn(secret, self.log)
        self.assertEqual(self.cli("commit", *SEND, *flags), 0, self.log)
        self.assertEqual(preview, self.sent())

    def test_private_only_never_calls_the_api(self):
        self.file.rename(".env")
        self.git("add", "-A")
        self.assertEqual(self.cli("pr", *SEND), 0)
        self.assertIn("제외", self.log)
        self.assertIn("0회", self.err)
        self.connection.assert_not_called()

    def test_default_and_stricter_budgets(self):
        for i in range(14):
            Path(f"sample-{i:02}.txt").write_text(("line " + "a" * 80 + "\n") * 350)
        self.git("add", "-A")
        for flags, n_files, lines, chars in [([], 10, 200, 12000), (["-safe-mode"], 3, 60, 4000)]:
            data = context(self.preview(*flags))
            self.assertTrue(data["limited"])
            self.assertLessEqual(len(data["files"]), n_files)
            parts = [f[area] for f in data["files"] for area in ("staged", "unstaged")]
            self.assertGreater(sum(map(len, parts)), 0)
            self.assertLessEqual(sum(len(s.splitlines()) for s in parts), lines)
            self.assertLessEqual(sum(map(len, parts)), chars)
            self.assertIn("생략", self.err)

    def test_secret_in_long_line_or_pem_not_partially_disclosed(self):
        self.file.write_text("-----BEGIN PRIVATE KEY-----\nBLOCK_CONTENT\n"
                             "-----END PRIVATE KEY-----\n" + "x" * 15000 + "TAIL_VALUE\n")
        self.preview("--safe-mode")
        self.assertNotIn("BLOCK_CONTENT", self.log)
        self.assertNotIn("TAIL_VALUE", self.log)


class ApiTests(Fixture):
    def test_parameters_and_context_are_sent_once(self):
        flags = ["-model", "demo-small", "-temperature", "0.4", "-max-tokens", "640",
                 "--why", "빈 이름 오류", "--requirements", "오류 코드 유지"]
        self.assertEqual(self.cli("pr", *SEND, *flags), 0, self.log)
        self.assertIn("draft.example.invalid", self.connection.call_args.args)
        self.assertGreater(self.connection.call_args.kwargs["timeout"], 0)
        payload = self.sent()
        self.assertEqual(payload["model"], "demo-small")
        self.assertEqual(payload["temperature"], 0.4)
        self.assertEqual(payload["max_tokens"], 640)
        self.assertEqual(payload["messages"][0]["role"], "system")
        self.assertIn("How to Test", payload["messages"][0]["content"])
        self.assertEqual(context(payload)["why"], "빈 이름 오류")
        self.assertEqual(context(payload)["requirements"], "오류 코드 유지")
        self.assertIn("worktree", str(context(payload)["files"]))

    def test_explicit_endpoint_and_opt_in_required(self):
        self.preview("--endpoint", ENDPOINT)
        for args in [[], ["--endpoint", "http://draft.example.invalid"],
                     ["--endpoint", "https://user:pass@draft.example.invalid/"],
                     ["--endpoint", ENDPOINT + "?key=secret"]]:
            self.assertNotEqual(self.cli("pr", "--send", *args), 0)
            self.connection.assert_not_called()
            self.assertIn("0회", self.err)

    def test_bad_options_no_request(self):
        for key, value in [("--temperature", "nan"), ("--temperature", "2.2"),
                           ("--max-tokens", "0"), ("--max-tokens", "100000"),
                           ("--model", "bad name")]:
            self.assertNotEqual(self.cli("pr", *SEND, key, value), 0)
            self.connection.assert_not_called()
            self.assertIn("0회", self.err)

    def test_missing_key(self):
        del os.environ["AI_API_KEY"]
        self.assertNotEqual(self.cli("pr", *SEND), 0)
        self.assertIn("AI_API_KEY", self.err)
        self.assertIn("0회", self.err)
        self.connection.assert_not_called()

    def test_no_retry_or_redirect_or_error_body_leak(self):
        for status in [302, 401, 429, 503]:
            self.assertNotEqual(self.cli("commit", *SEND, status=status,
                                         body=b"server_private_detail"), 0)
            self.assertIn(str(status), self.err)
            self.assertNotIn("server_private_detail", self.log)
            self.sent()
            self.connection.assert_called_once()

    def test_network_failure_no_retry(self):
        for error in [TimeoutError(self.key), ConnectionError(self.key)]:
            self.assertNotEqual(self.cli("pr", *SEND, fault=error), 0)
            self.assertRegex(self.err, "시간|네트워크|연결")
            self.sent()

    def test_invalid_or_oversized_reply_is_rejected(self):
        for body in [b"not json", b"{}", b"\xff", b" " * 70000 + completion(DRAFT)]:
            self.assertNotEqual(self.cli("pr", *SEND, body=body), 0)
            self.assertIn("응답", self.err)
            self.sent()


class OutputTests(Fixture):
    def test_commit_renders_one_title_and_two_changes_at_most(self):
        draft = dict(DRAFT, title="fix:\n" + "한" * 100,
                     changes=["하나\n상세", "둘", "셋"])
        self.assertEqual(self.cli("commit", *SEND, draft=draft), 0, self.log)
        self.sent()
        title, *rest = self.out.split("--- Commit Message ---\n")[1].splitlines()
        self.assertLessEqual(len(title), 72)
        self.assertTrue(title.startswith("fix: 한"))
        self.assertEqual([line for line in rest if line.startswith("- ")],
                         ["- 하나 상세", "- 둘"])

    def test_pr_sections_and_length(self):
        draft = dict(DRAFT, title=("수정\n" + "나" * 100))
        self.assertEqual(self.cli("pr", *SEND, draft=draft), 0, self.log)
        self.sent()
        title = self.out.split("--- PR Title ---\n")[1].splitlines()[0]
        self.assertLessEqual(len(title), 80)
        self.assertTrue(title.startswith("수정 나"))
        self.assertIn("--- PR Body ---", self.out)
        for header, field in [("Why", "why"), ("What", "changes"), ("How to Test", "tests")]:
            self.assertIn("## " + header + "\n- " + DRAFT[field][0], self.out)

    def test_invalid_output_never_prints_a_partial_draft(self):
        for key, value in [("why", []), ("changes", "not an array"), ("tests", ["  "]),
                           ("title", " \n"), ("title", None)]:
            self.assertNotEqual(self.cli("pr", *SEND, draft=dict(DRAFT, **{key: value})), 0)
            self.assertNotIn("--- PR Title", self.out)
            self.assertIn("응답", self.err)
            self.sent()


if __name__ == "__main__":
    unittest.main()
