# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 목표

여러 디자인 스킬 저장소를 한곳에 모으고, 하나의 orchestration 스킬이 요청을 분석해 알맞은 스킬로 라우팅하게 한다. orchestration 스킬은 아직 구현하지 않았다.

## 명령

```bash
uv run scripts/sync.py            # 모든 source를 clone 또는 fetch한 뒤 index.yaml 재생성
uv run scripts/sync.py --offline  # fetch 없이 index.yaml만 재생성 (include 수정 확인용)
```

`uv`가 PEP 723 인라인 의존성(`pyyaml`)을 자동 설치하므로 별도 설치 단계가 없다. 빌드, 린트, 테스트 설정은 없다.

## 구조

선언 파일과 생성 파일을 분리한다(`package.json`과 lock 파일의 관계와 같다).

- `repo/meta.yaml`: 수집 저장소 목록. 사람이 편집하고 `sync.py`는 읽기만 한다. 필드는 `sources[].id`, `url`, `branch`, `include`이며 주석을 자유롭게 적을 수 있다.
- `repo/index.yaml`: `sync.py`가 생성하는 스킬 인덱스. source별 `commit`과 `skills[]`(`id`, `name`, `path`, `description`)를 기록한다. 직접 고치지 않는다. orchestration 스킬은 이 파일을 읽는다. upstream 변경이 없으면 재실행해도 내용이 바뀌지 않는다.
- `repo/<owner>/<repo>/`: `source.id`와 같은 경로의 shallow clone. git에서 추적하지 않는다(`.gitignore`). upstream 미러이므로 직접 수정하지 않는다. `sync.py`가 `fetch` 후 `reset --hard FETCH_HEAD`로 로컬 변경을 덮어쓴다.
- `skills[].path`는 `repo/` 기준 스킬 디렉토리, `skills[].id`는 `<source.id>/<name>`이다.

## source 추가 시 주의

저장소마다 SKILL.md 위치가 다르고, 배포용 사본을 여러 벌 두는 경우가 있다. `include` glob으로 정규 사본 한 벌만 고른다.

- `pbakaus/impeccable`: 에이전트별 사본(`.claude/`, `.cursor/` 등 20여 개) 중 `plugin/skills`만 사용
- `nextlevelbuilder/ui-ux-pro-max-skill`: `.claude/skills`만 사용 (`cli/assets/skills`는 사본)
- `anthropics/skills`: 문서, 개발 스킬을 제외하고 디자인 스킬만 경로로 지정
- 스킬 파일 없이 원격 레지스트리만 제공하는 저장소(예: `ibelick/ui-skills`)는 대상이 아니다.

`sync.py`는 include 결과 없음, description 누락, 스킬 id 중복, meta.yaml에 없는 clone을 stderr 경고로 알린다. source를 제거해도 clone은 자동 삭제하지 않는다.

## 미정 사항

- orchestration 스킬의 위치와 형식
- `index.yaml` 크기(약 225KB, 434개 스킬)를 고려한 라우팅용 축약 인덱스 필요 여부
