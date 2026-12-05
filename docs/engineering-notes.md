# 엔지니어링 노트

## 저장소별 SKILL.md 위치와 사본

- **증상**: source를 추가했더니 같은 스킬이 수십 번 인덱싱되거나 skill id 중복 경고가 쏟아진다.
- **원인**: 저장소가 에이전트별 배포 사본을 여러 벌 둔다. pbakaus/impeccable은 `.claude/`, `.cursor/` 등 20여 개 사본이 있고, nextlevelbuilder/ui-ux-pro-max-skill은 `cli/assets/skills`에 사본이 있다.
- **대응**: 정규 사본 한 벌만 `include`로 지정한다. impeccable은 `plugin/skills/*/SKILL.md`, ui-ux-pro-max는 `.claude/skills/*/SKILL.md`다. anthropics/skills는 문서, 개발 스킬이 섞여 있어 디자인 스킬을 경로로 하나씩 지정한다(2026-12-05 기준 6개).
- **확인**: `--offline` 실행 후 stderr에 id 중복 경고가 없는지 본다.

## 중첩 스킬

- codeswithroh/tastemaker는 `skills/tastemaker/` 안에 하위 스킬 `ideagram/`이 있어 `include`가 재귀 glob(`skills/**/SKILL.md`)이다.
- 상위 스킬의 API 키 스캔은 자체 SKILL.md를 가진 하위 디렉토리를 건너뛴다. 건너뛰지 않으면 하위 스킬의 키가 상위 스킬에 중복으로 붙는다.

## 깨진 frontmatter

- **증상**: 인덱싱 대상 SKILL.md 중 일부(2026-12-05 기준 9개, MengTo의 3d, illustration 등)는 따옴표 없는 콜론 때문에 YAML 파싱에 실패한다.
- **메커니즘**: `parse_frontmatter`가 실패하면 들여쓰기 없는 `key: value` 줄을 한 줄씩 읽는 fallback으로 넘어간다. fallback은 모든 값을 문자열로 돌려준다.
- **함정**: 불리언 필드를 truthy로 판정하면 문자열 `"false"`도 참이 된다. 불리언 의미의 필드는 반드시 `str(v).lower() == "true"`처럼 문자열로 비교한다.

## 명령표 파서

- 표 헤더를 찾은 뒤 `|`로 시작하지 않는 줄이 나오면 표가 끝난 것으로 본다.
- 셀은 `|`로 나누므로, 설명 안에 `|` 문자가 들어 있으면 칸이 밀린다. 2026-12-05 기준 impeccable 명령표에는 해당하는 행이 없다.
- 구분선 행(`|---|---|`)은 `|-: ` 문자만으로 이루어졌는지로 걸러낸다.

## MengTo 미리보기 위치

- **증상**: MengTo 스킬 대부분은 `demo/preview.jpg`, `demo/PROMPT.md`를 두지만, 일부(2026-12-05 기준 9개: 3d 6개, web-design 3개. 예: `3d/3d-cloth-material`)는 두 파일을 스킬 디렉토리 바로 아래에 둔다.
- **메커니즘**: `demo_file()`이 `demo/<파일>`을 먼저 찾고, 없으면 `<스킬 디렉토리>/<파일>`을 찾는다. 둘 다 있으면 `demo/` 쪽을 기록한다.
- **확인**: `--offline` 실행 후 `preview` 필드를 가진 스킬 수가 직전 커밋과 같은지 본다(2026-12-05 기준 152개: demo/ 143개, 스킬 루트 9개).

## 실행 시 생기는 부산물

- 다른 Python 코드에서 `scripts/sync.py`를 import하면 `scripts/__pycache__/`가 생긴다. 커밋하지 않도록 확인하고 지운다.
- `--offline` 없이 실행하면 모든 source를 fetch하므로 시간이 걸리고 upstream 변경이 index.yaml에 섞인다. 추출 규칙만 확인할 때는 `--offline`을 쓴다.

## 변경 확인 체크리스트

1. `uv run scripts/sync.py --offline` 실행, 종료 코드 0 확인
2. stdout의 source별 스킬 수를 직전 커밋과 비교
3. stderr 경고 확인 (2026-12-05 기준 정상 상태의 경고는 `state-machine` 이름 중복 한 건)
4. 한 번 더 실행해 `shasum repo/index.yaml repo/routes.yaml` 결과가 같은지 확인
5. `git diff --stat repo/`로 생성 파일 변경 범위가 의도와 맞는지 확인
