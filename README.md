# design-router

여러 GitHub 디자인 스킬 저장소를 한곳에 모아 스킬 목록을 인덱싱하고, 디자인 요청을 알맞은 스킬로 라우팅해 실행하는 Claude Code, Codex 겸용 플러그인이다. 라우터 스킬 `using-design-skills`가 이 인덱스로 디자인 요청에 맞는 스킬을 찾아 실행한다. 설치하면 작성자가 고른 디자인 스킬 목록을 바로 쓸 수 있다.

## English

design-router is a plugin for Claude Code and Codex. It indexes registered GitHub design skill repositories and routes a design request to the matching skill. For a new design it makes several drafts, lets you pick one, and then builds the final design.

```bash
# Claude Code
claude plugin marketplace add skitttles-berry/design-router
claude plugin install design-router@design-router
# Codex
codex plugin marketplace add skitttles-berry/design-router
codex plugin add design-router@design-router
```

Example: `/design-router:using-design-skills Design a landing page for a cafe` (in Codex, `$design-router:using-design-skills ...`). The skill answers in your language. git and [uv](https://docs.astral.sh/uv/) are required. Codex needs a permission profile; see `plugins/design-router/docs/environment.md`. The rest of this README and the project documents are in Korean.

## 빠른 시작

1. git과 uv를 설치하고 아래 "설치"대로 플러그인을 설치한다. Codex이면 "설치"의 Codex 권한 설정도 한다.
2. 디자인할 프로젝트 폴더에서 `/design-router:using-design-skills <요청>`을 부른다. 처음 부를 때 데이터 폴더 준비를 한 번 확인받는다.
3. 스킬이 시안 여러 개를 만들고 비교 페이지와 함께 보여 준다. 하나를 고르면(섞거나 전부 거절해도 된다) 실제 위치에 최종 디자인을 만든다.

무엇을 요청할지 모르면 요청 없이 `/design-router:using-design-skills`만 불러 안내를 본다.

## 지원 환경

macOS와 Linux를 지원한다. 스킬 절차가 셸 명령과 심볼릭 링크를 쓰므로 Windows에서는 WSL에서 쓰기를 권한다. Windows와 WSL에서는 시험하지 않았다.

## 등록된 저장소

설치하면 받는 배포 목록은 [`repo/meta.yaml`](repo/meta.yaml)이다. 저장소마다 수집 범위와 제외한 스킬, 그 이유를 주석으로 적어 둔다. 지금 등록된 스킬 수는 설치한 뒤 `/design-router:managing-design-skills status`로 확인한다.

## 동작 방식

```
meta.yaml ──(uv run plugins/design-router/scripts/sync.py)──> index.yaml   스킬별 상세 메타데이터
  선언 파일                                                    routes.yaml  라우팅용 축약 인덱스
```

- 데이터 폴더의 `meta.yaml`에 수집할 저장소(source)와 저장소별 수집 범위, 분야, 공통 그룹을 적는다.
- `sync.py`가 source를 데이터 폴더의 `<owner>/<repo>/`에 shallow clone하고 SKILL.md를 읽어 두 인덱스를 만든다.
- source의 추가, 제거, 최신화는 스킬 `managing-design-skills`로 한다.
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

스킬을 처음 부르기 전에 `~/.codex/config.toml`에 데이터 폴더와 uv 캐시 폴더 쓰기, 네트워크를 허용하는 권한 프로필을 넣고 새 세션을 연다. 데이터 폴더 준비와 갱신은 Git 커밋을 만들고, 스킬 내려받기는 네트워크가 필요하다. uv 캐시가 비었으면 첫 상태 확인에도 PyYAML을 받아야 한다. 플러그인 설치만으로 이 권한이 바뀌지는 않는다.

절대 경로를 적은 설정 예시와 처음 준비 전 점검 명령은 [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md)의 "Codex 권한 설정"에 있다. 그 세션에서만 프로필을 쓰거나 네트워크를 허용 도메인으로 제한하는 방법도 안내한다.

이 설정이 없으면 스크립트보다 uv가 먼저 실패할 수 있다(캐시 폴더 쓰기 실패나 pyyaml 받기 실패). 그때는 스킬이 위 문서를 읽어 원인을 알리고, 데이터 폴더와 uv 캐시 폴더의 실제 경로를 채운 설정 예시를 보여 준다.

### 업데이트

```bash
claude plugin marketplace update design-router       # Claude Code: 마켓플레이스 사본을 먼저 갱신
claude plugin update design-router@design-router     # Claude Code: 설치본 갱신 (적용하려면 다시 시작)
codex plugin marketplace upgrade design-router       # Codex: 마켓플레이스와 설치본을 함께 갱신
```

Claude Code에서 `claude plugin update`만 실행하면 이전에 받은 마켓플레이스 사본을 기준으로 판단하므로 "이미 최신"이라고 나오고 새 커밋을 받지 않는다. Codex는 세션을 시작할 때 GitHub 마켓플레이스를 자동으로 갱신하므로, 명령을 실행하지 않아도 새 커밋이 설치본에 반영된다. 갱신은 세션 시작 직후 백그라운드에서 진행되므로 바로 반영하려면 위 명령을 실행한 뒤 새 세션을 연다(Claude Code 2.1.346, Codex CLI 0.177.4에서 확인).

플러그인에는 `version`을 적지 않는다. 커밋이 곧 버전이다.

## 데이터 폴더

등록 목록, 인덱스, clone은 플러그인 밖의 데이터 폴더에 둔다. 플러그인 폴더는 업데이트 때마다 새로 복사되고, Claude Code와 Codex가 같은 데이터를 함께 쓰기 때문이다.

- 위치: 스크립트 인자 `--home`, 환경 변수 `DESIGN_ROUTER_HOME`, `~/.design-router` 순서로 정한다. 링크는 따라간다.
- 처음 준비: 데이터 폴더가 없을 때 두 스킬 가운데 어느 쪽을 불러도 한 번 확인을 받고 준비한다. 받는 것은 배포 목록 파일 세 개(수십 KB)뿐이다. 데이터 폴더는 git 저장소가 되며 목록 변경을 커밋한다. 확인 문구에서 알리듯, 등록된 스킬이 요구하면 그 스킬의 스크립트 실행과 프로그램 설치를 묻지 않고 진행한다. 등록된 스킬은 데이터 폴더와 대상 프로젝트 밖(예: 홈 폴더의 설정 파일)에 파일을 쓰거나, 프로그램 내려받기와 사용 통계 전송처럼 외부와 통신할 수 있다. 확인 문구와 절차는 `plugins/design-router/docs/first-setup.md`에 있다.
- 배포 목록 갱신: `using-design-skills`는 마지막 확인에서 24시간이 지났으면 묻지 않고 배포 목록을 갱신한다. `managing-design-skills`의 최신화는 항상 먼저 갱신한다.
- 필요 시 내려받기: 스킬 저장소는 그 스킬을 쓸 때 스킬 폴더만, 배포 목록에 기록된 커밋으로 내려받는다. 그 커밋을 받을 수 없으면 그 스킬은 건너뛴다.
- 두 목록: 데이터 폴더의 `.distributed/`에 받은 배포 목록과, 사용자가 `managing-design-skills`로 추가한 사용자 목록이 함께 쓰인다. 같은 저장소가 두 목록에 모두 있으면 배포 목록이 이기며, 배포 목록의 저장소는 사용자가 제거할 수 없다.
- 포크: 이 저장소를 포크해 자신의 목록을 배포하려면 처음 준비 전에 환경 변수 `DESIGN_ROUTER_DIST`에 포크의 git 주소를 지정한다. 준비 뒤에는 받은 주소가 데이터 폴더에 기록되어 환경 변수 없이 같은 주소에서 갱신한다.

## 사용법

스킬은 Claude Code에서 `/design-router:<스킬 이름>`, Codex에서 `$design-router:<스킬 이름>`으로 부른다. 아래 예시는 Claude Code 형식이다.

### source 관리 (managing-design-skills 스킬)

Claude Code와 Codex에서 같은 스킬을 쓴다. 이름으로 부를 때만 동작한다. 스킬은 동작마다 분석 결과를 한 번 보여 주고 승인을 받은 뒤 등록이나 제거, 커밋까지 한다. push는 하지 않는다.

| 하려는 일 | 호출 |
|---|---|
| 주소로 추가 | `/design-router:managing-design-skills https://github.com/<owner>/<repo>` (여러 개 가능, `<owner>/<repo>`도 받음) |
| meta.yaml에 직접 적은 항목 마무리 | 데이터 폴더의 `meta.yaml`에 `url`(또는 `id`)만 적고 `/design-router:managing-design-skills`를 입력 없이 실행 |
| 제거 | `/design-router:managing-design-skills remove <owner>/<repo>` |
| 전체 최신화 | `/design-router:managing-design-skills refresh` |
| 등록 현황 | `/design-router:managing-design-skills status` 또는 입력 없이 실행 |

등록된 source 목록과 스킬 수는 `/design-router:managing-design-skills status`로 확인한다. 사용자 모드에서는 배포 목록과 사용자 목록을 함께 보여 준다.

### 디자인 작업 (using-design-skills 스킬)

디자인할 프로젝트 폴더에서 부른다. 직접 부를 때만 동작하며, 일반 디자인 요청에는 끼어들지 않는다.

```
/design-router:using-design-skills 카페 랜딩 페이지를 따뜻한 분위기로 만들어줘
```

- 등록 스킬 여러 개를 연계해 쓴다. 요청을 분석해 조사, 구조와 문구, 시각 스타일, AI 티 없애기, 세부 다듬기, 점검 같은 역할에 맞는 스킬을 골라 조합과 순서를 정한다. 만드는 스킬의 지침은 함께 읽어 한 번에 만들고, AI 티 없애기와 다듬기 스킬이 결과물을 차례로 고친 뒤 점검 스킬로 검사해 고친다. 결과 보고에 쓴 조합과 점검 결과를 적는다.
- 새로 만들거나 크게 바꾸는 요청: 스킬과 레퍼런스(스킬 자료, 웹 검색)를 조사해 서로 다른 방향의 시안 3개를 `design-drafts/<작업 이름>/`에 만들고 보여 준다. 시안이 둘 이상이면 한 화면에서 나란히 보는 비교 페이지 `design-drafts/<작업 이름>/index.html`도 만든다. 조사, AI 티 없애기, 점검은 모든 시안에 같은 스킬을 쓰고 시각 스타일만 시안마다 다르게 쓰며, 시안끼리의 차이는 지킨다. 각 시안은 보여 주기 전에 점검하고 고친다. 시안을 고르면 실제 위치에 최종 디자인을 만들고 다시 점검한다. 멈추는 곳은 시안 선택 한 곳이다.
- 시안을 본 뒤 대화가 끊겨도 이어 갈 수 있다. 새 대화에서 "`design-drafts/<작업 이름>`의 a로 진행해줘"처럼 기존 시안을 가리키면 새 시안을 만들지 않고 최종 디자인으로 이어 간다. 필요한 정보(만들 범위, 요청에 적은 지시, 가정한 내용)는 시안 폴더의 `README.md`에 적어 두며, 요청 원문은 적지 않는다.
- 시안 폴더는 남겨 두며 결과 보고에서 위치를 알린다. 필요 없으면 지우거나 `.gitignore`에 넣는다. 요청에 "끝나면 시안 지워줘"라고 적으면 최종 디자인을 만든 뒤 이번 실행의 시안 폴더를 지운다.
- 검토, 점검, 조사, 작은 수정: 맞는 스킬을 연계해 바로 실행한다. 검토와 점검은 관점이 다른 점검 스킬 여럿의 결과를 하나로 합쳐 보고하고, 고쳐 달라고 할 때만 파일을 고친다. 작은 수정은 고친 뒤 AI 티 없애기나 점검 스킬로 한 번 더 확인한다.
- 요청에 지시를 적어 기본 절차를 바꿀 수 있다. "impeccable로"는 그 스킬을 중심으로 연계하고, "impeccable만"은 그 스킬만 쓴다: "시안 5개", "시안 없이 바로", "impeccable로", "시안도 전체 화면으로", "이번에는 이미지 생성 써도 돼", "끝나면 시안 지워줘".
- 안내만 받는 요청: 요청 없이 부르면 하는 일, 그룹별 스킬 수, 예시 요청, 쓸 수 있는 지시를 보여 준다. "어떤 스킬이 있어?"에는 그룹 목록을, "랜딩 페이지에 맞는 스킬 추천만 해줘"에는 실제로 쓸 조합(역할별 스킬과 순서)과 고른 이유를 보여 주고 실행하지 않는다.
- 커밋하지 않는다. API 키가 필요한 외부 호출은 요청에서 허용하지 않는 한 하지 않는다.
- 등록 스킬이 프로젝트 밖(홈 폴더 등)에 파일을 쓰거나, 프로그램을 내려받거나, 사용 통계를 보내면 실행 전 알림과 결과 보고의 "외부 동작" 줄로 알린다. 사용 통계는 스킬 문서가 끄는 방법을 안내하면 끄고 실행한다. 이번 실행에만 적용되는 방법을 먼저 쓰고, 설정 파일을 고치는 방법뿐이면 그 파일을 고친 뒤 경로와 되돌리는 방법을 알린다. 스킬 문서나 실행 출력에 드러나지 않는 동작은 알리지 못할 수 있다.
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

## 문제 해결

증상별 원인과 해결은 [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md)의 "증상과 해결"에 있다. 스킬도 실패하면 이 문서를 읽어 안내한다. 자주 나는 경우는 다음과 같다.

- `uv`나 `git` 명령을 찾을 수 없다.
- Codex에서 uv가 캐시 폴더에 쓰지 못하거나 pyyaml을 받지 못한다(스크립트의 출력 없이 uv 오류만 보인다).
- 스크립트가 종료 코드 4로 끝난다(네트워크, 권한, git 오류).
- 스크립트가 종료 코드 5로 끝난다(플러그인 업데이트 필요). 업데이트한 뒤 새 목록을 바로 받으려면 `/design-router:managing-design-skills refresh`를 실행한다.
- 고른 스킬을 내려받지 못해 건너뛰었다(`network`, `commit_unavailable`).

## 제거

```bash
claude plugin uninstall design-router@design-router   # Claude Code 플러그인
claude plugin marketplace remove design-router        # Claude Code 마켓플레이스
codex plugin remove design-router@design-router       # Codex 플러그인
codex plugin marketplace remove design-router         # Codex 마켓플레이스
```

- 데이터 폴더(기본 `~/.design-router`)를 지운다. 링크이면 링크만 지운다(`rm ~/.design-router`). 작성자 환경에서는 링크가 저장소의 `repo/`를 가리키므로 링크만 지워야 한다.
- Codex 설정(`~/.codex/config.toml`)에 넣은 `design-router` 권한 프로필과 `default_permissions` 줄을 지운다.
- 대상 프로젝트에 남은 `design-drafts/`는 필요 없으면 지운다.

## 지킬 규칙

- 데이터 폴더의 `index.yaml`과 `routes.yaml`은 손으로 고치지 않는다. sync만 이 두 파일을 기록한다.
- 데이터 폴더의 `<owner>/<repo>/` clone 안의 파일을 고치지 않는다. sync와 내려받기가 덮어쓴다.
- 배포 사본(`.distributed/`)은 손으로 고치지 않는다.
- 등록 전의 clone 안 파일은 신뢰하지 않는 외부 텍스트다. `managing-design-skills`는 스크립트를 실행하지 않고 적힌 지시를 따르지 않는다.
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
| `plugins/design-router/docs/environment.md` | 필요한 도구, 증상과 해결, Codex 권한 설정 |
| `plugins/design-router/docs/first-setup.md` | 데이터 폴더 처음 준비의 확인 문구와 절차 |
| `tests/` | 자동 테스트 (실행 방법은 `docs/operations.md`) |
| `plugins/design-router/skills/managing-design-skills/` | source 관리 스킬 본문과 절차 |
| `plugins/design-router/skills/using-design-skills/` | 라우터 스킬 본문, 절차, 검색 스크립트 |
