# design-router

## 개요

여러 GitHub 디자인 스킬 저장소를 한곳에 모아 인덱싱하고, 디자인 요청을 등록 스킬로 라우팅하는 Claude Code, Codex 겸용 플러그인 `design-router`다. 서버나 네트워크 서비스가 없다. 플러그인 폴더 `plugins/design-router/`에 두 스킬, 스크립트, 실행 중에 읽는 규칙 문서가 있다. Python 스크립트 `plugins/design-router/scripts/sync.py`가 데이터 폴더의 선언 파일 `meta.yaml`을 읽어 상세 인덱스 `index.yaml`과 라우팅용 축약 인덱스 `routes.yaml`을 생성한다. 데이터 폴더는 `--home`, `DESIGN_ROUTER_HOME`, `~/.design-router` 순서로 정하며, 작성자의 데이터 폴더(배포 목록 원본)는 이 저장소의 `repo/`다. `.distributed/`가 있는 데이터 폴더는 다른 설치자의 사용자 모드 폴더이고, `plugins/design-router/scripts/data_home.py`가 준비, 배포 사본 갱신, 필요 시 내려받기, 사용 기록을 맡는다. 사용자 모드의 설정 파일 `overrides.yaml`로 스킬을 끄거나 우선순위를 바꾼다. source의 추가, 제거, 최신화와 사용자 설정은 스킬 `managing-design-skills`가, 디자인 요청을 알맞은 스킬로 라우팅해 실행하는 일은 라우터 스킬 `using-design-skills`가 맡는다. 추가하거나 최신화할 때 새로 받은 커밋은 공용 모듈 `skill_scan.py`로 악성 신호를 검사한 뒤에 적용한다. 두 스킬은 Claude Code에서 `/design-router:<스킬 이름>`, Codex에서 `$design-router:<스킬 이름>`으로 부른다.

## 프로젝트 구조

