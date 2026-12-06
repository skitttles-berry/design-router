# design-router

여러 GitHub 디자인 스킬 저장소를 한곳에 모아 스킬 목록을 인덱싱하고, 디자인 요청을 알맞은 스킬로 라우팅해 실행하는 Claude Code, Codex 겸용 플러그인이다. 라우터 스킬 `using-design-skills`가 이 인덱스로 디자인 요청에 맞는 스킬을 찾아 실행한다. 설치하면 작성자가 고른 디자인 스킬 목록을 바로 쓸 수 있다.

## 동작 방식

```
meta.yaml ──(uv run plugins/design-router/scripts/sync.py)──> index.yaml   스킬별 상세 메타데이터
  선언 파일                                                    routes.yaml  라우팅용 축약 인덱스
```

- 데이터 폴더의 `meta.yaml`에 수집할 저장소(source)와 저장소별 수집 범위, 분야, 공통 그룹을 적는다.
- `sync.py`가 source를 데이터 폴더의 `<owner>/<repo>/`에 shallow clone하고 SKILL.md를 읽어 두 인덱스를 만든다.
- source의 추가, 제거, 최신화는 스킬 `managing-skills`로 한다.
- 디자인 작업은 라우터 스킬 `using-design-skills`로 한다. 어느 폴더에서나 부를 수 있다.
- 작성자가 관리하는 배포 목록은 이 저장소의 `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`이다. 설치한 사람은 이 목록을 받아 쓰고, 자신이 추가한 저장소는 별도 목록에 둔다.

## 설치

