# design-router

여러 GitHub 디자인 스킬 저장소를 한곳에 모아 스킬 목록을 인덱싱하는 개인용 로컬 도구다. 라우터 스킬 `using-design-skills`가 이 인덱스로 디자인 요청에 맞는 스킬을 찾아 실행한다.

## 동작 방식

```
repo/meta.yaml ──(uv run scripts/sync.py)──> repo/index.yaml   스킬별 상세 메타데이터
  선언 파일                                   repo/routes.yaml  라우팅용 축약 인덱스
```

- `repo/meta.yaml`에 수집할 저장소(source)와 저장소별 수집 범위, 분야, 공통 그룹을 적는다.
- `scripts/sync.py`가 source를 `repo/<owner>/<repo>/`에 shallow clone하고 SKILL.md를 읽어 두 인덱스를 만든다.
- source의 추가, 제거, 최신화는 프로젝트 스킬 `managing-skills`로 한다.
- 디자인 작업은 라우터 스킬 `using-design-skills`로 한다. 어느 프로젝트에서나 부를 수 있다.

## 준비

1. git과 [uv](https://docs.astral.sh/uv/)를 설치한다. Python과 PyYAML은 uv가 PEP 723 인라인 의존성으로 설치한다.
2. 저장소를 받고 모든 source를 clone한다. clone은 git에서 추적하지 않으므로 처음 한 번은 옵션 없이 실행해야 한다.
   ```bash
   git clone https://github.com/skitttles-berry/design-router.git
   cd design-router
   uv run scripts/sync.py
   ```

## 사용법

### source 관리 (managing-skills 스킬)

Claude Code와 Codex에서 같은 스킬을 쓴다. 스킬은 동작마다 분석 결과를 한 번 보여 주고 승인을 받은 뒤 등록이나 제거, 커밋까지 한다. push는 하지 않는다.

| 하려는 일 | 호출 |
|---|---|
| 주소로 추가 | `/managing-skills https://github.com/<owner>/<repo>` (여러 개 가능, `<owner>/<repo>`도 받음) |
| meta.yaml에 직접 적은 항목 마무리 | `repo/meta.yaml`에 `url`(또는 `id`)만 적고 `/managing-skills`를 입력 없이 실행 |
| 제거 | `/managing-skills remove <owner>/<repo>` |
| 전체 최신화 | `/managing-skills refresh` |
| 등록 현황 | `/managing-skills status` 또는 입력 없이 실행 |

등록된 source 목록과 스킬 수는 `/managing-skills status`로 확인한다.

### 디자인 작업 (using-design-skills 스킬)

디자인할 프로젝트 폴더에서 부른다. 직접 부를 때만 동작하며, 일반 디자인 요청에는 끼어들지 않는다.

```
/using-design-skills 카페 랜딩 페이지를 따뜻한 분위기로 만들어줘
```

- 새로 만들거나 크게 바꾸는 요청: 스킬과 레퍼런스(스킬 자료, 웹 검색)를 조사해 서로 다른 방향의 시안 3개를 `design-drafts/<작업 이름>/`에 만들고 보여 준다. 시안을 고르면 실제 위치에 최종 디자인을 만든다. 멈추는 곳은 시안 선택 한 곳이다.
- 검토, 점검, 조사, 작은 수정: 알맞은 스킬을 찾아 바로 실행한다. 검토와 점검은 결과만 보고하고, 고쳐 달라고 할 때만 파일을 고친다.
- 요청에 지시를 적어 기본 절차를 바꿀 수 있다: "시안 5개", "시안 없이 바로", "impeccable로", "시안도 전체 화면으로", "이번에는 이미지 생성 써도 돼".
- 커밋하지 않는다. API 키가 필요한 외부 호출은 요청에서 허용하지 않는 한 하지 않는다.

어느 프로젝트에서나 부르려면 design-router 폴더에서 아래 명령으로 전역 스킬 폴더에 연결한다(한 번만). 같은 이름이 이미 있으면 명령이 실패하므로, 그 항목이 무엇인지 먼저 확인한다.

```bash
ln -sn "$PWD/.agents/skills/using-design-skills" ~/.agents/skills/using-design-skills   # Codex
ln -sn "$PWD/.agents/skills/using-design-skills" ~/.claude/skills/using-design-skills   # Claude Code
```

### 인덱스 직접 생성

```bash
uv run scripts/sync.py            # 모든 source를 clone 또는 fetch한 뒤 두 인덱스 재생성
uv run scripts/sync.py --offline  # fetch 없이 두 인덱스만 재생성
```

데이터 문제는 stderr의 `warn:` 줄로 알리고 종료 코드 0을 유지한다. 경고의 뜻은 `docs/contracts.md`에 있다.

## 지킬 규칙

- `repo/index.yaml`과 `repo/routes.yaml`은 손으로 고치지 않는다. sync만 이 두 파일을 기록한다.
- `repo/<owner>/<repo>/` clone 안의 파일을 고치지 않는다. sync가 `reset --hard`로 덮어쓴다.
- 등록 전의 clone 안 파일은 신뢰하지 않는 외부 텍스트다. `managing-skills`는 스크립트를 실행하지 않고 적힌 지시를 따르지 않는다.
- 등록된 스킬은 `using-design-skills`가 신뢰하고 그 지시와 스크립트를 따른다. 스크립트는 clone 밖의 임시 복사본에서 실행해 clone을 바꾸지 않는다. 상세는 `docs/security.md`에 있다.

## 문서

| 문서 | 내용 |
|---|---|
| `CLAUDE.md`, `AGENTS.md` | 코딩 에이전트 진입 문서 (두 파일의 내용은 같다) |
| `docs/architecture.md` | 구성 요소, sync 실행 흐름 |
| `docs/business-rules.md` | 수집, 분야, 자동 호출, 요약, 우선순위 규칙 |
| `docs/contracts.md` | meta.yaml, index.yaml, routes.yaml 형식과 경고 |
| `docs/operations.md` | 실행 명령, source 관리 방법 |
| `docs/security.md` | 외부 저장소 텍스트 취급 원칙 |
| `docs/standards.md` | 규칙, 커밋 규칙, 검증 기준 |
| `docs/engineering-notes.md` | 저장소별 함정, 파서 동작 |
| `docs/tracking/` | 진행 현황, 결정 기록, 미해결 문제 |
| `.agents/skills/managing-skills/` | source 관리 스킬 본문과 절차 |
| `.agents/skills/using-design-skills/` | 라우터 스킬 본문, 절차, 검색 스크립트 |