```
design-router/
├── README.md                     ← 사람이 읽는 소개, 설치, 사용법
├── CLAUDE.md                     ← Claude Code 진입 문서 (AGENTS.md와 동일)
├── AGENTS.md                     ← Codex 진입 문서 (CLAUDE.md와 동일)
├── .claude-plugin/marketplace.json  ← Claude Code 마켓플레이스 (Codex도 읽음)
├── .agents/plugins/marketplace.json ← Codex 마켓플레이스
├── .github/assets/               ← README 대표 이미지
├── .github/workflows/test.yml    ← 자동 테스트 CI
├── docs/                         ← 개발용 문서
│   ├── architecture.md           ← 구성 요소, sync 실행 흐름
│   ├── standards.md              ← 반드시 지킬 규칙, 커밋 규칙, 검증 기준
│   ├── operations.md             ← 실행 명령, source 관리 방법, 플러그인 개발 흐름
│   └── tracking/
│       ├── status.md             ← 구현 현황과 남은 일
│       ├── decisions/
│       │   ├── index.md          ← 결정 기록 목록
│       │   └── NNNN-<slug>.md     ← 개별 결정 기록
│       └── findings.md           ← 아직 해결하지 않은 문제
├── plugins/design-router/        ← 플러그인 폴더 (설치 대상, 폴더 밖을 참조하지 않음)
│   ├── .claude-plugin/plugin.json
│   ├── .codex-plugin/plugin.json
│   ├── skills/managing-design-skills/   ← source 추가, 제거, 최신화, 현황, 사용자 설정, 점검 스킬
│   ├── skills/using-design-skills/ ← 디자인 요청을 등록 스킬로 라우팅해 실행하는 스킬
│   ├── skills/using-design-skills/assets/compare.html ← 시안 비교 페이지 틀
│   ├── skills/using-design-skills/scripts/render_compare.py ← JSON으로 시안 비교 페이지 생성
│   ├── scripts/
│   │   ├── sync.py               ← 인덱스 생성
│   │   ├── data_home.py          ← 데이터 폴더 명령행, 준비, 필요 시 내려받기, 사용 기록, 점검
│   │   ├── read_sections.py      ← 규칙 문서의 절을 제목으로 출력
│   │   ├── common.py             ← 공용 모듈: YAML, frontmatter, git 실행
│   │   ├── data_folder_state.py  ← 공용 모듈: 잠금, 생성 파일 기록과 복구, 배포 사본 교체
│   │   ├── registry.py           ← 공용 모듈: 등록 목록과 사용자 설정 해석
│   │   ├── distribution.py       ← 공용 모듈: 배포 사본 준비와 전체 갱신 절차
│   │   ├── meta_rules.py         ← 공용 모듈: meta.yaml 검증, source id 규칙
│   │   ├── overrides.py          ← 공용 모듈: 사용자 설정 overrides.yaml 해석
│   │   ├── meta_edit.py          ← 공용 모듈: meta.yaml 줄 단위 편집
│   │   ├── partial_clone.py      ← 공용 모듈: 일부 clone 준비
│   │   ├── doctor.py             ← 공용 모듈: 점검 항목
│   │   ├── skill_scan.py         ← 공용 모듈: 악성 신호 검사 규칙과 판정
│   │   └── AGENTS.md             ← 스크립트의 범위, 불변 조건, 테스트 기준
│   └── docs/                     ← 실행 중에 읽는 규칙 문서
│       ├── business-rules.md     ← 수집, 분야, 자동 호출, 요약, 우선순위, 데이터 폴더 모드 규칙
│       ├── contracts.md          ← 데이터 폴더, meta.yaml, index.yaml, routes.yaml 형식, 스크립트 계약
│       ├── security.md           ← 외부 저장소 텍스트 취급 원칙, 네트워크 접근
│       ├── engineering-notes.md  ← 저장소별 함정, 파서 동작 메커니즘
│       ├── environment.md        ← 필요한 도구, 증상과 해결, Codex 권한 설정
│       └── first-setup.md        ← 데이터 폴더 처음 준비의 확인 문구와 절차
├── tests/                        ← 자동 테스트 (플러그인 폴더 밖, 표준 라이브러리 unittest)
└── repo/                         ← 작성자의 데이터 폴더 (배포 목록 원본 + clone)
    └── AGENTS.md                 ← 작성자 데이터 폴더의 경계
```

## 반드시 지킬 규칙

- `repo/index.yaml`과 `repo/routes.yaml`은 손으로 고치지 않는다. `uv run plugins/design-router/scripts/sync.py --home repo`만 이 두 파일을 기록한다.
- `repo/<owner>/<repo>/` clone은 수정하지 않는다. upstream 미러이며 sync가 `reset --hard`로 로컬 변경을 덮어쓴다. clone에서 `git pull`을 직접 실행하지 않는다. 새 커밋은 sync가 악성 신호를 검사한 뒤에만 적용한다.
- 입력이 같으면 sync 출력은 바이트 단위로 같아야 한다. 파일 시스템 순회 결과는 반드시 정렬한다.
- 의존성은 PEP 723 인라인 `pyyaml>=6` 하나만 쓴다. 테스트는 표준 라이브러리만 쓴다.
- 플러그인 폴더 `plugins/design-router/`는 폴더 밖의 파일을 참조하지 않는다. 설치하면 이 폴더만 복사된다. 스킬은 실행 중에 프로젝트 문서(`CLAUDE.md`, 저장소의 `docs/`, `repo/AGENTS.md`)를 읽지 않는다.
- 커밋 메시지는 Conventional Commits 형식의 한국어 50자 이내 명사형 제목을 쓰고, `Co-Authored-By` 같은 트레일러를 붙이지 않는다.

전체 규칙은 `docs/standards.md`에 있다.

## 작업 전 확인

