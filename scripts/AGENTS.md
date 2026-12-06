# scripts/

## 범위

`sync.py` 하나가 이 디렉토리의 전부다. 하는 일은 다음과 같다.
- meta.yaml 읽기
- clone 최신화 (git CLI)
- SKILL.md frontmatter, 명령표, `agents/openai.yaml`, 텍스트 파일 내 API 키 이름, 미리보기 파일(`demo/` 아래, 없으면 스킬 디렉토리 바로 아래) 경로 추출
- `repo/index.yaml`, `repo/routes.yaml` 기록
- stderr 경고

이 디렉토리의 범위가 아닌 것:
- `repo/meta.yaml` 수정: 사람이나 managing-skills 스킬이 편집한다.
- clone 안의 파일 수정이나 스킬 코드 실행
- 라우팅 판단 (using-design-skills 스킬의 몫)
- 요약 생성용 외부 API 호출

## 불변 조건

- `META`를 쓰기 모드로 열지 않는다.
- 같은 입력이면 `INDEX`, `ROUTES` 출력 바이트가 같다. `glob`, `os.walk` 결과는 정렬한 뒤 쓴다.
- 스킬 항목의 키 순서는 `index()`의 딕셔너리 리터럴 순서가 곧 출력 순서다. routes 항목은 `route()`의 리터럴 순서다. 순서를 바꾸면 계약이 바뀐다.
- 값이 `None`이거나 빈 리스트인 선택 필드는 기록 직전에 걸러 키를 생략한다.
- 불리언 의미의 frontmatter 값은 `str(v).lower()`로 비교한다. 깨진 frontmatter의 fallback 파서가 모든 값을 문자열로 돌려주기 때문이다.
- 데이터 문제는 `warn:` stderr로 알리고 계속 진행한다. git 실패는 `check=True`로 예외를 낸다.

## 구현 패턴

- 의존성은 PEP 723 헤더의 `pyyaml>=6` 하나다. 표준 라이브러리로 되는 일에 패키지를 추가하지 않는다.
- 추출 규칙 하나당 작은 함수 하나를 둔다 (`openai_meta`, `invocation`, `category`, `subcommands`, `mentions_keys`, `demo_file`, `summarize`, `truncate`). `index()`가 조합하고 `route()`가 파생한다.
- 분야에서 그룹으로 가는 대응은 `group_map()`이 meta.yaml을 한 번 읽어 만들고 `index()`에 넘긴다. 그룹 없는 분야 경고는 `main()`이 분야마다 한 번만 낸다.
- 상수(`SUMMARY_MAX`, `KEY_RE`, `KEY_EXTS`)는 모듈 상단에 둔다.
- 주석은 코드로 드러나지 않는 이유만 한 줄로, 한국어 문어체로 쓴다.
- YAML 쓰기는 `dump()` 하나로 통일한다 (`sort_keys=False`, `allow_unicode=True`, `width=1000`).

## 테스트 기준

자동 테스트는 없다. 변경 후 확인할 사항:
- `uv run scripts/sync.py --offline`의 종료 코드가 0이고, 연속 2회 실행 결과의 해시가 같다.
- 수치를 직전 커밋의 생성 파일과 비교한다: 총 스킬 수, manual 수, impeccable 하위 명령 수(2026-12-05 기준 index 24, routes 23).
- 추출 함수를 바꿀 때 확인할 경계 사례:
  - 문자열 `"false"`인 `disable-model-invocation`은 `auto`
  - openai.yaml이 없거나 딕셔너리가 아님
  - 명령표 행의 칸 부족
  - 200자 경계 (200자는 그대로, 201자 이상은 199자에 `…`)
  - `test`, `tests` 디렉토리와 중첩 SKILL.md 디렉토리 건너뛰기
  - `category_from_path` 범위 밖이면 분야 없음
- 다른 코드에서 `sync`를 import해 확인했다면 `scripts/__pycache__/`를 지운다.
