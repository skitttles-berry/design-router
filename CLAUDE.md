# design-router

## 개요

여러 GitHub 디자인 스킬 저장소를 한곳에 모아 인덱싱하는 개인용 로컬 도구다. 사용자는 1명이고 서버나 네트워크 서비스가 없다. Python 스크립트 `scripts/sync.py` 하나가 선언 파일 `repo/meta.yaml`을 읽어 상세 인덱스 `repo/index.yaml`과 라우팅용 축약 인덱스 `repo/routes.yaml`을 생성한다. source의 추가, 제거, 최신화는 프로젝트 스킬 `managing-skills`(`.agents/skills/managing-skills/`)가 맡는다. 디자인 요청을 알맞은 스킬로 라우팅해 실행하는 일은 라우터 스킬 `using-design-skills`(`.agents/skills/using-design-skills/`)가 맡으며, 사용자 전역 스킬 폴더에 연결해 어느 프로젝트에서나 부른다.

## 프로젝트 구조

```
design-router/
├── README.md                     ← 사람이 읽는 소개, 준비, 사용법
├── CLAUDE.md                     ← Claude Code 진입 문서 (AGENTS.md와 동일)
├── AGENTS.md                     ← Codex 진입 문서 (CLAUDE.md와 동일)
├── docs/
│   ├── architecture.md           ← 구성 요소, sync 실행 흐름
│   ├── business-rules.md         ← 수집, 분야, 자동 호출, 요약, 우선순위 규칙
│   ├── security.md               ← 외부 저장소 텍스트 취급 원칙
│   ├── standards.md              ← 반드시 지킬 규칙, 커밋 규칙, 검증 기준
│   ├── engineering-notes.md      ← 저장소별 함정, 파서 동작 메커니즘
│   ├── operations.md             ← 실행 명령, source 관리 방법
│   ├── contracts.md              ← meta.yaml, index.yaml, routes.yaml 형식과 경고
│   └── tracking/
│       ├── status.md             ← 구현 현황과 남은 일
│       ├── decisions/
│       │   ├── index.md          ← 결정 기록 목록
│       │   └── NNNN-<slug>.md     ← 개별 결정 기록
│       └── findings.md           ← 아직 해결하지 않은 문제
├── .agents/skills/managing-skills/ ← source 추가, 제거, 최신화, 현황 스킬 (Codex)
├── .claude/skills/managing-skills  ← 위 폴더를 가리키는 링크 (Claude Code)
├── .agents/skills/using-design-skills/ ← 디자인 요청을 등록 스킬로 라우팅해 실행하는 스킬
├── .claude/skills/using-design-skills  ← 위 폴더를 가리키는 링크 (Claude Code)
├── scripts/
│   └── AGENTS.md                 ← sync.py의 범위, 불변 조건, 테스트 기준
└── repo/
    └── AGENTS.md                 ← 선언 파일, 생성 파일, clone 미러의 경계
```

## 반드시 지킬 규칙

- `repo/index.yaml`과 `repo/routes.yaml`은 손으로 고치지 않는다. `uv run scripts/sync.py`만 이 두 파일을 기록한다.
- `repo/<owner>/<repo>/` clone은 수정하지 않는다. upstream 미러이며 sync가 `reset --hard`로 로컬 변경을 덮어쓴다.
- 입력이 같으면 sync 출력은 바이트 단위로 같아야 한다. 파일 시스템 순회 결과는 반드시 정렬한다.
- 의존성은 PEP 723 인라인 `pyyaml>=6` 하나만 쓴다.
- 커밋 메시지는 Conventional Commits 형식의 한국어 50자 이내 명사형 제목을 쓰고, `Co-Authored-By` 같은 트레일러를 붙이지 않는다.

전체 규칙은 `docs/standards.md`에 있다.

## 작업 전 확인

- 모든 작업: `docs/standards.md`, `docs/engineering-notes.md`, 수정할 디렉토리의 `AGENTS.md`
- `sync.py`의 추출 규칙을 바꿀 때: `docs/business-rules.md`의 해당 규칙, `docs/contracts.md`의 필드 순서와 생략 규칙. routes.yaml은 라우터가 읽는 계약이므로 필드 이름이나 의미를 바꾸면 라우터가 깨진다.
- source를 추가하거나 `include`, `exclude`를 고칠 때: `managing-skills` 스킬을 쓴다. 손으로 고칠 때는 `docs/engineering-notes.md`의 배포용 사본 함정과 `docs/operations.md`를 본다.
- `managing-skills` 스킬을 고칠 때: `.agents/skills/managing-skills/SKILL.md`, 같은 폴더의 `references/`
- `using-design-skills` 스킬을 고칠 때: `.agents/skills/using-design-skills/SKILL.md`, 같은 폴더의 `references/`, `docs/security.md`의 라우터 신뢰 규칙. 보조 스크립트의 호출 형식과 종료 코드는 `docs/contracts.md`가 계약이다.
- 검증할 때: 반드시 `--offline`으로 실행한다. fetch하면 upstream이 바뀌어 기대 수치가 달라진다.

## 문제 처리

다음은 즉시 사용자에게 알린다.
- 두 번 연속 실행한 sync 결과가 다르다 (결정성 붕괴).
- 수정한 적 없는 source의 스킬 수가 크게 줄거나 0이 된다 (include, exclude 오작동 또는 upstream 구조 변경).
- sync가 clone 밖의 파일을 덮어쓰거나, meta.yaml을 기록한다.
- routes.yaml에서 기존 필드가 사라지거나 의미가 바뀐다.

그 밖의 문제는 `docs/tracking/findings.md`에 기록한다.
