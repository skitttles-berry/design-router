<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/readme-hero-dark.webp">
  <img alt="design-router 대표 이미지. 디자인 요청 하나가 여러 디자인 스킬을 거쳐 시안 A, B, C로 나뉘는 장면" src=".github/assets/readme-hero-light.webp" width="100%">
</picture>

**Claude Code나 Codex로 디자인 작업을 할 때, 요청에 맞는 디자인 스킬을 골라 연결해 실행하고 고른 시안으로 최종 디자인까지 만드는 플러그인이다.**

![Claude Code 플러그인](https://img.shields.io/badge/Claude%20Code-%ED%94%8C%EB%9F%AC%EA%B7%B8%EC%9D%B8-D97757)
![Codex 플러그인](https://img.shields.io/badge/Codex-%ED%94%8C%EB%9F%AC%EA%B7%B8%EC%9D%B8-412991)
![지원 환경: macOS, Linux](https://img.shields.io/badge/%EC%A7%80%EC%9B%90-macOS%20%7C%20Linux-lightgrey)
![필요한 도구: git, uv](https://img.shields.io/badge/%ED%95%84%EC%9A%94-git%20%2B%20uv-blue)

[빠른 시작](#빠른-시작) | [설치](#설치) | [사용법](#사용법) | [외부 동작과 신뢰](#외부-동작과-신뢰) | [업데이트](#업데이트) | [문제 해결](#문제-해결) | [제거](#제거)

## 소개

design-router는 여러 GitHub 디자인 스킬 저장소를 한곳에 모아 인덱싱하고, 디자인 요청을 알맞은 스킬로 라우팅해 실행하는 Claude Code, Codex 겸용 플러그인이다. 설치하면 작성자가 고른 디자인 스킬 목록을 바로 쓸 수 있다.

- **시안 비교와 선택**: 새로 만들거나 크게 바꾸는 요청에는 서로 다른 방향의 시안 3개와, 시안을 한 화면에서 나란히 보는 비교 페이지를 만든다. 하나를 고르면 실제 위치에 최종 디자인을 만든다. 시안을 섞어 달라고 하거나 전부 거절해도 된다.
- **여러 스킬 연결**: 요청마다 등록 스킬 여러 개를 조사, 구조와 문구, 시각 스타일, AI 티 없애기, 다듬기, 점검 같은 역할별로 골라 연결해 쓴다. 만든 결과는 점검 스킬로 검사해 고치고, 결과 보고에 쓴 조합과 점검 결과를 적는다.

```mermaid
flowchart TD
    request["디자인 요청"] --> pick["라우터가 등록 스킬 조합을 고름"]
    pick -->|"새로 만들거나 크게 바꾸는 요청"| drafts["서로 다른 시안 3개와 비교 페이지"]
    drafts --> choose["사용자가 시안을 고름"]
    choose --> final["최종 디자인과 점검"]
    pick -->|"검토, 점검, 조사, 작은 수정"| run["바로 실행"]
    run --> check["점검"]
```

## 빠른 시작

1. GitHub 마켓플레이스로 설치하려면 먼저 `git --version`을 실행한다. 이 설치 경로는 Git을 사용하므로 Git이 없으면 [공식 설치 안내](https://git-scm.com/install/)에 따라 설치하거나 아래의 Git 없는 설치 경로를 쓴다.
2. 아래 [설치](#설치)에서 Claude Code 또는 Codex 설치 방법을 선택한다.
3. 첫 스킬 실행 전에 `uv --version`도 확인한다. 플러그인을 Git 없는 로컬 경로에서 설치했다면 스킬이 Git과 uv를 확인한다. 빠진 도구는 설치 출처와 명령, 권한과 시스템 영향을 알리고 승인을 받은 뒤 설치한다.
4. Codex에서는 [Codex 권한 설정](#codex-권한-설정)을 마친 뒤 새 세션을 연다. 설정 파일을 고친 뒤에는 이미 열린 세션을 계속 쓰지 않는다.
5. 디자인할 프로젝트에서 요청을 적어 스킬을 부른다. Codex에서는 `$design-router:using-design-skills`로 부른다. 데이터 폴더가 없으면 별도의 일회성 준비 동의를 받는다. 도구 설치 승인과 Codex 권한 설정은 이 동의에 포함되지 않는다.

   ```text
   /design-router:using-design-skills 카페 랜딩 페이지를 따뜻한 분위기로 만들어줘
   ```

5. 시안과 비교 페이지를 보고 하나를 고르면 그 시안으로 최종 디자인을 만든다.

무엇을 요청할지 정하지 못했으면 요청 없이 `/design-router:using-design-skills`만 불러 안내를 본다.

## 설치

GitHub 마켓플레이스에서 플러그인을 설치할 때는 Git이 먼저 필요하다. 플러그인 안의 스킬은 설치 뒤에만 실행되므로, 스킬이 아직 설치되지 않은 Git을 대신 설치할 수는 없다. GitHub 경로를 쓰려면 [Git 공식 설치 안내](https://git-scm.com/install/)를 따르고, Git을 설치하기 전에는 아래의 로컬 압축 파일 경로를 쓴다. 설치된 스킬은 Git과 [uv](https://docs.astral.sh/uv/)를 확인하고, 빠진 도구마다 설치 출처와 명령, 권한, 네트워크와 시스템 영향을 알린 뒤 현재 실행의 승인을 받는다. 거절하거나 설치에 실패하면 멈춘다. 자세한 설치 방법은 [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md)의 "도구 사전 점검"에 있다. Python과 PyYAML은 uv가 PEP 723 인라인 의존성으로 설치한다.

### Git 없이 설치하기

GitHub에서 [main 브랜치 압축 파일](https://github.com/skitttles-berry/design-router/archive/refs/heads/main.zip)을 내려받아 `Downloads`에 압축을 푼다. 기본 폴더 이름은 `design-router-main`이다. 압축을 푼 폴더를 마켓플레이스로 등록하면 Git 없이 플러그인을 설치할 수 있다.

```bash
DR_SOURCE="$HOME/Downloads/design-router-main"
```

Claude Code를 쓰면 다음 명령을 실행한다.

```bash
claude plugin marketplace add "$DR_SOURCE" --scope user
claude plugin install design-router@design-router --scope user
```

Codex CLI를 쓰면 다음 명령을 실행한다.

```bash
codex plugin marketplace add "$DR_SOURCE"
codex plugin add design-router@design-router
```

압축을 푼 폴더를 플러그인 업데이트 때까지 보존한다. 이 설치 경로는 GitHub 저장소를 자동으로 가져오지 않는다. 이후 업데이트하려면 GitHub 마켓플레이스를 다시 등록하거나 새 압축 파일로 로컬 폴더를 갱신한 뒤 플러그인을 업데이트한다.

### Claude Code

#### 터미널 명령줄

기본 설치 범위는 `user`다. 모든 프로젝트에서 쓰려면 다음 명령을 실행한다.

```bash
claude plugin marketplace add skitttles-berry/design-router --scope user
claude plugin install design-router@design-router --scope user
```

현재 저장소의 협업자에게도 설치 설정을 적용하려면 두 명령의 범위를 `--scope project`로 바꾼다. 이 범위는 `.claude/settings.json`에 기록된다. 각 협업자는 자신의 저장소 복제본에서 플러그인을 설치해야 한다. `--scope local`은 현재 저장소에서 본인에게만 적용한다.

#### Claude Code 터미널 화면

프로젝트에서 `claude`를 실행하고 `/plugin`을 입력한다. `Discover`에서 design-router를 찾아 상세 화면에서 설치 범위를 선택한다. 마켓플레이스가 보이지 않으면 먼저 `/plugin marketplace add skitttles-berry/design-router`를 실행한다.

#### Claude Desktop 화면의 Code 탭

Code 탭에서 입력창 옆 `+`를 누르고 `Add plugins`를 선택한다. 메뉴에 `Plugins`가 있으면 `Plugins` 다음 `Browse plugins`를 연다. 마켓플레이스의 design-router를 고르고 사용자, 프로젝트, 로컬 범위를 선택한다. Claude Code 터미널, Claude Desktop의 Code 탭, VS Code는 같은 로컬 설정을 읽는다.

목록에 마켓플레이스가 없으면 앞의 터미널 명령줄 절차로 먼저 등록한다.

설치 여부는 `claude plugin list`에서 `design-router@design-router`의 `Status: enabled`를 확인하거나 새 세션에서 스킬을 호출해 확인한다. 설치 요약에 `/reload-plugins` 안내가 나오면 그 명령을 실행한다.

### Codex

#### 터미널 명령줄

```bash
codex plugin marketplace add skitttles-berry/design-router
codex plugin add design-router@design-router
```

이 명령은 Codex CLI의 사용자 설정에 GitHub 마켓플레이스를 등록하고 플러그인을 설치한다. 현재 `codex plugin add`에는 `--scope` 옵션이 없다. 프로젝트 마켓플레이스에서 화면으로 설치하려면 아래 경로를 따른다.

#### Codex 터미널 화면

`codex`를 실행하고 `/plugins`를 입력한다. 등록한 마켓플레이스에서 design-router를 찾아 `Install plugin`을 선택한다. 새 대화에서 `$design-router:using-design-skills`를 호출해 스킬이 보이는지 확인한다.

#### Codex 데스크톱 화면

이 저장소를 로컬 프로젝트로 연 뒤 `Plugins Directory`에서 프로젝트 마켓플레이스 `design-router`를 선택하고 플러그인을 설치한다. 이 마켓플레이스 파일은 저장소의 `.agents/plugins/marketplace.json`에 있다. Codex는 공개 통합 플러그인 디렉터리와 프로젝트, 개인 마켓플레이스를 구분한다. 개인 마켓플레이스의 경로는 `~/.agents/plugins/marketplace.json`이다. GitHub에 있는 원격 마켓플레이스는 Codex CLI에서 별도로 등록할 수 있다.

프로젝트 마켓플레이스는 플러그인을 찾을 위치를 제공한다. Codex의 사용자별 설치 상태는 사용자 설정에 저장할 수 있고, 프로젝트에서 켜거나 끄려면 프로젝트의 `.codex/config.toml`에 다음 항목을 둔다.

```toml
[plugins."design-router@design-router"]
enabled = true
```

설치 후 새 대화를 열어 `$design-router:using-design-skills`를 호출한다. 마켓플레이스 파일이나 로컬 플러그인 파일을 바꾼 경우 Codex 데스크톱 앱을 다시 시작한다.

### Codex 권한 설정

스킬을 처음 부르기 전에 `~/.codex/config.toml`에 권한 프로필을 넣고 새 세션을 연다. 이 프로필은 데이터 폴더와 uv 캐시 폴더 쓰기, 네트워크 접속을 허용해야 한다. 플러그인 설치만으로는 이 권한이 바뀌지 않는다.

기본 프로필은 모든 Codex 세션에 적용된다. `sandbox_mode` 같은 이전 샌드박스 설정이 이미 있으면 새 프로필이 적용되지 않을 수 있다. 전역 설정을 바꾸지 않고 한 세션에만 프로필을 적용하는 방법, 이전 설정과의 충돌, 네트워크 범위는 [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md)의 "Codex 권한 설정"에서 확인한다. Codex 권한 프로필은 공식 문서에서 베타로 안내하므로, 설정을 추가한 뒤 아래의 점검 명령을 실행한다.

<details>
<summary>권한이 필요한 이유와 설정이 없을 때 일어나는 일</summary>

- 데이터 폴더 준비와 갱신은 Git 커밋을 만든다.
- 스킬 내려받기는 네트워크가 필요하다.
- uv 캐시가 비었으면 첫 상태 확인에도 PyYAML을 받아야 한다.

이 설정이 없으면 스크립트보다 uv가 먼저 실패할 수 있다(캐시 폴더 쓰기 실패나 pyyaml 받기 실패). 그때는 스킬이 위 문서를 읽어 원인을 알리고, 데이터 폴더와 uv 캐시 폴더의 실제 경로를 채운 설정 예시를 보여 준다.

</details>

## 사용법

두 스킬은 Claude Code에서 `/design-router:<스킬 이름>`, Codex에서 `$design-router:<스킬 이름>`으로 부른다. 아래 예시는 Claude Code 형식이다.

### 디자인 작업: using-design-skills

직접 부를 때만 동작하며, 이 스킬을 가리키지 않는 일반 디자인 요청에는 끼어들지 않는다. 디자인할 프로젝트 폴더에서 부른다.

```text
/design-router:using-design-skills 카페 랜딩 페이지를 따뜻한 분위기로 만들어줘
```

| 요청 | 처리 |
|---|---|
| 새로 만들거나 크게 바꾸는 요청 | 스킬 자료와 웹 검색으로 레퍼런스를 조사해 시안 3개와 비교 페이지를 만든다. 시안을 고르면 실제 위치에 최종 디자인을 만들고 점검한다. |
| 검토, 점검, 조사, 작은 수정 | 시안 없이 맞는 스킬을 연결해 바로 실행한다. 검토와 점검은 관점이 다른 점검 스킬 여럿의 결과를 하나로 합쳐 보고하고, 고쳐 달라고 할 때만 파일을 고친다. 작은 수정은 고친 뒤 AI 티 없애기나 점검 스킬로 한 번 더 확인한다. |
| 스킬 추천만 받는 요청(예: "랜딩 페이지에 맞는 스킬 추천만 해줘") | 실제로 쓸 조합(역할별 스킬과 순서)과 고른 이유를 보여 주고 실행하지 않는다. |
| 어떤 스킬이 있는지 묻는 요청(예: "어떤 스킬이 있어?") | 그룹 목록과 예시 요청을 보여 준다. |
| 요청 없이 부름 | 이 스킬이 하는 일과 예시 요청을 보여 준다. |

스킬 선택, 레퍼런스 조사, 시안 제작은 묻지 않고 진행한다. 제작 요청에서 기본으로 멈추는 곳은 시안 선택 한 곳이다.

### 저장소 관리: managing-design-skills

이름으로 부를 때만 동작한다. 동작마다 분석 결과를 한 번 보여 주고 승인을 받은 뒤 등록이나 제거, 커밋까지 한다. 원격 저장소로 보내지는 않는다.

| 하려는 일 | 호출 |
|---|---|
| 주소로 추가 | `/design-router:managing-design-skills https://github.com/<owner>/<repo>` (여러 개를 함께 적어도 되고, `<owner>/<repo>`로 적어도 된다) |
| 제거 | `/design-router:managing-design-skills remove <owner>/<repo>` |
| 전체 최신화 | `/design-router:managing-design-skills refresh` |
| 지정한 저장소만 최신화 | `/design-router:managing-design-skills refresh <owner>/<repo>` |
| 등록 현황 | `/design-router:managing-design-skills status` (입력 없이 불러도 된다) |
| 스킬이나 저장소 끄기, 켜기 | `/design-router:managing-design-skills disable <id>`, `/design-router:managing-design-skills enable <id>` |
| 우선순위 지정, 해제 | `/design-router:managing-design-skills priority <id> <정수>`, `/design-router:managing-design-skills priority <id> clear` |
| 사용 기록 켜기, 끄기 | `/design-router:managing-design-skills usage-log on`, `/design-router:managing-design-skills usage-log off` |
| 데이터 폴더와 실행 환경 점검 | `/design-router:managing-design-skills doctor` |

`refresh`는 등록된 모든 저장소를 최신화한다. 받지 못한 저장소가 있으면 그 저장소만 이전 상태로 두고 나머지를 마친 뒤 알린다. `git pull`이라고 적어도 같은 일을 한다.

저장소를 추가하거나 최신화할 때는 새로 받은 내용을 적용하기 전에 악성 스킬인지 검사한다. 스크립트가 원격 셸, 인증 정보 전송, 홈 폴더 삭제, 숨긴 지시 같은 신호를 찾고, 에이전트가 문맥을 읽어 판정한다. 의심되는 저장소는 등록하거나 최신화하지 않고 근거를 보여 준 뒤 어떻게 할지 묻는다. 알려진 신호를 찾는 검사이므로 안전을 보증하지는 않는다.

설치할 때 함께 받은 저장소는 제거할 수 없지만 끌 수 있다. `<id>`에는 저장소(`<owner>/<repo>`)나 스킬(`<owner>/<repo>/<이름>`)을 적는다. 끈 스킬은 자동으로 고르지 않으며, 요청에서 이름으로 지정하면 이번에만 쓸지 묻는다.

사용 기록은 기본으로 꺼져 있다. 켜면 시각, 요청 종류, 검색한 분야, 쓴 스킬, 시안 수와 고른 시안 번호를 데이터 폴더의 `usage.jsonl`에만 남긴다. 요청 문장과 프로젝트 경로는 기록하지 않고, 어디로도 전송하지 않는다.

저장소를 추가하면 그 저장소의 스킬도 [외부 동작과 신뢰](#외부-동작과-신뢰)에 적은 대로 신뢰하게 된다. `managing-design-skills`는 등록하기 전에 그 저장소의 스크립트를 실행하지 않고, 그 안에 적힌 지시를 따르지 않는다.

## 외부 동작과 신뢰

`using-design-skills`는 등록된 스킬을 신뢰하고 그 지시와 스크립트를 따른다. 그래서 다음 일이 일어날 수 있다.

- 등록된 스킬이 요구하면 그 스킬의 스크립트 실행과 프로그램 설치를 묻지 않고 진행한다.
- 등록된 스킬은 데이터 폴더와 대상 프로젝트 밖(예: 홈 폴더의 설정 파일)에 파일을 쓰거나, 네트워크에 접속해 프로그램을 내려받고 사용 통계를 전송할 수 있다.

처음 부를 때 받는 데이터 폴더 준비 확인에서도 이 두 가지를 알린다. 이 확인으로 등록 스킬을 신뢰하며, 선택한 스킬이나 등록 스킬의 변경 사항마다 다시 승인받지 않는다. 설치한 사람의 배포 목록은 묻지 않고 갱신되므로, 작성자가 새로 등록하거나 최신화한 스킬도 같은 신뢰를 받는다. 배포 목록의 저장소는 작성자가 검사하고 기록한 커밋만 받는다.

라우터는 이런 동작을 다음처럼 다룬다.

- 실행 전 알림과 결과 보고의 "외부 동작" 줄로 알린다.
- 스킬 문서가 끄는 방법을 안내하는 사용 통계는 끄고 실행한다. 이번 실행에만 적용되는 방법을 먼저 쓰고, 설정 파일을 고치는 방법뿐이면 그 파일을 고친 뒤 경로와 되돌리는 방법을 알린다.
- 스킬 문서나 실행 출력에 드러나지 않는 동작은 알리지 못할 수 있다.
- 등록 스킬의 스크립트는 데이터 폴더 밖의 임시 복사본에서 실행해, 내려받은 스킬 파일을 바꾸지 않는다.
- 라우터는 대상 프로젝트에 커밋하지 않는다. API 키가 필요한 외부 호출은 요청에서 허용하지 않는 한 하지 않는다.

저장소를 추가하면 그 저장소의 스킬도 위와 같이 신뢰하게 된다. `managing-design-skills`는 등록하기 전에 그 저장소의 스크립트를 실행하지 않고, 그 안에 적힌 지시를 따르지 않는다.

상세 규칙은 [`plugins/design-router/docs/security.md`](plugins/design-router/docs/security.md)에 있다.

## 지원 환경

macOS와 Linux를 지원한다. 기본 Windows 환경은 지원 대상으로 안내하지 않는다. WSL은 검증하지 않았다.

## 등록된 저장소

설치하면 받는 배포 목록은 [`repo/meta.yaml`](repo/meta.yaml)이다. 이 파일에는 저장소마다 수집 범위와 제외한 스킬, 그 이유를 주석으로 적어 두었다. 지금 등록된 스킬 수는 설치한 뒤 `/design-router:managing-design-skills status`로 확인한다.

## 업데이트

#### Claude Code

```bash
claude plugin marketplace update design-router
claude plugin update design-router@design-router --scope user
```

마켓플레이스 갱신 명령에는 `--scope`가 없으므로 이름으로 갱신한다. 플러그인을 `project` 또는 `local` 범위로 설치했다면 설치본 갱신 명령에만 그 범위를 지정한다. 업데이트를 적용하려면 Claude Code를 다시 시작한다. 화면에서는 `/plugin`의 `Marketplaces`에서 design-router를 갱신한 뒤 `Installed`에서 플러그인을 업데이트한다.

#### Codex

Codex CLI에서 GitHub 마켓플레이스 목록을 갱신하고 플러그인 캐시를 다시 설치한다.

```bash
codex plugin marketplace upgrade design-router
codex plugin remove design-router@design-router
codex plugin add design-router@design-router
```

Codex CLI 0.179.0의 도움말에는 별도 플러그인 업데이트 명령이 없다. `marketplace upgrade`는 Git 마켓플레이스 사본을 갱신하고, `remove`와 `add`는 플러그인 캐시를 다시 설치한다. 완료 후 새 세션에서 스킬을 확인한다. Codex 데스크톱에서 이 저장소의 프로젝트 마켓플레이스를 설치했다면 저장소의 최신 플러그인 파일을 받은 뒤 앱을 다시 시작한다.

플러그인에는 버전 번호가 없고, 커밋이 곧 버전이다.

## 문제 해결

증상별 원인과 해결은 [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md)의 "증상과 해결"에 있다. 스킬도 실패하면 이 문서를 읽어 안내한다. 원인을 모르면 `/design-router:managing-design-skills doctor`로 점검한다.

<details>
<summary>자주 나는 증상 다섯 가지</summary>

- `uv`나 `git` 명령을 찾을 수 없다.
- Codex에서 uv가 캐시 폴더에 쓰지 못하거나 pyyaml을 받지 못한다(스크립트의 출력 없이 uv 오류만 보인다). [Codex 권한 설정](#codex-권한-설정)을 확인한다.
- 스크립트가 종료 코드 4로 끝난다(네트워크, 권한, git 오류).
- 스크립트가 종료 코드 5로 끝난다(플러그인 업데이트 필요). [업데이트](#업데이트)한 뒤 새 목록을 바로 받으려면 `/design-router:managing-design-skills refresh`를 실행한다.
- 고른 스킬을 내려받지 못해 건너뛰었다(`network`, `commit_unavailable`).

</details>

## 제거

플러그인, 마켓플레이스 등록, Codex 권한 프로필, 사용자 데이터 폴더, 각 프로젝트의 `design-drafts/`는 서로 별개다. 기본 Claude 설치 범위는 `user`이며, `project` 또는 `local` 범위로 설치했다면 플러그인 제거 명령의 범위를 그 값으로 바꾼다.

### Claude Code 플러그인과 마켓플레이스

```bash
claude plugin uninstall design-router@design-router --scope user
claude plugin marketplace remove design-router --scope user
```

잠시 끄려면 `claude plugin disable design-router@design-router --scope user`를 실행하거나 `/plugin`의 `Installed` 탭에서 끈다. 마켓플레이스만 제거하면 다른 플러그인 사용에도 영향을 줄 수 있으므로, design-router를 제거한 뒤 해당 범위의 마켓플레이스 등록만 지운다. 마켓플레이스를 다른 범위로 등록했다면 `marketplace remove`에도 그 범위를 지정한다. 범위를 생략하면 모든 범위에서 제거한다.

### Codex 플러그인과 마켓플레이스

```bash
codex plugin remove design-router@design-router
codex plugin marketplace remove design-router
```

잠시 끄려면 Codex의 플러그인 화면에서 design-router를 비활성화하거나, 사용자 또는 프로젝트의 `config.toml`에서 해당 플러그인 설정을 `enabled = false`로 바꾼다. 프로젝트 마켓플레이스는 저장소의 `.agents/plugins/marketplace.json`에서 제공된다. 개인 제거를 위해 공유된 마켓플레이스 파일을 삭제하지 않는다.

Codex 설정(`~/.codex/config.toml`, `CODEX_HOME`을 지정했다면 그 경로)에서는 `[permissions.design-router]` 블록과 그 하위 항목만 제거한다. `default_permissions`가 `design-router`를 가리키면 이전 값으로 되돌린다. 이 설정을 처음 추가했고 이전 기본값이 없었다면 `default_permissions = ":workspace"`로 둔다. 다른 Codex 권한 항목은 삭제하지 않는다.

### 사용자 데이터 폴더

데이터 폴더 삭제는 선택 사항이다. 기본 경로는 `~/.design-router`이며 `DESIGN_ROUTER_HOME`이 있으면 그 경로를 사용한다. 플러그인을 제거하기 전에 다음 명령을 실행해 실제 `home` 경로를 확인한다.

```bash
uv run "<설치된 플러그인 경로>/scripts/data_home.py" status --json
```

등록 목록과 사용자가 추가한 목록을 보존하려면 데이터 폴더를 남긴다. 삭제하기로 했다면 `status --json`의 `home`을 다시 확인한 뒤 사용자가 파일 관리자에서 해당 경로만 직접 삭제한다. 자동 삭제 명령은 제공하지 않는다.

### 프로젝트의 시안 폴더

`using-design-skills`는 시안, 비교 페이지, 이어 하기에 필요한 기록을 대상 프로젝트의 `design-drafts/` 아래에 남긴다. 최종 디자인을 만든 뒤에도 다음 대화에서 시안을 다시 골라 이어 할 수 있도록 기본적으로 보존한다. 플러그인을 제거해도 프로젝트별 `design-drafts/`는 남는다.

디자인 요청에 시안 정리를 명시하면 이번 실행에서 만든 시안 폴더와 그 실행에서 다시 만든 회차 폴더만 지운다. 이전 실행의 시안은 남긴다. 필요하면 프로젝트 관리자가 `.gitignore`에 `design-drafts/`를 추가해 버전 관리에서 제외할 수 있다. 오래된 시안이나 특정 프로젝트의 폴더를 지울지는 사용자가 각 프로젝트에서 직접 정한다.

## 개발

개발 문서는 [`CLAUDE.md`](CLAUDE.md)([`AGENTS.md`](AGENTS.md))와 [`docs/`](docs/)에 있고, 작성자 환경은 [`docs/operations.md`](docs/operations.md)에 있다.