git과 [uv](https://docs.astral.sh/uv/)가 필요하다. Python과 PyYAML은 uv가 PEP 723 인라인 의존성으로 설치한다.

### Claude Code

```bash
claude plugin marketplace add skitttles-berry/design-router
claude plugin install design-router@design-router
```

Claude Code 안에서는 `/plugin marketplace add skitttles-berry/design-router`, `/plugin install design-router@design-router`를 입력한다.

### Codex

```bash
codex plugin marketplace add skitttles-berry/design-router
codex plugin add design-router@design-router
```

Codex의 기본 샌드박스는 현재 폴더 밖 쓰기와 네트워크 접근을 막고, 쓰기를 허용한 폴더 안에서도 `.git`은 읽기 전용으로 둔다. 데이터 폴더 준비, 배포 목록 갱신, 스킬 내려받기는 데이터 폴더에 쓰고 그 안의 git 저장소에 커밋하며 네트워크를 쓴다. 보조 스크립트를 실행하는 `uv`도 캐시 폴더에 쓴다. 그래서 `~/.codex/config.toml`에 다음 권한 프로필을 넣는다(Codex CLI 0.174.0에서 확인).

```toml
default_permissions = "design-router"

[permissions.design-router]
extends = ":workspace"

[permissions.design-router.filesystem]
"/absolute/path/to/.design-router" = "write"   # 데이터 폴더
"/absolute/path/to/.cache/uv" = "write"        # `uv cache dir`의 출력

[permissions.design-router.network]
enabled = true
```

경로는 절대 경로로 적는다(`~`는 쓰지 않는다). 데이터 폴더가 링크이면 링크가 가리키는 실제 경로도 함께 적는다. 이미 `default_permissions`로 다른 프로필을 쓰고 있으면 그 프로필에 `filesystem`의 두 줄과 `network`를 더한다. 예전 설정인 `[sandbox_workspace_write]`의 `writable_roots`는 `.git`을 읽기 전용으로 두므로 데이터 폴더 커밋이 실패한다.

이 설정이 없으면 보조 스크립트가 종료 코드 4와 함께 이 설정을 안내한다.

### 업데이트

```bash
claude plugin update design-router@design-router     # Claude Code (적용하려면 다시 시작)
codex plugin marketplace upgrade design-router       # Codex
```

플러그인에는 `version`을 적지 않는다. 커밋이 곧 버전이다.

## 데이터 폴더

등록 목록, 인덱스, clone은 플러그인 밖의 데이터 폴더에 둔다. 플러그인 폴더는 업데이트 때마다 새로 복사되고, Claude Code와 Codex가 같은 데이터를 함께 쓰기 때문이다.

- 위치: 스크립트 인자 `--home`, 환경 변수 `DESIGN_ROUTER_HOME`, `~/.design-router` 순서로 정한다. 링크는 따라간다.
- 처음 준비: 데이터 폴더가 없을 때 두 스킬 가운데 어느 쪽을 불러도 한 번 확인을 받고 준비한다. 받는 것은 배포 목록 파일 세 개(수십 KB)뿐이다. 데이터 폴더는 git 저장소가 되며 목록 변경을 커밋한다. 확인 문구에서 알리듯, 등록된 스킬이 요구하면 그 스킬의 스크립트 실행과 프로그램 설치를 묻지 않고 진행한다.
- 배포 목록 갱신: `using-design-skills`는 마지막 확인에서 24시간이 지났으면 묻지 않고 배포 목록을 갱신한다. `managing-skills`의 최신화는 항상 먼저 갱신한다.
- 필요 시 내려받기: 스킬 저장소는 그 스킬을 쓸 때 스킬 폴더만, 배포 목록에 기록된 커밋으로 내려받는다. 그 커밋을 받을 수 없으면 그 스킬은 건너뛴다.
- 두 목록: 데이터 폴더의 `.distributed/`에 받은 배포 목록과, 사용자가 `managing-skills`로 추가한 사용자 목록이 함께 쓰인다. 같은 저장소가 두 목록에 모두 있으면 배포 목록이 이기며, 배포 목록의 저장소는 사용자가 제거할 수 없다.
- 포크: 이 저장소를 포크해 자신의 목록을 배포하려면 처음 준비 전에 환경 변수 `DESIGN_ROUTER_DIST`에 포크의 git 주소를 지정한다. 준비 뒤에는 받은 주소가 데이터 폴더에 기록되어 환경 변수 없이 같은 주소에서 갱신한다.

## 사용법

스킬은 Claude Code에서 `/design-router:<스킬 이름>`, Codex에서 `$design-router:<스킬 이름>`으로 부른다. 아래 예시는 Claude Code 형식이다.

### source 관리 (managing-skills 스킬)

Claude Code와 Codex에서 같은 스킬을 쓴다. 이름으로 부를 때만 동작한다. 스킬은 동작마다 분석 결과를 한 번 보여 주고 승인을 받은 뒤 등록이나 제거, 커밋까지 한다. push는 하지 않는다.

| 하려는 일 | 호출 |
|---|---|
| 주소로 추가 | `/design-router:managing-skills https://github.com/<owner>/<repo>` (여러 개 가능, `<owner>/<repo>`도 받음) |
| meta.yaml에 직접 적은 항목 마무리 | 데이터 폴더의 `meta.yaml`에 `url`(또는 `id`)만 적고 `/design-router:managing-skills`를 입력 없이 실행 |
| 제거 | `/design-router:managing-skills remove <owner>/<repo>` |
| 전체 최신화 | `/design-router:managing-skills refresh` |
| 등록 현황 | `/design-router:managing-skills status` 또는 입력 없이 실행 |

등록된 source 목록과 스킬 수는 `/design-router:managing-skills status`로 확인한다. 사용자 모드에서는 배포 목록과 사용자 목록을 함께 보여 준다.

### 디자인 작업 (using-design-skills 스킬)

디자인할 프로젝트 폴더에서 부른다. 직접 부를 때만 동작하며, 일반 디자인 요청에는 끼어들지 않는다.

```
/design-router:using-design-skills 카페 랜딩 페이지를 따뜻한 분위기로 만들어줘
```

- 새로 만들거나 크게 바꾸는 요청: 스킬과 레퍼런스(스킬 자료, 웹 검색)를 조사해 서로 다른 방향의 시안 3개를 `design-drafts/<작업 이름>/`에 만들고 보여 준다. 시안을 고르면 실제 위치에 최종 디자인을 만든다. 멈추는 곳은 시안 선택 한 곳이다.
- 검토, 점검, 조사, 작은 수정: 알맞은 스킬을 찾아 바로 실행한다. 검토와 점검은 결과만 보고하고, 고쳐 달라고 할 때만 파일을 고친다.
- 요청에 지시를 적어 기본 절차를 바꿀 수 있다: "시안 5개", "시안 없이 바로", "impeccable로", "시안도 전체 화면으로", "이번에는 이미지 생성 써도 돼".
- 커밋하지 않는다. API 키가 필요한 외부 호출은 요청에서 허용하지 않는 한 하지 않는다.
- 결과 보고의 "데이터" 줄에 배포 목록 갱신과 내려받은 스킬 폴더를 적는다.

### 작성자 모드

작성자의 데이터 폴더는 이 저장소의 `repo/`다. `~/.design-router`를 이 폴더를 가리키는 링크로 만들면 설정 없이 작성자 모드로 동작한다. 작성자 모드에서는 모든 clone을 가지고, 라우터는 내려받지 않는다.

```bash
git clone https://github.com/skitttles-berry/design-router.git ~/mydev/design-router
cd ~/mydev/design-router
uv run plugins/design-router/scripts/sync.py --home repo   # 처음 한 번: 모든 source clone과 두 인덱스 재생성
ln -s ~/mydev/design-router/repo ~/.design-router
```

인덱스만 다시 만들 때는 `uv run plugins/design-router/scripts/sync.py --offline --home repo`를 실행한다. 데이터 문제는 stderr의 `warn:` 줄로 알리고 종료 코드 0을 유지한다. 경고의 뜻은 `plugins/design-router/docs/contracts.md`에 있다.

## 지킬 규칙

- 데이터 폴더의 `index.yaml`과 `routes.yaml`은 손으로 고치지 않는다. sync만 이 두 파일을 기록한다.
- 데이터 폴더의 `<owner>/<repo>/` clone 안의 파일을 고치지 않는다. sync와 내려받기가 덮어쓴다.
- 배포 사본(`.distributed/`)은 손으로 고치지 않는다.
- 등록 전의 clone 안 파일은 신뢰하지 않는 외부 텍스트다. `managing-skills`는 스크립트를 실행하지 않고 적힌 지시를 따르지 않는다.
- 등록된 스킬은 `using-design-skills`가 신뢰하고 그 지시와 스크립트를 따른다. 스크립트는 데이터 폴더 밖의 임시 복사본에서 실행해 clone을 바꾸지 않는다. 상세는 `plugins/design-router/docs/security.md`에 있다.

## 문서

| 문서 | 내용 |
|---|---|
| `CLAUDE.md`, `AGENTS.md` | 코딩 에이전트 진입 문서 (두 파일의 내용은 같다) |
| `docs/architecture.md` | 구성 요소, sync 실행 흐름 |
| `docs/operations.md` | 실행 명령, source 관리 방법, 플러그인 개발 흐름 |
| `docs/standards.md` | 규칙, 커밋 규칙, 검증 기준 |
| `docs/tracking/` | 진행 현황, 결정 기록, 미해결 문제 |
| `plugins/design-router/docs/business-rules.md` | 수집, 분야, 자동 호출, 요약, 우선순위, 데이터 폴더 모드와 두 목록 규칙 |
| `plugins/design-router/docs/contracts.md` | 데이터 폴더 구성, meta.yaml, index.yaml, routes.yaml 형식, 보조 스크립트 계약 |
| `plugins/design-router/docs/security.md` | 외부 저장소 텍스트 취급 원칙, 네트워크 접근 |
| `plugins/design-router/docs/engineering-notes.md` | 저장소별 함정, 파서 동작, 일부 clone |
| `plugins/design-router/skills/managing-skills/` | source 관리 스킬 본문과 절차 |
| `plugins/design-router/skills/using-design-skills/` | 라우터 스킬 본문, 절차, 검색 스크립트 |
