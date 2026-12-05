# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 목표

여러 디자인 스킬 저장소를 한곳에 모으고, 하나의 orchestration 스킬이 요청을 분석해 알맞은 스킬로 라우팅하게 한다. orchestration 스킬은 아직 구현하지 않았다.

## 명령

```bash
uv run scripts/sync.py            # 모든 source를 clone 또는 fetch한 뒤 index.yaml, routes.yaml 재생성
uv run scripts/sync.py --offline  # fetch 없이 index.yaml, routes.yaml만 재생성 (meta.yaml 수정 확인용)
```

`uv`가 PEP 723 인라인 의존성(`pyyaml`)을 자동 설치하므로 별도 설치 단계가 없다. 빌드, 린트, 테스트 설정은 없다.

## 구조

선언 파일과 생성 파일을 분리한다(`package.json`과 lock 파일의 관계와 같다).

- `repo/meta.yaml`: 수집 저장소 목록. 사람이 편집하고 `sync.py`는 읽기만 한다. 필드는 `sources[].id`, `url`, `branch`, `include`이며 주석을 자유롭게 적을 수 있다. 선택 필드는 다음과 같다.
  - `exclude`: `include`와 같은 기준(저장소 루트)의 glob 목록. 걸린 SKILL.md는 인덱스에서 뺀다. `include`와 `exclude`에 모두 걸리면 제외한다.
  - `category`: source의 모든 스킬에 붙일 분야.
  - `category_from_path`: 스킬 디렉토리 경로(저장소 루트 기준)를 `/`로 나눈 segment 중 이 번호(0부터)의 값을 분야로 쓴다. 있으면 `category`를 무시한다. 번호가 경로 길이를 넘으면 분야를 비운다.
  - `priority`: 정수, 생략 시 0. 값이 클수록 우선하며, 비슷한 후보가 여럿일 때 동점 판정에 쓴다.
- `repo/index.yaml`: `sync.py`가 생성하는 상세 스킬 인덱스(`version: 2`). source별 `commit`, `priority`와 `skills[]`를 기록한다. `skills[]` 필드는 `id`, `name`, `path`, `category`, `invocation`(`auto` 또는 `manual`), `description`, `short_description`, `default_prompt`, `argument_hint`, `subcommands`, `mentions_keys`, `preview`, `demo_prompt`이며, 값이 없는 선택 필드는 키를 생략한다. `mentions_keys`는 스킬 파일에 언급된 API 키 이름이다. 필수 키를 뜻하지 않는 참고 정보이므로 라우터는 이 값으로 후보를 거르지 않는다.
- `repo/routes.yaml`: `sync.py`가 생성하는 라우팅용 축약 인덱스. orchestration 스킬은 이 파일을 먼저 읽어 후보를 좁히고, 필요한 스킬의 상세 정보만 `index.yaml`에서 찾는다. 필드는 `id`, `category`, `summary`, `invocation`, `priority`, `mentions_keys`, `subcommands`이다. `invocation: manual` 스킬도 빼지 않고 표시만 하며, deprecated 하위 명령은 제외한다.
- `index.yaml`과 `routes.yaml`은 `sync.py`만 기록하므로 직접 고치지 않는다. upstream 변경이 없으면 재실행해도 두 파일의 내용이 바뀌지 않는다.
- `repo/<owner>/<repo>/`: `source.id`와 같은 경로의 shallow clone. git에서 추적하지 않는다(`.gitignore`). upstream 미러이므로 직접 수정하지 않는다. `sync.py`가 `fetch` 후 `reset --hard FETCH_HEAD`로 로컬 변경을 덮어쓴다.
- `skills[].path`는 `repo/` 기준 스킬 디렉토리, `skills[].id`는 `<source.id>/<name>`이다.

## source 추가 시 주의

저장소마다 SKILL.md 위치가 다르고, 배포용 사본을 여러 벌 두는 경우가 있다. `include` glob으로 정규 사본 한 벌만 고르고, 필요하면 `exclude`로 범주를 뺀다. 새 source에는 분야 설정(`category` 또는 `category_from_path`)이 필요하다.

- `pbakaus/impeccable`: 에이전트별 사본(`.claude/`, `.cursor/` 등 20여 개) 중 `plugin/skills`만 사용
- `nextlevelbuilder/ui-ux-pro-max-skill`: `.claude/skills`만 사용 (`cli/assets/skills`는 사본)
- `anthropics/skills`: 문서, 개발 스킬을 제외하고 디자인 스킬만 경로로 지정
- `MengTo/Skills`: `exclude`로 game-development, game-combat, codex, workflow 범주 제외
- 스킬 파일 없이 원격 레지스트리만 제공하는 저장소(예: `ibelick/ui-skills`)는 대상이 아니다.

`sync.py`는 include 결과 없음, exclude 패턴 결과 없음, description 누락, 분야 없음, 스킬 id 중복, source 간 스킬 이름 중복, meta.yaml에 없는 clone을 stderr 경고로 알린다. source를 제거해도 clone은 자동 삭제하지 않는다.

## 미정 사항

- orchestration 스킬의 위치와 형식
- Owl-Listener `*/commands/*.md` 워크플로 command 수집
- description 속 "For X use Y" 형식의 스킬 간 상호 참조 구조화
