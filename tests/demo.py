"""Reproduce the documentation examples using only an isolated fixture."""

from tests.test_cli import Fixture, SEND


def demo():
    example = Fixture()
    try:
        example.setUp()
        example.file.write_text(
            "name = input().strip()\nif not name:\n    raise ValueError('이름 필요')\n",
            encoding="utf-8",
        )
        example.git("add", "--", str(example.file))
        for command in ("commit", "pr"):
            code = example.cli(command, *SEND, "--why", "빈 이름 저장 방지")
            example.assertEqual(code, 0, example.err)
            example.sent()
            print(f"[예시: {command} / 고정 응답, 실제 통신 0회]")
            print(example.out)
    finally:
        example.doCleanups()


if __name__ == "__main__":
    demo()
