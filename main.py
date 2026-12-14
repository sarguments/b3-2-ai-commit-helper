"""코디세이 B3-2. Git 변경 요약을 확인한 뒤 커밋·PR 초안을 요청한다"""

import argparse
import json
import os
import re
import sys

from draft_api import destination, generate, make_request, render
from git_input import collect, mask


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # 기본 오류 메시지는 알 수 없는 옵션을 그대로 출력해 인증정보가 드러날 수 있다
        """원래 인자를 노출하지 않는 오류 메시지로 실행을 중단한다"""
        super().error("잘못된 옵션 또는 인수입니다. --help를 확인하세요. 키는 AI_API_KEY로만 설정합니다.")


def options():
    """명령행 옵션을 읽고 모델 이름·출력 한도·설명 길이를 확인한다"""
    parser = Parser(
        description="Git 변경으로 커밋·PR 초안 작성. 기본은 API 요청 본문 미리보기입니다.",
        allow_abbrev=False,
    )
    parser.add_argument("command", choices=("commit", "pr"))
    parser.add_argument("--model", "-model", default="gpt-4o-mini", help="모델 ID")
    parser.add_argument("--temperature", "-temperature", default=0.2, type=float,
                        help="표현 다양성 0~2 (기본 0.2)")
    parser.add_argument("--max-tokens", "-max-tokens", default=800, type=int,
                        help="출력 토큰 상한 1~4096 (기본 800)")
    parser.add_argument("--why", default="", help="변경 배경 (최대 500자)")
    parser.add_argument("--requirements", default="", help="요구사항 (최대 500자)")
    parser.add_argument("--safe-mode", "-safe-mode", action="store_true",
                        help="추가 제한: 최대 3개 파일, diff 60줄·4,000자")
    parser.add_argument("--endpoint", default="", help="승인한 HTTPS API 전체 주소")
    parser.add_argument("--send", action="store_true", help="미리보기 대신 API 요청 1회")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,95}", args.model):
        raise ValueError("모델 ID 형식 오류")
    if not 0 <= args.temperature <= 2 or not 1 <= args.max_tokens <= 4096:
        raise ValueError("temperature는 0~2, max-tokens는 1~4096이어야 합니다.")
    if max(len(args.why), len(args.requirements)) > 500:
        raise ValueError("변경 배경·요구사항은 각각 최대 500자입니다.")
    return args


def main():
    """기본은 요청만 미리 보고, 명시한 경우에만 API를 호출해 초안을 출력한다"""
    calls = 0
    try:
        args = options()
        key = os.environ.get("AI_API_KEY", "").strip()
        target = destination(args.endpoint, key) if args.send else None
        if mask(args.model, key) != args.model:
            raise ValueError("모델 ID에 민감한 값이 있습니다.")
        files, count, limited = collect(args.safe_mode, key)
        if not count:
            print("변경 사항이 없습니다.")
            return 0
        if not files:
            print("모든 변경이 보호 규칙으로 제외됐습니다.")
            return 0

        lines = sum(len(f[k].splitlines()) for f in files for k in ("staged", "unstaged"))
        print(f"[Git] 변경 {count}개 중 {len(files)}개 포함 · diff {lines}줄", file=sys.stderr)
        for item in files:
            print(f"  {item['status']} {item['path']}", file=sys.stderr)
        if limited:
            print("[주의] 보호 규칙 또는 크기 제한으로 일부 입력을 생략했습니다.", file=sys.stderr)

        if args.send and lines == 0:
            print("보낼 diff가 없습니다. 새 파일은 내용을 확인한 뒤 필요한 파일만 스테이징하세요.")
            return 0

        request = make_request(args, files, limited, key)
        body = json.dumps(request, ensure_ascii=False).encode("utf-8")
        if not args.send:
            print("[미리보기] 외부 전송 없음. 민감정보와 생략된 변경을 확인하세요.", file=sys.stderr)
            print(body.decode("utf-8"))
            return 0

        if not re.fullmatch(r"[!-~]+", key):
            raise ValueError("AI_API_KEY 환경변수가 없거나 유효하지 않습니다.")
        calls = 1
        draft = generate(target, body, key)
        print(render(args.command, draft, key))
        print("[검토] 초안입니다. 변경 내용과 테스트 방법을 직접 확인하세요.", file=sys.stderr)
        return 0
    except ValueError as error:
        print(f"[오류] {error}", file=sys.stderr)
        return 1
    finally:
        print(f"[INFO] AI API 호출: {calls}회", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
