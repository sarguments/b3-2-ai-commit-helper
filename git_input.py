"""Git 변경을 읽고 요청과 로그에 넣을 내용을 알려진 민감정보 패턴과 API 키 기준으로 걸러낸다"""

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

PRIVATE_PATH = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:rc|$|[./_-])|\.aws/|\.ssh/|\.netrc|\.npmrc|\.pypirc|"
    r"\.htpasswd|\.docker/config\.json|"
    r"id_(?:rsa|ed25519|ecdsa)|[^/]*(?:credential|secret|password|private[-_]?key))"
    r"|\.(?:pem|p12|pfx|key|kdbx|sqlite|db|jks|ovpn)$"
)
PRIVATE_BLOCK = re.compile(r"-----\s*(?:BEGIN|END) [^-]*PRIVATE KEY-----", re.I)
# re.compile로 패턴을 한 번 준비해 여러 줄에 재사용한다. 비밀번호 대입문은 값의 끝을 알기 어려워 줄 전체를 가린다.
SECRET_LINE = re.compile(
    r"(?i)(?:api[-_ ]?key|access[-_ ]?key|authorization|password|passwd|pwd|"
    r"secret|token|cookie|private[-_ ]?key)[\"']?\s*[:=]|"
    r"\bbearer\s+\S+|(?:https?|postgres(?:ql)?|mysql)://[^/\s]+@"
)
SECRET_VALUE = re.compile(
    r"(?i)[\w.+-]+@[\w.-]+|(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[\w-]{8,}"
    r"|AKIA[A-Z0-9]{16}|eyJ[\w-]+\.[\w-]+\.[\w-]+"
)


def printable(value):
    """표시할 수 없는 문자를 공백으로 바꾼다"""
    return "".join(c if c.isprintable() else " " for c in value)


def mask(line, key):
    """문자열을 자르기 전에 줄 전체를 검사해 민감정보 패턴이 중간에서 끊겨 누락되는 일을 막는다"""
    if SECRET_LINE.search(line) or PRIVATE_BLOCK.search(line):
        return "[REDACTED]"
    if key:
        line = line.replace(key, "[REDACTED]")
    return SECRET_VALUE.sub("[REDACTED]", printable(line))


def allowed(path, key):
    """전송 범위를 벗어나거나 민감한 값을 포함한 경로를 거절한다"""
    return (
        0 < len(path) <= 256
        and path.isprintable()
        and not PRIVATE_PATH.search(path)
        and mask(path, key) == path
    )


def run_git(*args):
    # 다른 저장소로 바뀌거나 입력 요청이 뜨고 API 키가 Git에 상속되는 일을 막는다
    """제한된 환경으로 Git을 실행하고 표준 출력 바이트를 반환한다. 실패는 ValueError로 바꾼다"""
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR", "SYSTEMROOT")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    command = ["git", "--no-pager", *args]
    try:
        # subprocess.run은 Git이 끝날 때까지 기다린다. 인자를 목록으로 넘겨 파일명이 셸 명령으로 해석되지 않게 한다.
        # check=True이면 종료 코드가 0이 아닐 때 예외가 나므로 조회 실패를 빈 변경 목록과 구별할 수 있다.
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, env=env, timeout=15, check=True)
    except FileNotFoundError:
        raise ValueError("Git 실행 파일이 없습니다. Git 설치를 확인하세요.") from None
    except subprocess.TimeoutExpired:
        raise ValueError("Git 수집 시간이 초과됐습니다. 변경 범위를 줄이세요.") from None
    except (OSError, subprocess.CalledProcessError):
        raise ValueError("Git 조회 실패: 프로젝트 루트와 저장소 상태를 확인하세요.") from None
    if len(result.stdout) > 2_000_000:
        raise ValueError("Git 출력이 너무 큽니다. 변경 범위를 줄이세요.")
    return result.stdout