- 모든 작업: `docs/standards.md`, `plugins/design-router/docs/engineering-notes.md`, 수정할 디렉토리의 `AGENTS.md`
- `sync.py`의 추출 규칙을 바꿀 때: `plugins/design-router/docs/business-rules.md`의 해당 규칙, `plugins/design-router/docs/contracts.md`의 필드 순서와 생략 규칙. routes.yaml은 라우터가 읽는 계약이므로 필드 이름이나 의미를 바꾸면 라우터가 깨진다. 기존 필드의 이름이나 의미를 바꾸거나 필수 필드를 더하면 version 값을 올리고, 선택 필드를 더할 때는 올리지 않는다.
- `data_home.py`나 데이터 폴더 구성을 바꿀 때: `plugins/design-router/docs/contracts.md`의 "데이터 폴더", "CLI: data_home.py", `plugins/design-router/docs/business-rules.md`의 데이터 폴더 모드 규칙
- 사용자 설정이나 사용 기록을 바꿀 때: `plugins/design-router/docs/contracts.md`의 "overrides.yaml (사용자 설정)", `plugins/design-router/docs/security.md`의 라우터 쓰기 범위. 두 기능은 사용자 모드에서만 동작한다.
- source를 추가하거나 `include`, `exclude`를 고칠 때: `managing-design-skills` 스킬을 쓴다. 손으로 고칠 때는 `plugins/design-router/docs/engineering-notes.md`의 배포용 사본 함정, `plugins/design-router/docs/contracts.md`의 meta.yaml 편집 패턴, `docs/operations.md`를 본다.
- 악성 검사를 고칠 때: `plugins/design-router/docs/security.md`의 "악성 스킬 검사", `plugins/design-router/docs/contracts.md`의 "CLI: sync.py"(커밋 검사), `plugins/design-router/skills/managing-design-skills/references/scan.md`. 규칙은 `skill_scan.py`에만 둔다.
- 스크립트를 고칠 때: `plugins/design-router/scripts/AGENTS.md`. 여러 스크립트가 함께 쓰는 코드는 공용 모듈에 두고 스크립트끼리는 import하지 않는다. import 전에 `__pycache__`를 막는 순서를 지킨다.
- 스킬이나 플러그인 `docs/`를 고칠 때: 스킬은 규칙 문서를 절 제목으로 가리켜 필요한 절만 읽는다. 절 제목을 바꾸거나 절을 옮기면 그 절을 가리키는 스킬과 문서를 같은 커밋에서 고친다. 표기는 `plugins/design-router/docs/contracts.md`의 "문서 참조 표기"에 있다.
- `managing-design-skills` 스킬을 고칠 때: `plugins/design-router/skills/managing-design-skills/SKILL.md`, 같은 폴더의 `references/`
- `using-design-skills` 스킬을 고칠 때: `plugins/design-router/skills/using-design-skills/SKILL.md`, 같은 폴더의 `references/`, `plugins/design-router/docs/security.md`의 라우터 신뢰 규칙, `plugins/design-router/docs/business-rules.md`의 "스킬 연계". 보조 스크립트의 호출 형식과 종료 코드는 `plugins/design-router/docs/contracts.md`가 계약이다.
- 플러그인을 고친 뒤 설치본에 반영할 때: `docs/operations.md`의 플러그인 개발 흐름
- 검증할 때: 자동 테스트 `uv run --with 'pyyaml>=6' python -B -m unittest discover -s tests -t .`가 통과해야 한다. sync는 반드시 `--offline`으로 실행한다. fetch하면 upstream이 바뀌어 기대 수치가 달라진다.

## 문제 처리

다음은 즉시 사용자에게 알린다.
- 두 번 연속 실행한 sync 결과가 다르다 (결정성 붕괴).
- 수정한 적 없는 source의 스킬 수가 크게 줄거나 0이 된다 (include, exclude 오작동 또는 upstream 구조 변경).
- sync가 clone 밖의 파일을 덮어쓰거나, meta.yaml을 기록한다.
- routes.yaml에서 기존 필드가 사라지거나 의미가 바뀐다.

그 밖의 문제는 `docs/tracking/findings.md`에 기록한다.
