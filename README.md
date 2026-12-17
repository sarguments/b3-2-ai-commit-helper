# Git 변경으로 커밋·PR 초안 쓰기

`commit`은 한 줄 제목과 핵심 변경을, `pr`은 제목과 Why / What / How to Test를 만든다. PR(Pull Request)은 다른 브랜치의 변경을 검토하고 합쳐 달라는 요청이다. **기본 실행은 API에 보낼 JSON(데이터를 구조화한 텍스트)만 보여 준다.** 실제 초안을 받으려면 API 키와 승인한 HTTPS 주소, `--send`가 모두 필요하다. 이 도구는 커밋, 푸시, PR 등록을 하지 않는다.

실습에는 공개 가능한 예제 데이터만 쓴다.

**시작점:** [`main.py`](main.py)가 실행 진입점이다. 아래 미리보기부터 확인한다.

**검증 상태:** 2026-12-15 민감정보 없는 예제 변경으로 코디세이 Public API를 실제 호출해 커밋 메시지와 PR 초안을 받았다([실제 API 확인](#실제-api-확인-2026-12-15)). 2026-12-16 로컬 테스트 28건도 통과했다.

## 주요 파일과 폴더

- [`main.py`](main.py): `commit`과 `pr` 명령을 받는 실행 진입점이다.
- [`git_input.py`](git_input.py): 로컬 Git의 diff(변경 전후의 차이)를 읽고 보낼 범위를 줄이며 민감정보를 가린다.
- [`draft_api.py`](draft_api.py): API 요청을 보내고 응답 형식을 검증한다.
- [`tests/`](tests/): 네트워크 없이 실행하는 예제와 테스트를 둔다.

## 키 없이 먼저 실행하기

Python 3.10 이상과 Git이 필요하다. 별도 패키지나 설치 과정은 없다. 소스 폴더에서 실행한다.

```sh
python3 --version
git --version
python3 -B main.py --help
python3 -B -m tests.demo
```

마지막 명령은 임시 Git 저장소에 예제 변경을 만들고 HTTPS 연결만 가짜 객체로 바꿔 두 결과를 보여 준다. 실제 AI 생성이나 네트워크 통신은 없다. 아래는 같은 고정 응답의 출력이다.

```text
--- Commit Message ---
fix: 빈 이름 처리

- 입력값 공백 제거
- 빈 이름 거부
```

```text
--- PR Title ---
fix: 빈 이름 처리

--- PR Body ---
## Why
- 빈 이름 저장 방지

## What
- 입력값 공백 제거
- 빈 이름 거부

## How to Test
- 공백만 입력해 거부되는지 확인
```

### 이름 검사 코드가 PR 초안이 되기까지

위 예제는 이름 양쪽의 공백을 지우고 빈 이름을 거부하는 코드를 임시 저장소에 추가한다. `python3 -B -m tests.demo`를 실행하면 다음 순서를 따라갈 수 있다.

1. **수집** — [git_input.py](git_input.py)의 `subprocess.run`이 Git을 별도 프로세스로 실행한다. `status`에서 변경 파일을 찾고, 예제처럼 스테이징한 파일은 `diff --cached`에서 `input().strip()` 같은 변경 줄을 읽는다.
2. **가리기** — `mask`가 정규표현식으로 문자열의 패턴을 찾는다. 예를 들어 `+email = "demo@example.com"`에서는 이메일 부분을, `+password = "예시"`에서는 줄 전체를 `[REDACTED]`로 바꾼다.
3. **요청** — [draft_api.py](draft_api.py)의 `make_request`는 출력 규칙과 변경 내용을 별도 메시지에 넣는다. `pr`은 변경 배경과 테스트 방법까지 요청한다. 예제는 HTTPS 연결을 모의 객체로 바꿔 같은 요청을 외부로 보내지 않고 검사한다.
4. **출력** — 서버 응답에서 첫 번째 답변을 꺼내고, 답변 안의 JSON 문자열을 다시 읽는다. `render`가 `why`, `changes`, `tests`를 각각 Why, What, How to Test로 배치한다. 예를 들어 `tests`가 빈 목록이면 검증 방법을 지어내지 않고 오류를 표시한다.

## 내 변경 검토하기

도구 저장소 루트에서 시작한다. `helper`는 이 도구의 실행 파일이고, `target_repo`는 변경을 읽을 저장소의 경로다. 같은 저장소를 검토하려면 `target_repo="$(pwd -P)"`를 사용한다. 대상은 신뢰하는 로컬 저장소로 제한하고 실행 중 Git 설정을 바꾸지 않는다.

```sh
helper="$(pwd -P)/main.py"
target_repo="/path/to/target-repo"
(
  cd "$target_repo" || exit 1
  python3 -B "$helper" commit --safe-mode
  python3 -B "$helper" pr --why '빈 이름이 저장됨' --requirements '기존 오류 코드 유지' --safe-mode
)
```

이 예시는 미리보기만 한다. 괄호 안에서만 검토 대상 폴더로 이동하므로 실행이 끝나면 원래 폴더에 남는다.

- `git status`에서 표시한 첫 글자는 스테이징 영역, 둘째 글자는 작업 트리 상태다. `git diff --cached`와 `git diff`를 구분하므로 커밋에 넣지 않을 수정이 섞이지 않았는지 확인한다.
- `??`는 미추적 파일이나 디렉터리다. 경로만 포함하고 내용은 읽지 않는다. 이름 변경은 삭제와 추가로 보며 하위 모듈은 제외한다. 이미 커밋한 브랜치 간 차이는 수집하지 않는다.
- 변경이 없으면 `변경 사항이 없습니다.`가 나오고, 보호 규칙으로 모든 항목이 빠진 경우도 요청 없이 종료한다. 미리보기에서는 미추적 경로를 확인할 수 있지만, 전송할 diff가 0줄이면 `--send`도 호출 없이 종료한다. 새 파일의 내용을 포함하려면 직접 확인한 파일만 스테이징한 뒤 미리보기를 다시 확인한다.
- 변경 수집 전에 실제 `.git/config`의 항목 이름만 확인한다. Git 필터(파일을 읽을 때 지정한 명령을 거치게 하는 설정, 예: 큰 파일을 따로 보관하는 LFS), 다른 설정 파일을 끌어오는 `include`/`includeIf`, 한 저장소를 여러 폴더로 나눠 쓰는 worktree의 별도 설정, 원격 객체를 지연 다운로드하는 저장소는 지원하지 않는다. diff를 읽는 동안 이 도구가 모르는 명령이 실행되거나 네트워크 접속이 일어날 수 있어서다. 이 경우 설정을 실행하거나 바꾸지 않고 중단한다.
- 검토할 JSON은 표준 출력, 파일 목록·생략 경고·호출 횟수는 표준 오류에 표시한다. 미리보기와 실제 실행 사이에 변경이 생기면 다시 확인한다. 각 실행은 현재 상태를 새로 읽는다.

## 승인된 API로 초안 받기

키는 `AI_API_KEY` 환경변수로만 설정한다. 키를 코드, 인수, 화면 캡처, Git 파일에 넣지 않는다. 다음은 Bash 또는 zsh용 예다. 주소는 예시 전용이며, 조직이 허용한 **전체 HTTPS 경로**로 바꾼 뒤 실행한다. 해당 서버에 키와 코드가 전달되므로 같은 서비스의 키인지 먼저 확인한다. 위에서 `helper`와 `target_repo`를 설정한 같은 터미널에서 이어서 실행한다.

```sh
printf 'API key: '
read -rs AI_API_KEY
printf '\n'
export AI_API_KEY
endpoint='https://draft.example.invalid/v1/chat/completions'

# 각 명령은 별도의 유료 요청이 될 수 있다. 필요한 명령만 실행한다.
(
  cd "$target_repo" || exit 1
  python3 -B "$helper" commit --safe-mode --send --endpoint "$endpoint"
  python3 -B "$helper" pr --why '빈 이름이 저장됨' --requirements '기존 오류 코드 유지' \
    --safe-mode --send --endpoint "$endpoint" \
    --model gpt-4o-mini --temperature 0.2 --max-tokens 800
)

unset AI_API_KEY
```

실제 전송은 인증 헤더 `Authorization: Bearer …`와 JSON 본문으로 POST 한 번만 시도한다. 자동 재시도와 리디렉션은 없다. 주소에는 인증정보, 쿼리(`?` 뒤 값), 프래그먼트(`#` 뒤 값)나 API 키(인코딩 포함)를 넣을 수 없다. 응답 대기 제한은 20초, 응답 본문은 최대 64 KiB다.

| 옵션 | 기본값과 선택 기준 |
| --- | --- |
| `--model` | `gpt-4o-mini`. 서버가 지원하는 Chat Completions(OpenAI식 대화 요청 형식) 모델 ID로 바꾼다. |
| `--temperature` | 0.2 (0~2). 다음 단어를 고를 때 무작위성을 정한다. 낮을수록 같은 입력에 같은 표현이 나오기 쉽고 결합도(앞뒤 문장과 diff 내용에 맞게 이어지는 정도)가 높다. 높을수록 표현이 다양해지는 대신 diff에 없는 내용을 덧붙이거나 문장 연결이 어색해질 위험이 커진다. 커밋 메시지는 사실을 정확히 옮기는 게 중요해 낮은 값을 기본으로 했다. |
| `--max-tokens` | 800 (1~4,096). 출력 길이 상한이다. 단위는 모델이 글자를 묶어 세는 토큰이다. 모델이 한 번에 다루는 문맥(컨텍스트) 창은 입력과 출력이 함께 쓰므로, diff가 길수록 출력에 남는 몫이 줄어든다. 너무 작으면 JSON이 중간에 끊기고, 너무 크면 비용과 응답 시간이 늘 수 있다. 그래서 입력 쪽 diff 양도 따로 제한한다(아래 전송 범위). |
| `--why`, `--requirements` | 각각 최대 500자. diff만으로 알기 어려운 배경과 지켜야 할 조건을 적는다. |
| `--safe-mode` | 이미 적용되는 마스킹(민감정보 가리기)과 전송량 제한을 유지하면서 최대 입력량을 더 줄인다. |

`-model`, `-temperature`, `-max-tokens`, `-safe-mode`도 지원한다.

### 전송 범위

| 모드 | 최대 항목 | diff 합계 | diff 문자 합계 |
| --- | ---: | ---: | ---: |
| 기본 | 10 | 200줄 | 12,000자 |
| `--safe-mode` | 3 | 60줄 | 4,000자 |

두 모드 모두 파일 경로를 256자로 제한하고 1,000자보다 긴 diff 줄을 생략한다. `.env`, 인증 파일, 개인 키 등은 제외하며 이메일, 알려진 토큰 형식과 비밀번호 대입문 등을 마스킹한다. 제한은 파일명과 프롬프트까지 합친 전체 토큰 수가 아니다. **마스킹은 완전하지 않다.** 고객 정보, 내부 URL, 여러 줄에 걸친 비밀값 등이 남으면 전송하지 않는다. 미리보기 자체도 공개 로그에 붙이지 않는다.

### 응답 형식과 오류

서버는 `model`, `temperature`, `max_tokens`, `messages`를 받고 `choices[0].message.content`에 아래 형태의 JSON **문자열**을 반환해야 한다. 코드 블록으로 감싸지 않는다.

```json
{"title":"한 줄 제목","changes":["핵심 변경"],"why":["배경"],"tests":["검증 방법"]}
```

커밋에는 `title`과 `changes`만 필요하다. 커밋 제목은 50자를 권장하고 72자까지, PR 제목은 80자까지 한 줄로 정리한다. 변경은 최대 두 개, PR 배경과 테스트 방법은 각각 최대 네 개의 불릿으로 표시한다. 각 필드의 개별 문자열은 최대 2,048자다. 필수 목록이 비었거나 응답이 잘리면 불완전한 초안 대신 오류를 낸다.

**재생성 대신 후처리를 고른 이유.** 형식이 틀린 응답을 받았을 때 다시 생성하게 할 수도 있고, 받은 응답을 코드로 검사·정리할 수도 있다.

| 기준 | 자동 재생성 | 후처리(이 도구의 선택) |
| --- | --- | --- |
| 정확도 | 다시 받아도 같은 실수를 할 수 있고, 매번 내용이 바뀌어 무엇을 검토했는지 흐려진다 | 모델이 쓴 문장은 그대로 둔다. 코드가 손대는 건 공백, 민감정보, 긴 제목, 넘치는 불릿뿐이다 |
| 제어성 | 몇 번 만에 통과할지 알 수 없다 | 제목 길이와 불릿 수 규칙을 코드가 매번 똑같이 적용한다. 필수 목록이 비었거나 응답이 잘리면 오류로 멈춘다 |
| 효율성 | 실패할 때마다 유료 요청이 늘어난다 | 명령당 요청 1회로 끝난다. 다시 받을지는 사용자가 정한다 |

그래서 모델에는 자유 형식 Markdown 대신 JSON을 요청하고, 길이와 목록 개수는 코드로 맞추며, 검증할 수 없으면 자동으로 다시 부르지 않고 오류를 낸다.

**AI 초안의 한계와 검토.** 모델은 diff에 없는 동기나 테스트 결과를 그럴듯하게 지어낼 수 있다. 학습 데이터의 습관 때문에 특정 표현이나 영어식 커밋 관례로 치우치는 편향이 생길 수 있고, 같은 변경도 설정에 따라 다르게 요약한다. 마스킹도 완전하지 않다. 그래서 출력은 항상 초안으로 표시하고 다음 순서로 검토한다.

1. 제목과 불릿이 실제 diff(`git diff --cached`)와 맞는지 대조한다.
2. How to Test에 적힌 테스트를 실제로 실행했는지 확인하고, 하지 않은 것은 지운다.
3. 과장·추측 표현과 민감정보가 없는지 본 뒤 직접 커밋하거나 PR에 붙인다.

- `AI_API_KEY` 오류: 현재 셸에 환경변수를 설정했는지 확인한다.
- HTTP 401/403: 키와 권한을 확인한다. 429: 사용량과 요청 한도를 확인한다.
- 연결·인증서 오류: 승인된 HTTPS 주소와 네트워크 상태를 확인한다.
- 응답 형식 오류: 호환 API인지, 출력 예산이 충분한지 확인한다. 다시 실행하면 새 요청에 비용이 들 수 있다.

## 매개변수 비교

같은 예제 변경을 두고 미리보기의 `--max-tokens`만 바꾸면 요청에서 달라지는 값을 확인할 수 있다. 앞의 절에서 `helper`와 `target_repo`를 설정하고, 공개 가능한 변경만 들어 있는 실습 저장소를 사용한다.

```sh
(
  cd "$target_repo" || exit 1
  python3 -B "$helper" pr --safe-mode
  python3 -B "$helper" pr --safe-mode --max-tokens 400
)
```

임시 저장소의 같은 스테이징 변경으로 비교했을 때, 요청 JSON의 `max_tokens`만 `800`에서 `400`으로 바뀌고 모델·온도·메시지 내용은 동일했다. 두 명령 모두 API 호출은 0회였다. 이 결과는 요청 설정 비교다.

**실제 출력 비교 (2026-12-17).** 아래 [실제 API 확인](#실제-api-확인-2026-12-15)의 1단계와 같은 `greet.py` 변경으로 코디세이 Public API(`gpt-5.4-mini`)에 `commit --safe-mode`를 7번 보냈다. 각 줄은 서로 다른 요청이다.

| 설정 | 횟수 | 커밋 제목 | 본문 | 관찰 |
| --- | ---: | --- | --- | --- |
| `temperature 0.2`, `max_tokens 800` | 2 | `greet.py 입력 검증 추가` | "…발생시키도록 변경함", "기존 인사 문자열은 그대로 유지함" | 두 번 모두 글자까지 같다 |
| `temperature 1.2`, `max_tokens 800` | 2 | `greet 입력 검증 추가` | "…제거하도록 변경했습니다.", "빈 이름이면 ValueError를 발생시키도록 검증을 추가했습니다." | 두 번 모두 같지만 0.2와 말투·파일명 표기가 다르다 |
| `temperature 2.0`, `max_tokens 800` | 1 | `greet 입력값 검증 추가` | "…양끝 공백을 제거한 뒤…", "기존 인사 문자열 반환 로직은 유지함" | 또 다른 표현이다 |
| `temperature 0.2`, `max_tokens 60` | 1 | `greet.py에 이름 검증 추가` | 불릿 두 개 정상 | 이 짧은 변경에는 60으로도 충분했다 |
| `temperature 0.2`, `max_tokens 16` | 1 | 없음 | 없음 | 응답이 잘려 `[오류] API 응답 오류`로 끝났다. 반쪽 초안을 출력하지 않는다 |

- 온도를 올릴수록 같은 변경을 다른 단어와 말투로 설명했다. 핵심 사실(공백 제거, 빈 이름이면 `ValueError`)은 모든 설정에서 유지됐다.
- 이번 짧은 변경에서는 같은 온도로 두 번 보낸 결과가 1.2에서도 같았다. 온도가 높으면 결과가 **달라질 수 있다**는 뜻이지 매번 달라진다는 보장은 아니며, 변경이 길고 표현할 거리가 많을수록 차이가 커진다.
- `max_tokens`는 이번 출력(제목 1줄+불릿 2개)보다 작으면 응답이 잘린다. 잘린 JSON은 형식 검사에서 걸러져 오류가 된다.

## 검증

```sh
python3 -B -m unittest discover -s tests -v
```

로컬 테스트는 합성 파일과 가짜 HTTPS 연결만 사용한다. 실제 서버의 지원 모델·응답 품질·과금과 GitHub 업로드 여부는 이 테스트로 확인하지 않는다.

### 실제 API 확인 (2026-12-15)

코디세이 Public API의 OpenAI 호환 주소로 `commit`과 `pr`을 각각 한 번 호출했다. 오류 경로 두 가지도 함께 확인했다.

**1. 입력으로 쓸 변경 만들기.** 임시 저장소에 함수 하나를 커밋한 뒤, 이름 공백을 지우고 빈 이름을 거부하는 수정을 스테이징한다.

```sh
helper="$(pwd -P)/main.py"
practice="$(mktemp -d)"
cd "$practice"
git init -q -b main
printf 'def greet(name):\n    return f"안녕하세요, {name}님"\n' > greet.py
git add greet.py
git -c user.name=practice -c user.email=practice@example.invalid commit -qm "Add greet"
printf 'def greet(name):\n    name = name.strip()\n    if not name:\n        raise ValueError("이름을 입력하세요")\n    return f"안녕하세요, {name}님"\n' > greet.py
git add greet.py
```

**2. 실제 호출.** 키는 화면에 보이지 않게 입력한다.

```sh
printf 'API key: '; read -rs AI_API_KEY; printf '\n'; export AI_API_KEY
endpoint='https://copa.codyssey.kr/v1/chat/completions'
python3 -B "$helper" commit --safe-mode --send --endpoint "$endpoint" --model gpt-5.4-mini
python3 -B "$helper" pr --why '빈 이름이 그대로 인사말에 들어감' --requirements '기존 인사 문구 유지' \
  --safe-mode --send --endpoint "$endpoint" --model gpt-5.4-mini
unset AI_API_KEY
```

**3. 실제 출력.** 표준 오류의 진행 표시는 줄였다. 모델 응답이라 다시 실행하면 문구가 달라질 수 있다.

```text
[Git] 변경 1개 중 1개 포함 · diff 10줄
  M  greet.py
[INFO] AI API 호출: 1회
--- Commit Message ---
greet.py 입력 검증 추가

- greet(name)에서 이름 앞뒤 공백을 제거한 뒤, 비어 있으면 ValueError("이름을 입력하세요")를 발생시키도록 변경함
- 기존 인사 문자열은 그대로 유지함
```

```text
[INFO] AI API 호출: 1회
--- PR Title ---
빈 이름 입력 시 예외 처리 추가

--- PR Body ---
## Why
- 빈 이름이 그대로 인사말에 들어감

## What
- staged: greet.py에서 이름을 strip한 뒤 비어 있으면 ValueError("이름을 입력하세요")를 발생시키도록 변경
- staged: 기존 인사 문구는 그대로 유지하면서 유효한 이름만 인사말에 사용

## How to Test
- greet.py에 대해 이름이 공백인 경우와 정상 이름인 경우를 각각 호출해 동작을 확인
- 기존 인사 문구가 변경되지 않았는지 문자열 결과를 비교해 검증
```

**4. 원문 기준과 대조**

| 확인 항목 | 기준 | 결과 |
| --- | --- | --- |
| 커밋 제목 | 1줄, 50자 권장·최대 72자 | 17자 1줄 |
| 커밋 본문 | 변경 파일 언급 또는 핵심 변경 1~2개 불릿 | `greet.py` 언급, 불릿 2개 |
| PR 제목 | 1줄, 최대 80자 | 18자 1줄 |
| PR 본문 | Why·What·How to Test 헤더와 각 1개 이상 불릿 | 불릿 1·2·2개 |
| 호출 횟수 | 명령당 1회 권장 | 각 1회 |
| 매개변수 | 기본 `temperature 0.2`, `max_tokens 800` | 서버가 그대로 받음 |
| 키 없이 `--send` | 원인 포함 오류 | `[오류] AI_API_KEY 환경변수가 없거나 유효하지 않습니다.`, 호출 0회 |
| 변경 없는 저장소 | 안내 후 종료 | `변경 사항이 없습니다.`, 호출 0회 |
