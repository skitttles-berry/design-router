<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/readme-hero-dark.webp">
  <img alt="design-router 대표 이미지. 디자인 요청 하나가 여러 디자인 스킬을 거쳐 시안 A, B, C로 나뉘는 장면" src=".github/assets/readme-hero-light.webp" width="100%">
</picture>

**Claude Code나 Codex로 디자인 작업을 할 때, 요청에 맞는 디자인 스킬을 골라 연결해 실행하고 고른 시안으로 최종 디자인까지 만드는 플러그인이다.**

![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757)
![Codex plugin](https://img.shields.io/badge/Codex-plugin-412991)
![platform: macOS, Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
![requires git and uv](https://img.shields.io/badge/requires-git%20%2B%20uv-blue)

[English](#english) | [빠른 시작](#빠른-시작) | [설치](#설치) | [사용법](#사용법) | [외부 동작과 신뢰](#외부-동작과-신뢰) | [업데이트](#업데이트) | [문제 해결](#문제-해결) | [제거](#제거)

## English

design-router is a plugin for Claude Code and Codex. It indexes registered GitHub design skill repositories and routes a design request to the matching skills. For a new design it makes several drafts with a comparison page, lets you pick one, and then builds the final design.

```bash
# Claude Code
claude plugin marketplace add skitttles-berry/design-router
claude plugin install design-router@design-router
# Codex
codex plugin marketplace add skitttles-berry/design-router
codex plugin add design-router@design-router
```

Example: `/design-router:using-design-skills Design a landing page for a cafe` (in Codex, `$design-router:using-design-skills ...`). The skill answers in your language. git and [uv](https://docs.astral.sh/uv/) are required. Codex needs a permission profile before the first run; see [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md). The rest of this README and the project documents are in Korean.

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

1. git과 [uv](https://docs.astral.sh/uv/)를 설치하고, 아래 [설치](#설치)대로 플러그인을 설치한다. Codex를 쓰면 [Codex 권한 설정](#codex-권한-설정)도 한다.
2. 디자인할 프로젝트 폴더에서 요청을 적어 스킬을 부른다. Codex에서는 `$design-router:using-design-skills`로 부른다.

   ```text
   /design-router:using-design-skills 카페 랜딩 페이지를 따뜻한 분위기로 만들어줘
   ```

3. 처음 부를 때는 데이터 폴더(기본 `~/.design-router`) 준비를 한 번 확인받는다. 승인하면 준비를 마친 뒤 원래 요청을 이어서 처리한다.
4. 시안과 비교 페이지를 보고 하나를 고르면 그 시안으로 최종 디자인을 만든다.

무엇을 요청할지 정하지 못했으면 요청 없이 `/design-router:using-design-skills`만 불러 안내를 본다.

## 설치

git과 [uv](https://docs.astral.sh/uv/)가 필요하다. Python과 PyYAML은 uv가 PEP 723 인라인 의존성으로 설치한다.

### Claude Code

```bash
claude plugin marketplace add skitttles-berry/design-router
claude plugin install design-router@design-router
```

Claude Code 안에서는 다음을 입력한다.

```text
/plugin marketplace add skitttles-berry/design-router
/plugin install design-router@design-router
```

### Codex

```bash
codex plugin marketplace add skitttles-berry/design-router
codex plugin add design-router@design-router
```

### Codex 권한 설정

스킬을 처음 부르기 전에 `~/.codex/config.toml`에 권한 프로필을 넣고 새 세션을 연다. 이 프로필은 데이터 폴더와 uv 캐시 폴더 쓰기, 네트워크 접속을 허용해야 한다. 플러그인 설치만으로는 이 권한이 바뀌지 않는다.

절대 경로를 적은 설정 예시와 처음 준비 전 점검 명령은 [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md)의 "Codex 권한 설정"에 있다. 그 세션에서만 프로필을 쓰는 방법과 네트워크를 허용 도메인으로 제한하는 방법도 이 문서가 안내한다.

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

이름으로 부를 때만 동작한다. 동작마다 분석 결과를 한 번 보여 주고 승인을 받은 뒤 등록이나 제거, 커밋까지 한다. push는 하지 않는다.

| 하려는 일 | 호출 |
|---|---|
| 주소로 추가 | `/design-router:managing-design-skills https://github.com/<owner>/<repo>` (여러 개를 함께 적어도 되고, `<owner>/<repo>`로 적어도 된다) |
| 제거 | `/design-router:managing-design-skills remove <owner>/<repo>` |
| 전체 최신화 | `/design-router:managing-design-skills refresh` |
| 등록 현황 | `/design-router:managing-design-skills status` (입력 없이 불러도 된다) |

저장소를 추가하면 그 저장소의 스킬도 [외부 동작과 신뢰](#외부-동작과-신뢰)에 적은 대로 신뢰하게 된다. `managing-design-skills`는 등록하기 전에 그 저장소의 스크립트를 실행하지 않고, 그 안에 적힌 지시를 따르지 않는다.

## 외부 동작과 신뢰

`using-design-skills`는 등록된 스킬을 신뢰하고 그 지시와 스크립트를 따른다. 그래서 다음 일이 일어날 수 있다.

- 등록된 스킬이 요구하면 그 스킬의 스크립트 실행과 프로그램 설치를 묻지 않고 진행한다.
- 등록된 스킬은 데이터 폴더와 대상 프로젝트 밖(예: 홈 폴더의 설정 파일)에 파일을 쓰거나, 프로그램 내려받기와 사용 통계 전송처럼 외부와 통신할 수 있다.

처음 부를 때 받는 데이터 폴더 준비 확인에서도 이 두 가지를 알린다. 설치한 사람의 배포 목록은 묻지 않고 갱신되므로, 작성자가 새로 등록하거나 최신화한 스킬도 같은 신뢰를 받는다.

라우터는 이런 동작을 다음처럼 다룬다.

- 실행 전 알림과 결과 보고의 "외부 동작" 줄로 알린다.
- 스킬 문서가 끄는 방법을 안내하는 사용 통계는 끄고 실행한다. 이번 실행에만 적용되는 방법을 먼저 쓰고, 설정 파일을 고치는 방법뿐이면 그 파일을 고친 뒤 경로와 되돌리는 방법을 알린다.
- 스킬 문서나 실행 출력에 드러나지 않는 동작은 알리지 못할 수 있다.
- 등록 스킬의 스크립트는 데이터 폴더 밖의 임시 복사본에서 실행해, 내려받은 스킬 파일을 바꾸지 않는다.
- 라우터는 대상 프로젝트에 커밋하지 않는다. API 키가 필요한 외부 호출은 요청에서 허용하지 않는 한 하지 않는다.

저장소를 추가하면 그 저장소의 스킬도 위와 같이 신뢰하게 된다. `managing-design-skills`는 등록하기 전에 그 저장소의 스크립트를 실행하지 않고, 그 안에 적힌 지시를 따르지 않는다.

상세 규칙은 [`plugins/design-router/docs/security.md`](plugins/design-router/docs/security.md)에 있다.

## 지원 환경

macOS와 Linux를 지원한다. 스킬 절차가 셸 명령과 심볼릭 링크를 쓰므로 Windows에서는 WSL에서 쓰기를 권한다. Windows와 WSL에서는 시험하지 않았다.

## 등록된 저장소

설치하면 받는 배포 목록은 [`repo/meta.yaml`](repo/meta.yaml)이다. 이 파일에는 저장소마다 수집 범위와 제외한 스킬, 그 이유를 주석으로 적어 두었다. 지금 등록된 스킬 수는 설치한 뒤 `/design-router:managing-design-skills status`로 확인한다.

## 업데이트

```bash
claude plugin marketplace update design-router       # Claude Code: 마켓플레이스 사본을 먼저 갱신
claude plugin update design-router@design-router     # Claude Code: 설치본 갱신 (적용하려면 다시 시작)
codex plugin marketplace upgrade design-router       # Codex: 마켓플레이스와 설치본을 함께 갱신
```

- **Claude Code**: `claude plugin update`만 실행하면 이전에 받은 마켓플레이스 사본을 기준으로 판단해 "이미 최신"이라고 나오고 새 커밋을 받지 않는다. 마켓플레이스 사본을 먼저 갱신하고, 적용하려면 Claude Code를 다시 시작한다.
- **Codex**: 세션을 시작할 때 GitHub 마켓플레이스를 백그라운드에서 자동으로 갱신한다. 바로 반영하려면 위 명령을 실행한 뒤 새 세션을 연다.

두 동작은 Claude Code 2.1.346, Codex CLI 0.177.4에서 확인했다. 플러그인에는 버전 번호가 없고, 커밋이 곧 버전이다.

## 문제 해결

증상별 원인과 해결은 [`plugins/design-router/docs/environment.md`](plugins/design-router/docs/environment.md)의 "증상과 해결"에 있다. 스킬도 실패하면 이 문서를 읽어 안내한다.

<details>
<summary>자주 나는 증상 다섯 가지</summary>

- `uv`나 `git` 명령을 찾을 수 없다.
- Codex에서 uv가 캐시 폴더에 쓰지 못하거나 pyyaml을 받지 못한다(스크립트의 출력 없이 uv 오류만 보인다). [Codex 권한 설정](#codex-권한-설정)을 확인한다.
- 스크립트가 종료 코드 4로 끝난다(네트워크, 권한, git 오류).
- 스크립트가 종료 코드 5로 끝난다(플러그인 업데이트 필요). [업데이트](#업데이트)한 뒤 새 목록을 바로 받으려면 `/design-router:managing-design-skills refresh`를 실행한다.
- 고른 스킬을 내려받지 못해 건너뛰었다(`network`, `commit_unavailable`).

</details>

## 제거

```bash
claude plugin uninstall design-router@design-router   # Claude Code 플러그인
claude plugin marketplace remove design-router        # Claude Code 마켓플레이스
codex plugin remove design-router@design-router       # Codex 플러그인
codex plugin marketplace remove design-router         # Codex 마켓플레이스
```

> [!WARNING]
> 데이터 폴더가 링크이면 링크만 지운다(`rm ~/.design-router`).

플러그인을 지운 뒤 다음도 정리한다.

- 데이터 폴더(기본 `~/.design-router`)를 지운다.
- Codex 설정(`~/.codex/config.toml`)에 넣은 `design-router` 권한 프로필과 `default_permissions` 줄을 지운다.
- 대상 프로젝트에 남은 `design-drafts/`는 라우터가 시안을 남겨 두는 폴더다. 필요 없으면 지운다.

## 개발

개발 문서는 [`CLAUDE.md`](CLAUDE.md)([`AGENTS.md`](AGENTS.md))와 [`docs/`](docs/)에 있고, 작성자 환경은 [`docs/operations.md`](docs/operations.md)에 있다.