def git(*args):
    """현재 폴더의 .git과 작업 트리만 대상으로 Git을 실행한다"""
    return run_git(
        "--git-dir=.git", "--work-tree=.", "--literal-pathspecs",
        "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
        "-c", "core.quotePath=false", "-c", "core.bigFileThreshold=512k", *args,
    )


def preflight():
    """status와 diff 전에 간접 설정이나 외부 프로그램을 실행할 수 있는 설정을 거부한다"""
    metadata = Path(".git")
    if metadata.is_symlink() or not metadata.is_dir():
        raise ValueError("일반 .git 디렉터리가 있는 Git 프로젝트 루트에서 실행하세요.")
    config = metadata / "config"
    if config.is_symlink() or not config.is_file():
        raise ValueError("일반 저장소 설정(.git/config)이 필요합니다.")
    for name in ("commondir", "config.worktree"):
        alternate = metadata / name
        if alternate.exists() or alternate.is_symlink():
            raise ValueError("별도 Git worktree 설정은 지원하지 않습니다.")

    # Git 문법으로 지정한 설정 파일만 읽는다. 저장소 탐색·다른 설정 포함·객체 가져오기는 하지 않는다
    # 설정값을 읽지 않고 항목 이름만 확인한다
    keys = run_git("--git-dir=/dev/null", "config", "--file=.git/config", "--no-includes",
                   "--null", "--name-only", "--list").lower().split(b"\0")
    for key in keys:
        if key.startswith(b"filter."):
            raise ValueError("외부 Git filter 설정이 있는 저장소는 지원하지 않습니다.")
        if key.startswith((b"include.", b"includeif.")) or key == b"extensions.worktreeconfig":
            raise ValueError("Git include 또는 별도 worktree 설정이 있는 저장소는 지원하지 않습니다.")
        if key == b"extensions.partialclone" or (
            key.startswith(b"remote.") and key.endswith(b".promisor")
        ):
            raise ValueError("필요할 때 원격 객체를 받는 Git 저장소는 지원하지 않습니다.")


@dataclass
class Budget:
    files: int
    lines: int
    chars: int
    limited: bool = False

    def diff(self, path, staged, key):
        """파일 차이에서 민감정보를 가리고, 반환한 분량만큼 공용 줄·문자 한도를 줄인다"""
        if not self.lines or not self.chars:
            self.limited = True
            return ""
        flags = ["--cached"] if staged else []
        raw = git("diff", *flags, "--no-ext-diff", "--no-textconv", "--no-color",
                  "--no-renames", "--ignore-submodules=all", "--unified=1", "--", path)
        text = raw.decode("utf-8", errors="replace")
        if PRIVATE_BLOCK.search(text):
            self.limited = True
            return ""
        output = []
        for line in text.splitlines():
            if not self.lines or not self.chars:
                self.limited = True
                break
            if len(line) > 1000:
                self.limited = True
                continue
            clean = mask(line, key) + "\n"
            if len(clean) > self.chars:
                self.limited = True
                break
            output.append(clean)
            self.lines -= 1
            self.chars -= len(clean)
        return "".join(output)


def collect(safe_mode, key):
    """파일별 스테이징·작업 트리 변경, 전체 변경 건수, 생략 여부를 반환한다"""
    preflight()
    status = git("status", "--porcelain=v1", "-z", "--no-renames",
                 "--ignore-submodules=all", "--untracked-files=normal")
    budget = Budget(3, 60, 4000) if safe_mode else Budget(10, 200, 12000)
    files = []
    records = status.rstrip(b"\0").split(b"\0") if status else []
    for record in records:
        if len(files) >= budget.files:
            budget.limited = True
            break
        path = os.fsdecode(record[3:])
        if not allowed(path, key):
            budget.limited = True
            continue
        xy = record[:2].decode("ascii")
        item = {"status": xy, "path": path, "staged": "", "unstaged": ""}
        if xy != "??":
            if xy[0] != " ":
                item["staged"] = budget.diff(path, True, key)
            if xy[1] != " ":
                item["unstaged"] = budget.diff(path, False, key)
        files.append(item)
    return files, len(records), budget.limited
