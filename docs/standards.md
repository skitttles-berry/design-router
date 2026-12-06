# 규칙

## 생성 파일

- `repo/index.yaml`과 `repo/routes.yaml`은 `scripts/sync.py`만 기록한다. 손으로 고친 내용은 다음 sync에서 사라진다.
- `scripts/sync.py`는 `repo/meta.yaml`을 읽기만 한다. meta.yaml을 쓰는 코드를 넣지 않는다.
- 추출 규칙을 바꾸면 같은 커밋에 `uv run scripts/sync.py --offline`으로 다시 만든 두 생성 파일을 포함한다. 코드와 생성 파일이 어긋난 상태로 커밋하지 않는다.

## 결정성

- 입력(meta.yaml, clone 상태)이 같으면 두 생성 파일의 바이트가 같아야 한다. 위반 여부는 두 번 연속 실행한 뒤 해시를 비교해 판단한다.
- 파일 시스템 순회(`glob`, `os.walk`) 결과는 반드시 정렬해서 쓴다. 집합이나 사전의 순서에 출력이 의존하면 안 된다.
- 시각, 난수, 실행 환경 경로를 생성 파일에 넣지 않는다.

## 출력 계약

- index.yaml의 `skills[]` 필드 순서는 `id, name, path, category, group, invocation, description, short_description, default_prompt, argument_hint, subcommands, mentions_keys, preview, demo_prompt`이다.
- routes.yaml의 `skills[]` 필드 순서는 `id, category, group, summary, invocation, priority, mentions_keys, subcommands`이다.
- 값이 없는 선택 필드는 빈 값으로 쓰지 않고 키를 생략한다. `invocation`과 routes의 `priority`는 항상 기록한다.

## 의존성과 실행 환경

- Python 3.10 이상, PEP 723 인라인 의존성 `pyyaml>=6`만 쓴다. 새 의존성을 추가하지 않는다.
- 실행은 `uv run scripts/sync.py`로 한다. 별도 가상환경이나 requirements 파일을 두지 않는다.

## 경고와 종료 코드

- 데이터 문제(include 결과 없음, description 누락 등)는 `warn:`으로 시작하는 stderr 한 줄로 알리고 종료 코드는 0을 유지한다.
- git 명령 실패는 예외로 종료한다. 실패를 삼키고 이전 clone으로 계속 진행하지 않는다.
- 디버깅용 `print`를 남기지 않는다. stdout 출력은 source별 집계와 총계뿐이다.

## 검증 기준

자동 테스트는 없다. 변경 후 다음을 모두 확인한다.
1. `uv run scripts/sync.py --offline`의 종료 코드가 0이다.
2. 같은 명령을 한 번 더 실행했을 때 두 생성 파일의 해시가 같다.
3. routes.yaml의 스킬 수가 index.yaml과 같다.
4. 변경과 무관한 source의 스킬 수가 바뀌지 않았다.

검증에 fetch(옵션 없는 실행)를 쓰지 않는다. upstream이 바뀌어 수치 비교가 무의미해진다.

## clone 미러

- `repo/<owner>/<repo>/`는 git에서 추적하지 않는다(`.gitignore`의 `/repo/*/`).
- clone 안의 파일을 고치지 않는다. sync가 `reset --hard FETCH_HEAD`로 덮어쓴다.
- meta.yaml에서 source를 빼도 clone은 자동 삭제되지 않는다. 필요하면 직접 지운다.

## 커밋

- 형식은 Conventional Commits `<type>(<scope>): <subject>`이다. type은 `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `sec` 등을 쓴다.
- 제목은 한국어 50자 이내의 명사형 종결로 쓴다.
- 커밋 하나에는 논리적 변경 하나만 담는다.
- author는 `git config`의 user.name과 user.email이다. `--author`를 쓰지 않고 `Co-Authored-By` 같은 트레일러를 붙이지 않는다.
- `.env`, 키 값, `__pycache__`, `.serena`를 커밋하지 않는다.
- 코드를 바꿀 때 영향을 받는 `README.md`, `CLAUDE.md`, `AGENTS.md`, `docs/` 문서를 같은 커밋에서 현행화한다. `CLAUDE.md`와 `AGENTS.md`는 내용이 같아야 한다.

## 문서 문체

문서와 코드 주석은 한국어 문어체로 쓴다. em dash, en dash, 가운데점을 쓰지 않는다.
