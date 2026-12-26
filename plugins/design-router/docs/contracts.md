# 외부 계약

이 프로젝트의 외부 소비자는 세 종류다. 사람과 managing-design-skills 스킬은 데이터 폴더의 `meta.yaml`을 편집하고 sync CLI를 실행한다. 라우터 스킬 using-design-skills는 데이터 폴더의 `routes.yaml`, `index.yaml`, `meta.yaml`을 보조 스크립트 `find_skills.py`로 읽는다. 두 스킬은 데이터 폴더의 위치, 준비, 배포 사본 갱신, 필요 시 내려받기를 보조 스크립트 `data_home.py`에 맡긴다.

아래에서 `<플러그인>`은 설치된 플러그인 폴더(이 문서가 든 `docs/`의 상위 폴더)다. 스크립트 경로는 모두 이 폴더 기준이다.

## 공통 규칙

- 모든 경로는 데이터 폴더 기준 상대 경로다. 사용자 모드의 배포 사본도 같은 기준이다(`.distributed/`가 아니라 데이터 폴더 기준).
- skill id는 `<source.id>/<name>`이며 전역에서 유일하다. 두 인덱스 사이의 연결 키는 id다.
- 생성 파일은 block 스타일 YAML이고 UTF-8이다. 파일 앞부분에 `#` 주석 헤더가 있다.
- 값이 없는 선택 필드는 키 자체가 없다. 소비자는 키가 없는 경우를 값이 없는 것으로 처리해야 한다.
- 스킬 순서는 meta.yaml의 source 순서, source 안에서는 SKILL.md 경로의 정렬 순서다.

## 문서 참조 표기

스킬 폴더와 플러그인 `docs/` 안에서 다른 문서의 절을 제목으로 가리킬 때는 `` `<문서 경로>`의 "<절 제목>" `` 한 가지로 쓴다. 같은 문서의 절 여러 개는 `` `<문서 경로>`의 "<절 제목>", "<절 제목>" ``처럼 쉼표와 공백으로 잇는다.

- 절 제목은 대상 문서의 제목 줄에서 앞의 `#`과 공백을 뺀 글자 그대로다. 번호(`1. 시작`)와 괄호(`(using-design-skills)`)도 제목에 든다.
- 문서 경로는 다음 가운데 하나다.
  - 가리키는 쪽 문서가 든 폴더 기준 상대 경로(예: 플러그인 `docs/`에서 `../skills/managing-design-skills/SKILL.md`)
  - 스킬 폴더 안의 문서에서는 스킬 폴더 기준 경로(`SKILL.md`, `references/<파일>`, `../../docs/<파일>`)
  - 플러그인 `docs/`의 문서는 파일 이름만(`contracts.md`)
  - 자리 표시로 시작하는 경로. `<skill>/`, `<스킬 폴더>/`는 스킬 폴더, `<플러그인>/`은 플러그인 폴더다.
- 절 하나만 읽을 때는 그 제목 줄부터, 수준이 같거나 더 높은(`#`이 같거나 적은) 다음 제목 줄 전까지 읽는다. 코드 블록 안의 `#` 줄은 제목이 아니다.
- 같은 문서 안의 절은 `위 "<절 제목>"`, `아래 "<절 제목>"`처럼 가리킨다.
- 절 제목은 약속이다. 제목을 바꾸거나 절을 옮기면 그 절을 가리키는 곳을 함께 고친다. 이 표기로 가리킨 제목이 대상 문서에 실제로 있는지는 자동 테스트가 확인한다.

## 데이터 폴더

`meta.yaml`이 있는 폴더다. 등록 목록, 인덱스, clone을 담는다. 플러그인 폴더는 설치와 업데이트 때 새로 복사되므로 상태를 쓰지 않고, 모든 상태는 데이터 폴더에 둔다.

데이터 폴더를 사용하는 스크립트는 같은 순서로 폴더를 정하고, 링크를 따라간 실제 경로를 쓴다.

1. 스크립트 인자 `--home <경로>`
2. 환경 변수 `DESIGN_ROUTER_HOME`
3. `~/.design-router`

| 모드 | 조건 | 구성 |
|---|---|---|
| 작성자 모드 | `.distributed/`가 없다 | 배포 목록의 원본. `meta.yaml`, `index.yaml`, `routes.yaml`과 모든 source의 전체 clone. 작성자의 데이터 폴더는 배포 저장소의 `repo/`다. |
| 사용자 모드 | `.distributed/`가 있다 | 다른 설치자의 데이터 폴더. 아래 구성 |

사용자 모드의 구성:

```
<데이터 폴더>/
├── .git/
├── .gitignore            ← 추적하지 않음: clone 폴더, .distributed/checked_at, usage.jsonl, .tmp로 시작하는 항목
├── .distributed/         ← 배포 사본
│   ├── meta.yaml         ← 배포 목록 사본 (세 파일은 같은 커밋에서 받은 것)
│   ├── index.yaml
│   ├── routes.yaml
│   ├── source.yaml       ← 받은 출처 기록 (추적)
│   └── checked_at        ← 마지막으로 최신 커밋을 확인한 시각 (추적하지 않음)
├── meta.yaml             ← 사용자 목록 (처음에는 sources: [])
├── index.yaml
├── routes.yaml
├── overrides.yaml        ← 사용자 설정: 끈 스킬, 우선순위, 사용 기록 여부 (선택, 추적)
├── usage.jsonl           ← 사용 기록 (켰을 때만 생김, 추적하지 않음)
├── .tmp-refresh-failed   ← 배포 사본 갱신이 마지막으로 실패한 시각 (실패했을 때만 있음, 추적하지 않음)
└── <owner>/<repo>/       ← clone (두 목록 공용)
```

`source.yaml`의 키:

| 키 | 값 |
|---|---|
| `url` | 배포 목록을 받은 git 주소. URL 사용자 정보, query, fragment를 넣지 않는다. SSH URL의 사용자 이름만 허용하고, 비공개 HTTP(S) 저장소는 Git credential helper로 인증한다 |
| `ref` | 받은 브랜치 이름 (`main`) |
| `commit` | 세 파일을 받은 커밋 (40자 16진수) |
| `fetched_at` | 세 파일을 받은 시각 (UTC, ISO 8601, 초 단위) |

- `checked_at`은 같은 형식의 시각 한 줄이다. 확인만 하고 받을 것이 없을 때 커밋할 변경이 생기지 않도록 추적하지 않는다. 없으면 `fetched_at`을 쓴다.
- `.gitignore`는 최상위의 모든 폴더(clone)를 추적하지 않고 `.distributed/`만 추적한다. `.distributed/checked_at`, `usage.jsonl`, `.tmp`로 시작하는 파일과 폴더도 추적하지 않는다. `/usage.jsonl` 줄은 이 줄이 없던 때 준비한 데이터 폴더에는 없으므로, managing-design-skills가 사용 기록을 켤 때 더한다.
- `.tmp-refresh-failed`는 `checked_at`과 같은 형식의 시각 한 줄이다. 갱신에 성공하거나 `data_home.py`가 종료 코드 5(형식 version 불일치)로 끝나면 지운다.
- `checked_at`, `.tmp-refresh-failed`, `.tmp-local-publish`, `usage.jsonl`은 프로그램이 관리하는 상태 및 기록 파일이다. 스크립트는 이 경로의 심볼릭 링크를 따라 쓰지 않는다. `usage.jsonl`이 심볼릭 링크이면 `record-usage`는 종료 코드 4로 끝난다. 사용자가 정한 `meta.yaml`, `index.yaml`, `routes.yaml`의 심볼릭 링크 동작은 별도 규칙을 따른다.
- `overrides.yaml`의 형식은 아래 "overrides.yaml (사용자 설정)"에 있다. `usage.jsonl`은 한 줄에 JSON 하나를 담는다.
- `.distributed/`는 데이터 폴더 안의 `.tmp-dist-<임의>/`에 새 사본을 다 쓴 뒤 이름을 두 번 바꿔 통째로 교체한다(이전 사본은 그 폴더의 `old`, 새 사본은 `new`). 교체, 모드 판정, 목록 읽기, 생성 파일 쌍의 기록은 데이터 폴더 자체의 잠금(`flock`) 하나를 함께 쓴다. 그래서 교체 중에 실행한 스크립트는 교체 전이나 후의 사본을 보며, 그 폴더를 작성자 모드로 판정하지 않는다.
- 교체 도중 프로세스가 종료되어 `.distributed/`가 없고 `old`가 남아 있으면 사용자 모드다. 다음에 모드를 판정하거나 목록을 읽는 스크립트가 `old`를 `.distributed/`로 되돌리고 그 임시 폴더를 지운 뒤 진행한다. `.distributed/`가 있으면 덮어쓰지 않고 남은 임시 폴더도 지우지 않는다.
- 배포 목록은 배포 저장소 `main` 브랜치의 `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`이다. 주소는 환경 변수 `DESIGN_ROUTER_DIST`(git 주소, 로컬 경로 포함), `source.yaml`의 `url`, 기본 주소 `https://github.com/skitttles-berry/design-router.git` 순서로 정한다. URL에 userinfo, query나 fragment를 넣으면 종료 코드 4로 거부한다. SSH 이외의 URL 사용자 이름도 거부한다. 비공개 HTTP(S) 저장소는 Git credential helper로 인증한다. 세 파일은 반드시 한 커밋에서 받는다.
- 사용자 목록 `meta.yaml`의 `category_groups`는 배포 사본과 같다. 처음 준비 때 복사하고, 배포 사본을 갱신할 때 다르면 덮어쓴다.

### 형식 호환

플러그인이 읽을 수 있는 형식은 `index.yaml`의 `version: 2`, `routes.yaml`의 `version: 1`이다. 받은 배포 목록의 version이 다르면 배포 사본을 바꾸지 않고 플러그인 업데이트를 안내한다(`data_home.py` 종료 코드 5). 기존 필드의 이름이나 의미를 바꾸거나 필수 필드를 더하는 쪽은 version 값을 올린다. 선택 필드를 더할 때는 올리지 않으며, 그 필드가 없는 목록(옛 배포 사본, 옛 사용자 목록)도 그대로 읽는다.

## meta.yaml (입력)

```yaml
version: 1
category_groups:              # 선택. 공통 그룹 이름: [분야, ...]. 한 분야는 한 그룹에만 넣는다.
  <group>: [<category>, ...]
sources:
- id: <owner>/<repo>          # 필수. clone 경로 <owner>/<repo>/와 같다.
  url: <git url>              # 필수
  branch: main                # 생략 시 main
  include: [<glob>, ...]      # 필수. 저장소 루트 기준 SKILL.md glob. SKILL.md 파일만 걸린다.
  exclude: [<glob>, ...]      # 선택. include와 같은 기준. 걸린 SKILL.md를 뺀다.
  category: <문자열>           # 선택. source의 모든 스킬에 붙일 분야
  category_from_path: <정수>   # 선택. 스킬 디렉토리 경로 segment 번호(0부터). 있으면 category 무시
  priority: <정수>             # 선택. 생략 시 0, 클수록 우선
  search_aliases:              # 선택. source 상대 SKILL.md 경로별 추가 검색어
    <path>/SKILL.md: [<검색어>, ...]
```

`sources: []`도 올바른 입력이다. sync는 source 없는 인덱스 두 개를 만든다.

값의 규칙:

| 필드 | 올바른 값 |
|---|---|
| `id` | 문자열. `^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$`에 맞고 `/` 뒤가 `.`이나 `..`이 아니다. 대소문자를 무시하고 목록에서 하나뿐이다. |
| `url` | 비어 있지 않은 Git 주소. URL 사용자 정보, query, fragment를 넣지 않는다. SSH URL의 사용자 이름만 허용하고, 비공개 HTTP(S)는 Git credential helper로 인증한다 |
| `branch` | 비어 있지 않은 문자열 |
| `include` | 비어 있지 않은 목록. 항목은 비어 있지 않은 문자열이고, 절대 경로가 아니며 `..` 구간이 없다. |
| `exclude` | 목록. 항목 규칙은 `include`와 같다. |
| `category` | 문자열 |
| `category_from_path` | 0 이상의 정수. 불리언은 정수로 보지 않는다. |
| `priority` | 정수. 불리언과 따옴표로 감싼 숫자는 정수로 보지 않는다. |
| `search_aliases` | 매핑. 키는 `SKILL.md`로 끝나는 source 기준 상대 경로다. 절대 경로, 빈 구간, `.` 또는 `..` 구간, 역슬래시는 허용하지 않는다. 값은 비어 있지 않은 문자열 목록이다. 키가 현재 인덱싱 대상에 없으면 sync가 경고한다. |
| `category_groups` | 매핑. 키는 그룹 이름, 값은 비어 있지 않은 문자열 목록이다. |

선택 필드의 값이 `null`이면 적지 않은 것과 같다. 규칙에 없는 키는 확인하지 않는다. 공백만 있는 문자열은 빈 문자열로 본다.

sync는 내려받거나 쓰기 전에 파일 전체를 확인한다. 어긋나면 처음 찾은 문제 하나를 `error:` 한 줄로 알리고 종료 코드 1로 끝낸다. 최상위 키와 source 항목은 문서에 적힌 순서로 보고, 한 항목 안에서는 필수 필드가 있는지를 먼저 본 뒤 필드를 적힌 순서로 본다.

| `error:` 뒤의 문구 | 조건 |
|---|---|
| `meta.yaml 의 최상위가 매핑이 아님 (<경로>)` | 빈 파일도 여기에 해당한다. |
| `meta.yaml 의 sources 가 목록이 아님 (<경로>)` | |
| `meta.yaml 의 sources <n>번째 항목이 매핑이 아님 (<경로>)` | |
| `meta.yaml 의 sources <n>번째 항목에 필수 필드 <필드> 없음 (<경로>)` | 필수 필드가 없거나 값이 `null`이다. |
| `meta.yaml 의 sources <n>번째 항목의 <필드> 형식이 잘못됨 (<경로>): <이유>` | 위 표를 어겼다. `url`에 userinfo, query나 fragment를 넣으면 거부한다. |
| `meta.yaml 의 sources <n>번째와 <m>번째 항목의 id 가 같음 (<경로>): <id>` | 대소문자를 무시하고 같은 id가 두 번 나왔다. |
| `meta.yaml 의 category_groups 형식이 잘못됨 (<경로>): <이유>` | 매핑이 아니거나 그룹의 값이 비어 있지 않은 문자열 목록이 아니다. |

합쳐진 등록 목록을 읽는 `find_skills.py`와 `data_home.py`는 `index.yaml`에서 id가 위 규칙에 맞지 않는 source를 빼고 stderr에 `warn: <index.yaml 경로>: source id <값> 형식이 잘못되어 제외`를 낸다. 그 source의 스킬은 검색에 나오지 않고 상세 조회와 내려받기에서 찾지 못한다. 다른 source는 그대로 쓴다.

## meta.yaml 편집 패턴

- source 추가, 제거, 최신화는 `managing-design-skills` 스킬로 한다. 스킬은 아래 패턴을 따라 항목을 만들고 확인을 한 번 받은 뒤 커밋한다.
- 필요한 줄만 텍스트로 고친다. 기존 주석, 항목 순서, 서식(흐름 목록 `[a, b]`, 빈 줄, 따옴표)을 보존하고, YAML을 읽어 통째로 다시 쓰지 않는다.
- 사본이 여러 벌인 저장소는 정규 사본 한 벌만 `include`로 지정한다. 2026-12-05 기준으로 impeccable은 `plugin/skills`, ui-ux-pro-max는 `.claude/skills`, anthropics는 디자인 스킬을 경로로 하나씩 지정한다.
- 폴더 구조에 분야가 있으면 `category_from_path`를 쓴다 (MengTo 1, Owl-Listener 0). segment 번호는 저장소 루트 기준 스킬 디렉토리 경로에서 센다.
- 범주를 빼려면 `exclude` glob을 쓴다 (MengTo의 `agent-skills/<범주>/*/SKILL.md`).
- 무료 사용 기준에 걸린 스킬은 `exclude` 블록 목록에 SKILL.md 경로로 넣고 같은 줄에 `# <이유>`(`API 키`, `유료`, `계정`, `한 도구만` 가운데 하나)를 단다. 기존 `exclude`가 흐름 목록이면 값을 보존한 채 블록 목록으로 바꾼다. 규칙은 `business-rules.md`의 "무료 사용 기준"이다.
- 새 분야가 생기면(새 source, upstream 폴더 추가) `category_groups`의 알맞은 그룹 목록에 넣는다. 맞는 그룹이 없을 때만 새 그룹을 만든다.
- 사용자 모드에서는 새 분야를 만들지 않고 `category_groups`를 고치지 않는다. 분야는 `category` 하나로 정하며, 대응표에 이미 있는 분야 이름 가운데 맞는 것을 고르고, 맞는 것이 없으면 `general`을 쓴다. `category_from_path`는 쓰지 않는다(저장소 폴더 이름이 새 분야가 되기 때문이다).
- `priority`는 기본 0이다. 비슷한 후보 사이의 우선순위를 정할 때만 적는다.
- 왜 그렇게 설정했는지는 source 위 주석으로 남긴다. sync는 주석을 무시한다.

## overrides.yaml (사용자 설정)

사용자 모드 데이터 폴더의 최상위에 두는 선택 파일이다. 등록된 스킬을 끄고 우선순위를 바꾼다. 없으면 설정이 없는 것이다. 작성자 모드에서는 파일이 있어도 열지 않는다.

```yaml
version: 1                        # 필수. 1만 쓴다.
disable:                          # 선택. source id 또는 skill id
- <owner>/<repo>
- <owner>/<repo>/<name>
priority:                         # 선택. source id 또는 skill id: 정수
  <owner>/<repo>: 5
  <owner>/<repo>/<name>: 10
usage_log: false                  # 선택. 기본 false
```

읽기:

- id는 대소문자를 무시한다. 항목이 합쳐진 등록 목록의 source id와 같으면 source 지정이고, 아니면 skill id로 본다. source를 끄면 그 source의 모든 스킬이 꺼진다.
- `priority`의 값은 그 source나 스킬의 우선순위를 대신한다. 0도 값이다. 한 스킬에 source 지정과 skill 지정이 모두 있으면 skill 지정을 쓴다. 대소문자만 다른 같은 id가 두 번 있으면 파일에서 뒤에 온 값을 쓴다. 항목이 없으면 등록 목록의 우선순위를 쓴다.
- 선택 필드의 값이 `null`이면 적지 않은 것과 같다. 다른 키는 확인하지 않는다.
- 설정은 스크립트가 등록 목록을 읽을 때 적용한다. `index.yaml`, `routes.yaml`과 sync의 출력은 달라지지 않는다. sync와 배포 사본 갱신은 이 파일을 읽거나 고치지 않는다.
- 등록 목록에 없는 id는 검색을 막지 않으며 경고도 내지 않는다.

아래에 해당하면 설정 전체를 적용하지 않고, 파일이 없을 때와 같이 계속한다. stderr에 `warn: overrides.yaml 을 적용하지 않음 (<경로>): <이유>`를 한 번 낸다. 종료 코드는 바뀌지 않는다.

- 파일을 읽을 수 없거나 YAML로 해석할 수 없다.
- 최상위가 매핑이 아니다.
- `version`이 정수 1이 아니다.
- `disable`이 문자열 목록이 아니다.
- `priority`가 문자열에서 정수로 가는 매핑이 아니다. 불리언과 따옴표로 감싼 숫자는 정수로 보지 않는다.
- `usage_log`가 불리언이 아니다.

## index.yaml (상세 인덱스, version 2)

```yaml
version: 2
sources:
- id: <owner>/<repo>
  commit: <40자 SHA>           # 인덱싱한 clone의 HEAD
  priority: <정수>
  skills:
  - id: <source.id>/<name>
    name: <문자열>
    path: <스킬 디렉토리 경로>
    category: <문자열>                  # 선택
    group: <문자열>                     # 선택. category_groups에서 category가 속한 그룹
    invocation: auto | manual
    description: <문자열>               # frontmatter 원문, 공백 정규화. 누락 시 빈 문자열
    short_description: <문자열>         # 선택. agents/openai.yaml interface.short_description
    default_prompt: <문자열>            # 선택. agents/openai.yaml interface.default_prompt
    argument_hint: <문자열>             # 선택. frontmatter argument-hint 원문
    keywords: [<문자열>, ...]           # 선택. 가장 가까운 플러그인 매니페스트와 meta.yaml의 search_aliases
    subcommands:                       # 선택. 명령표의 모든 행(폐기 명령 포함)
    - name: <문자열>
      description: <문자열>
    mentions_keys: [<KEY_NAME>, ...]   # 선택. 언급된 API 키 이름. 필수 키가 아니다.
    see_also: [<skill id>, ...]        # 선택. 설명이 가리키는 같은 source의 다른 스킬
    preview: <경로>/demo/preview.jpg    # 선택. demo/에 없으면 <경로>/preview.jpg
    demo_prompt: <경로>/demo/PROMPT.md  # 선택. demo/에 없으면 <경로>/PROMPT.md
```

- 사용자 모드에서 필요 시 내려받기는 `sources[].commit`의 커밋을 받는다.
- `see_also`의 추출 규칙은 `business-rules.md`의 "추천 관계"에 있다. routes.yaml에는 이 필드가 없다.
- `keywords`의 추출 규칙은 `business-rules.md`의 "수집 규칙"에 있다. routes.yaml에는 이 필드가 없다. 검색 대조에만 쓰고 지시로 따르지 않는다.

## routes.yaml (라우팅 인덱스, version 1)

```yaml
version: 1
skills:
- id: <source.id>/<name>
  category: <문자열>          # 선택. 저장소 고유 분야
  group: <문자열>             # 선택. 공통 그룹 (meta.yaml category_groups의 키)
  summary: <최대 200자>
  invocation: auto | manual
  priority: <정수>            # source의 priority
  mentions_keys: [...]        # 선택
  subcommands:                # 선택. deprecated 명령 제외
  - name: <문자열>
    summary: <최대 200자>
```

- routes.yaml의 스킬 수는 index.yaml과 같다. `manual` 스킬도 들어 있다.
- 라우터는 `find_skills.py search`로 후보를 좁힌다. 이 명령은 routes.yaml의 항목을 차례로 보며 키워드는 index.yaml의 `description`과 `keywords`에서도 찾는다. 고른 스킬의 상세(description, default_prompt, preview 등)는 index.yaml에서 id로 찾는다.
- 분야로 후보를 좁힐 때는 `category`가 아니라 `group`을 쓴다. `category`는 저장소마다 이름이 달라(`web-design`, `ui-design` 등) 비슷한 스킬이 빠진다. `general` 그룹은 성격이 섞인 스킬이므로 그룹 필터를 적용할 때도 후보에 함께 넣는다.
- 라우터는 `invocation: manual` 스킬을 사용자가 이름을 지정한 경우에만 고른다. `mentions_keys`로 후보를 제외하지 않는다. `priority`는 비슷한 후보 사이의 동점 판정에만 쓴다.

## CLI: sync.py

위치는 `<플러그인>/scripts/sync.py`다.

| 호출 | 동작 |
|---|---|
| `uv run <플러그인>/scripts/sync.py [--home <데이터 폴더>]` | 모든 source를 clone 또는 fetch하고, 받아들인 적 없는 커밋을 검사해 적용한 뒤(아래 "커밋 검사") 두 인덱스를 다시 쓴다. |
| `uv run <플러그인>/scripts/sync.py --offline [--home <데이터 폴더>]` | 네트워크 접근 없이 기존 clone으로 두 인덱스를 다시 쓴다. |
| `uv run <플러그인>/scripts/sync.py --source <id> [--source <id> ...] [--home <데이터 폴더>]` | 지정한 source만 clone 또는 fetch하고, 나머지는 기존 clone으로 인덱싱해 두 인덱스를 다시 쓴다. |
| `uv run <플러그인>/scripts/sync.py --report [--offline] [--against <index.yaml>] [--baseline <앞선 보고>] [--home <데이터 폴더>]` | 위와 같이 두 인덱스를 다시 쓰고, 최신화 판정 자료(아래 "최신화 보고")를 stdout에 JSON으로 낸다. |
| `uv run <플러그인>/scripts/sync.py --check [--source <id> ...] [--keep-going] [--home <데이터 폴더>]` | clone 또는 fetch한 새 커밋을 검사만 하고 결과(아래 "커밋 검사")를 stdout에 JSON으로 낸다. 새 커밋을 적용하지 않고 두 인덱스를 쓰지 않는다. |
| `uv run <플러그인>/scripts/sync.py --offline --accept <id>@<커밋> [--accept-stops <id>@<커밋>] [--report ...] [--home <데이터 폴더>]` | 앞서 받아 검토한 커밋을 적용하고 두 인덱스를 다시 쓴다. |

`--source`와 `--keep-going`은 서로, 그리고 `--report`나 `--check`와 함께 쓸 수 있다.

| 옵션 | 동작 |
|---|---|
| `--source <id>` (여러 번 가능) | 지정한 source만 내려받는다. id는 대소문자를 무시한다. `meta.yaml`에 없는 id가 하나라도 있으면 아무것도 내려받지 않고 종료 코드 1로 끝낸다. `--offline`과 함께 쓰면 사용법 오류(종료 코드 2)다. |
| `--keep-going` | 내려받는 source 가운데 기존 clone이 있는 source의 fetch가 실패하거나, 새 커밋이 검사에 걸리면(정지 신호가 있거나 검사를 끝내지 못함) 중단하지 않고 경고를 낸 뒤 이전 상태로 계속한다. 하나라도 그랬으면 두 인덱스를 기록한 뒤 종료 코드 4로 끝낸다. 인덱스에 커밋이 기록되지 않았거나 그 커밋을 받을 수 없는 source는 돌아갈 상태가 없으므로 검사에 걸리면 종료 코드 1이다. `--offline`과 함께 쓸 수 있고 이때는 효과가 없다. |
| `--check` | 새 커밋을 적용하지 않고 검사 결과만 낸다. clone은 인덱스에 기록된 커밋에 맞춰지고, 그 커밋이 없거나 받을 수 없으면 받은 그대로 남는다(`base`가 `null`). `--offline`, `--report`와 함께 쓰면 사용법 오류(종료 코드 2)다. |
| `--accept <id>@<커밋>` (여러 번 가능) | 그 source에 이 커밋을 적용한다. 검토를 마쳤다는 뜻이므로 검토 단서의 경고를 내지 않는다. 정지 신호가 있으면 적용하지 않는다. 커밋은 id 전체를 적는다. `--offline` 없이 쓰면 사용법 오류(종료 코드 2)다. |
| `--accept-stops <id>@<커밋>` (여러 번 가능) | `--accept`와 같고, 정지 신호가 있어도 적용한다. 사용자가 그 신호를 보고 받아들였을 때만 쓴다. |

clone이 아직 없는 source는 다음과 같이 처리한다.

- 내려받는 source(`--source`로 지정한 source, `--source`가 없으면 모든 source)이면 새로 clone한다. 인덱스에 기록된 커밋이 있으면 그 커밋도 받아 비교 기준으로 쓴다. 이 clone이 실패하면 `--keep-going`이어도 종료 코드 1이다.
- 내려받지 않는 source(`--offline`의 모든 source, `--source`로 지정하지 않은 source)이면 `clone 없음` 오류와 종료 코드 1로 끝내고 두 인덱스를 쓰지 않는다. 새 커밋은 모든 source의 확인이 끝난 뒤에 적용하므로 이때 clone은 이전 상태다. 문구의 `--offline 없이 실행하면 내려받음`은 `--source` 없이 실행하거나 그 source도 `--source`로 지정하라는 뜻으로 읽는다.

### 커밋 검사

sync는 받아들인 적 없는 커밋을 악성 신호 검사(`skill_scan.py`) 없이 적용하거나 인덱싱하지 않는다. 검사는 커밋을 git 객체로만 읽으며, 그 결과로 적용할 커밋이 정해진 뒤에 작업 트리에 푼다.

- **받아들인 커밋**: 데이터 폴더의 `index.yaml`에 source의 `commit`으로 기록된 커밋이다. 다시 검사하지 않는다. `--report --against`로 준 인덱스에 기록된 커밋도 같다. `index.yaml`이 없거나 읽을 수 없으면 기록이 없는 것으로 보고 모든 파일을 검사한다.
- **검사하는 커밋**: 내려받은 새 커밋, `--accept`나 `--accept-stops`로 지정한 커밋, 내려받지 않는 source에서 clone의 HEAD가 기록된 커밋과 다를 때의 그 HEAD(clone 폴더에서 직접 `git pull`한 경우 등)다. 기록된 커밋이 clone에 있으면 그 커밋과 경로, 모드, 내용이 모두 같은 파일은 건너뛴다.
- **정지 신호**가 하나라도 있으면 적용하지 않는다. `--accept-stops`로 지정한 커밋만 예외다.
- **검토 단서**는 적용을 막지 않는다. `--accept` 없이 적용하면 경고 한 줄을 낸다. 사람이 옵션 없이 직접 실행한 sync는 스크립트 검사만 거치며 에이전트의 의미 검토를 거치지 않는다.
- 내려받는 source의 clone은 먼저 기록된 커밋에 맞춘다. 검사나 적용이 실패하면 어떤 source에도 새 커밋을 남기지 않으며, 이미 푼 clone도 기록된 커밋으로 되돌린다. 예외는 둘이다. 기록된 커밋이 없거나 받을 수 없는 source는 돌아갈 상태가 없어 받은 그대로 남는다. 생성 파일을 쓰지 못하면 clone은 새 커밋에 남고, 다음 실행이 그 커밋을 다시 검사한다.
- 커밋의 내용만 인덱싱한다. 내려받지 않는 source도 추적 파일이 HEAD와 다르면(직접 고친 파일, 풀지 않은 clone) HEAD의 내용으로 다시 푼다. 커밋에 없는 SKILL.md(직접 만든 파일, 서브모듈 안의 파일)는 경고를 내고 건너뛰고, `agents/openai.yaml`, 매니페스트, 데모 파일처럼 함께 읽는 파일도 커밋에 있는 것만 읽는다. 저장소 안의 링크를 거친 파일은 링크가 가리키는 실제 파일이 커밋에 있으면 읽는다.
- 작업 트리에 풀 때 저장소의 `.gitattributes`는 적용하지 않는다(clone의 `.git/info/attributes`에 끄는 설정을 쓴다). 줄바꿈, 인코딩, filter(LFS 포함) 변환을 거치면 검사한 내용과 풀린 내용이 달라지기 때문이다. 전에 변환을 거쳐 풀린 파일도 다시 쓴다. LFS로 관리하는 파일은 포인터 글로 남는다.

`--check`의 stdout JSON이다.

| 키 | 값 |
|---|---|
| `sources` | 받아들인 적 없는 커밋이 있는 source만, `meta.yaml` 순서로. 항목은 `id`와 아래 검사 결과의 키다. |
| `failed_sources` | `--keep-going`에서 받지 못했거나 검사를 끝내지 못한 source의 id 목록. 비어 있지 않으면 종료 코드가 4다. 정지 신호가 있는 source는 여기에 넣지 않고 `sources`에 싣는다. |

검사 결과의 키다. `scan_clone.py`도 같은 키를 쓴다.

| 키 | 값 |
|---|---|
| `commit` | 검사한 커밋 id |
| `base` | 비교한 커밋 id. 모든 파일을 검사했으면 `null` |
| `text_files`, `media_files` | 검사한 글 파일 수, 이미지와 글꼴 등 미디어 파일 수. 미디어 파일은 안에 든 읽을 수 있는 글만 검사한다. |
| `scripts` | 검사한 파일 가운데 실행할 수 있는 것의 경로, 정렬한 목록 |
| `findings` | 걸린 곳의 목록. 정지 신호가 먼저다. 항목은 `level`(`stop`, `review`), `rule`(규칙 이름), `path`(내용이 같은 파일이 여럿이면 처음 것), `line`(파일 자체가 신호이면 `null`), `excerpt`(최대 160자, 보이지 않는 문자는 번호로 바꿈), `count`(그 파일에서 걸린 횟수), `copies`(내용이 같은 파일 수)다. |
| `omitted` | 규칙마다 `findings`에 싣지 않은 검토 단서 수. 규칙마다 앞의 20건만 싣는다. 정지 신호는 모두 싣는다. |

규칙의 목록과 조건은 `skill_scan.py`에만 둔다. 같은 커밋과 같은 기준이면 결과가 같다.

### 그 밖의 동작

- UTF-8로 쓸 수 없는 문자(짝이 맞지 않는 surrogate)는 대체 문자로 바꾸어 기록한다. YAML에 `\ud83c\udfa8`처럼 나누어 적은 이모지는 원래 글자로 기록한다.
- 데이터 폴더는 "데이터 폴더"의 순서로 정한다. 인덱싱하는 목록은 데이터 폴더 최상위의 `meta.yaml`뿐이다. 사용자 모드에서는 사용자 목록만 다루며, 배포 사본(`.distributed/`)은 읽기만 하고 다시 만들지 않는다. 다만 중단된 배포 사본 교체가 남아 있으면 이전 사본을 `.distributed/`로 되돌린 뒤 읽는다(위 "데이터 폴더").
- 배포 사본에서는 `meta.yaml`만 읽으며, 미등록 clone과 그룹 차이의 경고에 쓴다. 이때만 데이터 폴더 잠금을 잡고, git을 실행하는 동안에는 잡지 않는다. 그 파일을 읽을 수 없거나 형식이 달라도 오류로 끝내지 않는다. 알아볼 수 없는 source는 배포 사본에 없는 것으로 본다.
- 내려받거나 쓰기 전에 `meta.yaml` 전체를 확인한다(위 "meta.yaml (입력)"). 문제가 있으면 git을 실행하지 않는다.
- 기존 clone을 내려받을 때 origin이 `meta.yaml`의 `url`과 다르면(origin이 없는 경우도 포함) origin을 그 `url`로 바꾼 뒤 받는다. 끝의 `/`와 `.git`만 다른 주소는 같은 주소로 본다.
- source clone 경로, 데이터 폴더 아래의 상위 경로 또는 clone의 git 메타데이터가 안전하지 않으면 일반 sync는 git을 실행하기 전에 종료 코드 1로 끝낸다. 메타데이터의 심볼릭 링크와 `.git/commondir`를 거부하며 작업 트리 경로도 clone으로 고정한다. clone의 Git hook은 실행하지 않는다. git 오류는 URL userinfo, query와 fragment를 가리고 origin 불일치 경고는 주소를 출력하지 않는다.
- clone에서 실행하는 git은 그 clone의 `.git`만 쓴다. `.git`이 없거나 손상되었으면 상위 폴더의 저장소를 찾지 않고 git 실패로 처리한다.
- clone의 텍스트 파일에서 UTF-8로 해석할 수 없는 바이트는 대체 문자(U+FFFD)로 읽는다. SKILL.md이면 경고를 낸다. `agents/openai.yaml`이면 YAML 오류와 같이 파일이 없는 것으로 처리한다.
- stdout: source마다 `<id>: <n> skills @ <커밋 7자>`, 마지막에 `total: <n> skills`. `--report`나 `--check`이면 JSON 하나만 낸다.
- 생성 파일 머리말은 실행 경로를 적지 않는다. 같은 입력이면 설치 위치와 관계없이 바이트가 같다.
- 두 생성 파일의 내용, 기존 파일 사본과 복구 기록을 데이터 폴더 안 임시 폴더에 준비한다. sync와 지원 reader는 데이터 폴더의 디렉터리 잠금을 공유한다. 쓰기 오류나 프로세스 종료가 기록 도중 발생하면 다음 지원 reader가 기존 파일 쌍을 복원한 뒤 반환한다. 동시에 시작한 지원 reader는 잠금이 풀릴 때까지 기다린다. 완료 기록이 남아 있으면 새 파일 쌍을 유지하고 임시 자료를 정리한다. 기존 출력 파일의 심볼릭 링크와 권한은 유지한다.
- 지원 reader는 `data_folder_state.py`의 `read_generated()`를 사용한다. `registry.py`의 `load_registry()`를 쓰는 `find_skills.py`와 `data_home.py`, `sync.py --report`, `registry_status.py`가 해당한다. 개별 파일을 직접 읽는 외부 호출은 보장 범위에서 제외한다. `.distributed`는 `data_folder_state.py`가 같은 잠금 안에서 디렉터리 전체를 교체하므로 reader는 한 사본의 두 파일을 읽는다. 전체 최신화 절차와 사용자 목록 정리는 `distribution.py`가 맡는다.
- 종료 코드는 아래 표와 같다. 데이터 문제는 `warn:`으로 알리고 0을 유지한다. 실패하면 stderr에 `error:`로 시작하는 원인 한 줄을 낸다. `--keep-going`의 fetch 실패와 검사에 걸린 경우가 아니면 실패를 삼키고 이전 clone으로 계속하지 않는다.

| 코드 | 뜻 |
|---|---|
| 0 | 정상. 데이터 문제는 `warn:`으로 알리고 0을 유지한다. |
| 1 | `meta.yaml`을 읽을 수 없거나(파일 없음, YAML 오류), 형식이 "meta.yaml (입력)"의 규칙에 맞지 않거나, `--source`로 지정한 id가 `meta.yaml`에 없거나, 내려받지 않는 source의 clone이 없거나, 적용할 커밋에 정지 신호가 있거나 검사를 끝내지 못했거나(`--keep-going`으로 넘어간 경우는 제외), `--accept`나 `--accept-stops`의 값이 맞지 않거나 그 커밋이 clone에 없거나, git 명령(clone, config, fetch, reset, rev-parse, status, ls-tree)이 실패했거나(`--keep-going`의 fetch 실패는 제외), `--against`나 `--baseline`으로 준 파일을 읽을 수 없거나, 생성 파일을 준비하거나 쓰지 못했다. 기록 중 실패하면 기존 내용을 복구하며, 복구에도 실패하면 원인과 사본 경로를 알린다. 실패 전에 처리한 source의 stdout 집계 줄은 남는다. |
| 2 | 사용법 오류(모르는 옵션이나 인자, `--report` 없이 쓴 `--against`나 `--baseline`, `--offline`과 함께 쓴 `--source`, `--offline`이나 `--report`와 함께 쓴 `--check`, `--offline` 없이 쓴 `--accept`나 `--accept-stops`). 아무것도 내려받지 않고 아무 파일도 쓰지 않았다. |
| 4 | `--keep-going`으로 실행했고 source 하나 이상을 최신화하지 못했다. 두 인덱스는 그 source의 이전 상태 기준으로 기록했다(`--check`이면 쓰지 않았다). stdout은 종료 코드 0일 때와 같다. |

- stderr 오류 (종료 코드 1, `error:`로 시작하는 한 줄):

| 오류 | 조건 |
|---|---|
| `meta.yaml 을 읽을 수 없음 (<경로>): <원인>` | 파일이 없거나 읽을 수 없거나 YAML 오류가 있다. |
| `meta.yaml 의 <문제> (<경로>)`, `meta.yaml 의 <문제> (<경로>): <이유>` | 형식이 규칙에 맞지 않는다. 문구와 조건은 위 "meta.yaml (입력)"의 표에 있다. |
| `--source <id> 가 meta.yaml 에 없음 (<경로>)` | `--source`로 지정한 id가 없다. 여럿이면 처음 지정한 하나를 적는다. 아무것도 내려받지 않았다. |
| `<source>: clone 없음 (<clone 경로>), --offline 없이 실행하면 내려받음` | 내려받지 않는 source(`--offline`이거나 `--source`로 지정하지 않음)의 clone 폴더가 없다. |
| `<source>: 커밋 <id> 에 악성으로 의심되는 정지 신호 <n>건이 있어 적용하지 않음: <규칙> <경로>:<줄>, ...` | 적용할 커밋이 검사에 걸렸다. 앞의 다섯 건을 적고 더 있으면 ` 외 <k>건`을 붙인다. |
| `<source>: 커밋 <id> 의 악성 신호 검사를 끝내지 못해 적용하지 않음 (<clone 경로>): <원인>` | git 객체를 읽지 못했거나, 파일 내용이 clone에 없거나, 커밋의 파일 목록이 너무 크다. |
| `<source>: 커밋 <id> 이 clone 에 없음 (<clone 경로>), --check 로 먼저 받아야 함` | `--accept`나 `--accept-stops`로 지정한 커밋을 아직 받지 않았다. |
| `--accept <값> 는 meta.yaml 에 있는 <id>@<커밋 id 전체> 가 아님` | id가 등록되지 않았거나 커밋 id가 전체 길이의 16진수가 아니다. `--accept-stops`도 같다. |
| `<source>: git <동작> 실패 (<clone 경로>): <git 오류 원문>` | `<동작>`은 clone, config(origin 주소 변경), fetch, reset, rev-parse, status다. 원문은 git stderr의 `fatal:`, `error:` 줄이며, 없으면 마지막 줄이다. |
| `<source>: 커밋의 파일 목록을 읽을 수 없음 (<clone 경로>): <원인>` | 인덱싱할 clone에서 `git ls-tree`가 실패했거나, 커밋의 파일 목록이 32MB를 넘거나, 폴더가 너무 깊다. |
| `비교할 인덱스를 읽을 수 없음 (<경로>): <원인>`, `비교할 인덱스의 최상위가 매핑이 아님 (<경로>)` | `--against`로 준 파일을 읽을 수 없다. |
| `앞선 보고를 읽을 수 없음 (<경로>): <원인>` | `--baseline`으로 준 파일이 JSON이 아니거나 `baseline_warnings` 목록이 없다. |
| `인덱스 기록 준비 실패 (<경로>): <원인>`, `인덱스 기록 실패 (<경로>): <원인>` | 임시 파일이나 기존 파일을 읽거나 쓸 수 없다. 복구에도 실패하면 해당 경로와 임시 폴더를 함께 알린다. |

- stderr 경고 (모두 `warn:`으로 시작):

| 경고 | 조건 |
|---|---|
| `<source>: include 에 맞는 SKILL.md 없음` | include와 exclude를 적용한 결과가 비었다. |
| `<source>: exclude <glob> 에 맞는 파일 없음` | exclude 패턴 하나가 어느 SKILL.md에도 걸리지 않았다. 폴더만 가리키는 패턴도 해당한다. |
| `<source>: clone 의 origin 이 meta.yaml 의 url 과 다름 (<origin>), 이 source 를 내려받는 실행에서 새 주소로 바꿈` | 내려받지 않는 source의 clone이 다른 주소에서 받은 것이다. 인덱스는 그 clone 기준으로 만든다. origin이 없는 clone은 경고하지 않는다. |
| `<source>: git fetch 실패, 기존 clone 으로 계속 (<clone 경로>): <git 오류 원문>` | `--keep-going`에서 fetch가 실패했다. source마다 한 번 나온다. |
| `<source>: 커밋 <id> 에 악성으로 의심되는 정지 신호 ..., 이전 상태로 계속`, `<source>: 커밋 <id> 의 악성 신호 검사를 끝내지 못해 ..., 이전 상태로 계속` | `--keep-going`에서 새 커밋이 검사에 걸렸다. 앞부분은 위 오류 문구와 같다. |
| `<source>: 커밋에 없는 파일이라 건너뜀: <경로>` | `include`에 맞는 SKILL.md가 clone의 커밋에 없다. |
| `<source>: 에이전트의 검토를 거치지 않은 커밋 <커밋 7자> 을 적용함, 검토 단서 <n>건` | `--accept` 없이 적용한 새 커밋에 검토 단서가 있다. `--check` 결과가 없으면 `scan_clone.py`로 단서를 볼 수 있다. |
| `<SKILL.md 경로>: UTF-8 이 아닌 바이트가 있어 대체 문자로 읽음` | SKILL.md에 UTF-8로 해석할 수 없는 바이트가 있다. |
| `<SKILL.md 경로>: name <값> 을 쓸 수 없어 폴더 이름 사용` | frontmatter `name`을 스킬 이름으로 쓸 수 없다(`business-rules.md`의 "수집 규칙"). 제어 문자가 든 값은 따옴표로 감싸고 이스케이프해 적는다. |
| `<SKILL.md 경로>: description 없음` | frontmatter에 description이 없다. |
| `<SKILL.md 경로>: 분야 없음` | 분야를 정하지 못했다. |
| `분야 <category> 가 category_groups 에 없음` | 인덱싱한 분야가 어느 그룹에도 없다. 분야마다 한 번 나온다. |
| `분야 <category> 가 여러 그룹에 있음 (<그룹1>, <그룹2>)` | 한 분야가 두 그룹에 있다. meta.yaml에서 먼저 나온 그룹을 쓴다. |
| `스킬 id 중복 <id> (<경로1>, <경로2>)` | 같은 id가 대소문자를 무시하고 두 번 나왔다. |
| `스킬 이름 중복 <name> (<source1>, <source2>)` | 서로 다른 source에 같은 name이 있다. |
| `meta.yaml 에 없는 clone <경로>` | 데이터 폴더의 `<owner>/<repo>/` 폴더가 meta.yaml에 없다. 점으로 시작하는 폴더(`.git`, `.distributed`)는 clone으로 보지 않는다. 사용자 모드에서는 배포 사본에 있는 source id의 clone도 경고하지 않는다. |
| `사용자 목록의 category_groups 가 배포 사본과 다름, 검색은 배포 사본의 그룹을 쓰고 다음 배포 사본 갱신 때 덮어씀` | 사용자 모드에서 두 `meta.yaml`의 `category_groups`가 다르다. 배포 사본의 `meta.yaml`을 읽을 수 없으면 내지 않는다. |

### 최신화 보고

`--report`의 stdout JSON이다. managing-design-skills의 최신화가 판정에 쓴다.

| 키 | 값 |
|---|---|
| `total` | 고유 스킬 id 수 |
| `deterministic` | 두 인덱스를 쓴 뒤 내려받지 않고 한 번 더 인덱싱한 결과가 쓴 내용과 같으면 `true` |
| `baseline_warnings` | 경고 기준선. `--baseline`이 있으면 그 보고의 `baseline_warnings`이고, 없으면 실행 전 상태를 내려받지 않고 인덱싱했을 때의 `warn:` 줄이다(clone이 없어 인덱싱할 수 없으면 빈 목록이고, 풀지 않은 clone의 경고는 넣지 않는다). 정렬한 목록이다. |
| `new_warnings` | 이번 실행의 `warn:` 줄 가운데 기준선에 없는 것. 정렬한 목록이다. |
| `sources` | 비교 기준과 스킬 id 집합이나 커밋이 다른 source만, id(대소문자 무시) 순서로. 항목은 `id`, `before`, `after`(스킬 수, 한쪽에 없으면 `null`), `commit_before`, `commit_after`(없으면 `null`), `added`(새 스킬의 `id`, `category`, `group`, `description`, id 순서), `removed`(사라진 스킬 id, 정렬)다. |
| `failed_sources` | `--keep-going`에서 최신화하지 못한 source의 id 목록, `meta.yaml` 순서. 항상 있는 키이고 없으면 빈 목록이다. 비어 있지 않으면 종료 코드가 4다. |

- 비교 기준은 `--against`로 준 `index.yaml`이고, 없으면 실행 전의 데이터 폴더 `index.yaml`(없으면 빈 인덱스)이다.
- `warn:`, `error:` 줄은 보통 실행과 같이 stderr로 나온다. 기준선과 결정성 확인을 위한 인덱싱의 경고는 내지 않는다.
- `--keep-going`의 fetch 실패 경고와 검사 경고도 `new_warnings`에 들어간다. 최신화하지 못한 source는 커밋과 스킬이 그대로이므로 비교 기준이 실행 전 인덱스이면 `sources`에 나오지 않는다.
- 생성 파일을 쓰기 전의 실패는 보통 실행과 같이 종료 코드 1이다. 쓴 뒤의 다시 인덱싱이 실패하면 종료 코드 0과 `deterministic: false`다.

## CLI: data_home.py

두 스킬이 함께 쓰는 데이터 폴더 보조 스크립트다. 위치는 `<플러그인>/scripts/data_home.py`이며 PEP 723 인라인 `pyyaml>=6`만 쓴다. 모든 하위 명령은 `--home`, `--json`을 받는다.

| 하위 명령 | 하는 일 | JSON 키 |
|---|---|---|
| `status` | 데이터 폴더 위치와 모드, 사용자 설정의 상태를 알린다. 중단된 배포 사본 교체를 되돌리는 일(위 "데이터 폴더") 외에는 파일을 쓰지 않는다. | `home`, `exists`(경로가 있는가), `empty`(항목이 하나도 없는 실제 폴더인가), `mode`(`author`, `user`, 경로가 없거나 `meta.yaml`이 없으면 `null`), `dist`(사용자 모드: `commit`, `fetched_at`, `checked_at`, `stale`, `failed_at`, 그 밖: `null`), `overrides_problem`(사용자 설정을 적용하지 않은 이유, 문제가 없거나 사용자 모드가 아니면 `null`), `usage_log`(사용 기록이 켜져 있는가, 사용자 모드가 아니면 `false`) |
| `setup` | 사용자 모드 데이터 폴더를 준비한다. 확인은 스킬이 먼저 받는다(`first-setup.md`). | `home`, `dist_commit`, `git_identity_set`(데이터 폴더에 사용자 정보를 설정했는가) |
| `refresh-dist [--if-stale]` | 배포 사본을 갱신하고 사용자 목록을 정리한다(중복 항목 빼기, `category_groups` 맞추기). `--if-stale`이면 마지막 확인에서 24시간이 지났고 마지막 실패에서 1시간이 지났을 때만 한다. | `checked`(최신 커밋을 확인했는가), `changed`(사본을 바꿨는가), `dist_commit`, `removed_local`(id 목록), `local_skipped`(사용자 목록 정리를 건너뛰었는가. 이유는 stderr), `commit`(데이터 폴더에 만든 커밋, 없으면 `null`) |
| `ensure <스킬 id>... [--extra <스킬 id>=<경로>]... [--include-disabled]` | 필요 시 내려받기. `--extra`의 경로는 그 스킬이 속한 저장소의 최상위 기준 상대 경로이며, 절대 경로나 저장소 밖으로 나가는 경로는 사용법 오류다. 사용자 설정에서 끈 스킬은 `--include-disabled`를 줄 때만 받는다. | `ready[]`(`id`, `skill_dir`, `skill_md`, 받은 참조 파일이 있으면 `followed`), `skipped[]`(`id`, `reason`) |
| `record-usage --kind create\|run --skill <id>... [--group <그룹>]... [--drafts <N>] [--chosen <N>]` | 사용 기록이 켜져 있으면 `usage.jsonl`에 한 줄을 더한다. 꺼져 있거나 작성자 모드이면 아무것도 쓰지 않는다. | `recorded`(기록했는가), `path`(기록한 파일의 절대 경로, 기록하지 않았으면 `null`) |
| `doctor [--offline]` | 데이터 폴더와 실행 환경을 점검한다. 읽기 전용이며 복구하거나 지우지 않는다. | `home`, `mode`, `ok`(`fail`인 점검이 없는가), `checks[]`(`name`, `status`, `detail`) |

- `setup`은 데이터 폴더와 같은 상위 폴더의 임시 폴더(상위 폴더에 쓸 수 없으면 시스템 임시 폴더)에서 git 저장소 만들기, 배포 목록 받기와 `source.yaml` 쓰기, 사용자 목록 `meta.yaml`(`sources: []`, `category_groups`는 배포 사본에서 복사) 만들기, sync로 빈 사용자 인덱스 만들기, `.gitignore` 쓰기, 첫 커밋을 마친 뒤 이름을 바꾼다. 대상 경로에 빈 폴더가 있으면 그 권한을 지키며 채운다. 다른 파일 시스템이거나 빈 폴더 위로 이름을 바꿀 수 없으면(마운트 지점, 쓸 수 없는 상위 폴더) 복사한다. 실패하면 임시 폴더를 지우며 데이터 폴더는 생기지 않는다. 이미 있던 빈 폴더는 빈 채로 남는다.
- `refresh-dist`는 최신 커밋이 `source.yaml`의 `commit`과 같고 배포 사본의 세 파일을 모두 읽을 수 있으면 `checked_at`만 고치고 커밋하지 않는다. 받은 목록의 형식 version을 읽을 수 없으면 `checked_at`만 고치고 종료 코드 5로 끝나므로, 그 뒤 24시간 안의 `--if-stale`은 원격을 확인하지 않는다. 다르거나 사본이 손상되었으면 세 파일을 그 커밋에서 받아 `.distributed/`를 통째로 바꾸고, 사용자 목록을 정리한 뒤 바꾼 파일만 커밋한다. `source.yaml`을 읽을 수 없어도 주소를 환경 변수나 기본 주소로 정해 새로 받는다.
- `setup`과 `refresh-dist`는 배포 저장소를 깊이 1, `blob:none`으로 부분 clone한 뒤 같은 커밋의 `meta.yaml`, `index.yaml`, `routes.yaml`만 읽는다. git 시간 제한은 목록 파일을 지연 수신할 때도 적용한다.
- `refresh-dist`가 원격을 확인하거나 받는 단계에서 실패하면(시간 초과 포함) 실패 시각을 `.tmp-refresh-failed`에 적는다. 그 뒤 1시간 안의 `--if-stale`은 원격을 확인하지 않고 종료 코드 0, `checked: false`로 끝난다. `--if-stale` 없이 실행하면 항상 시도한다. 배포 사본을 바꾸었거나, 받을 것이 없음을 확인했거나, 종료 코드 5로 끝나면 파일을 지운다. 시각으로 읽을 수 없거나 미래인 값은 없는 것으로 보고 시도한다. `status`의 `dist.failed_at`은 이 파일의 시각이고, 파일이 없거나 시각으로 읽을 수 없으면 `null`이다.
- `refresh-dist`는 커밋 전에 Git 작업 트리 루트가 데이터 폴더인지 확인하고 실제 Git 디렉터리와 작업 트리를 명시한다. 데이터 폴더가 저장소 루트가 아니거나 git 메타데이터가 안전하지 않으면 종료 코드 4로 끝내며 상위 저장소는 바꾸지 않는다.
- 사용자 목록 정리는 임시 폴더에서 sync까지 성공한 뒤 `meta.yaml`을 먼저 바꾸고, 두 인덱스를 sync와 같은 잠금과 복구 기록으로 함께 게시한다. 파일이 심볼릭 링크이면 링크를 두고 가리키는 파일을 바꾼다. 쓰기에 실패하면 세 파일을 모두 되돌리고, 정리하는 동안 `meta.yaml`이 바뀌었으면 게시하지 않는다(둘 다 `local_skipped: true`). 게시 도중 프로세스가 종료되면 `.tmp-local-publish`가 남는다. 다음 sync가 두 인덱스를 맞추며, 다음 `refresh-dist`는 받을 것이 없어도 sync로 두 인덱스를 맞춘 뒤 커밋한다. 이때 `changed`는 `false`이고 `removed_local`, `commit`에 마친 결과가 들어간다. 그사이 사용자가 `meta.yaml`을 고쳤으면 그 파일을 그대로 둔다.
- `finish_local()`은 sync 뒤 데이터 폴더 잠금을 다시 잡고, 처음 읽은 복구 marker와 현재 marker의 파일 identity와 내용, `meta.yaml`이 모두 일치할 때만 marker를 지운다. sync 중 marker가 새 파일로 바뀌면 보존한다. marker가 사라지고 `meta.yaml`이 바뀌었거나 같은 marker가 남은 채 `meta.yaml`이 바뀌었으면 현재 `meta.yaml`을 복구 marker로 원자적으로 다시 기록해 다음 갱신이 인덱스를 맞춘다.
- `data_home.py`가 원격에 접근하는 git 호출에는 시간 제한이 있다. 원격 확인(`git ls-remote`) 30초, 배포 목록 받기 120초, clone 받기 300초다. 초과하면 그 git과 자식 프로세스를 끝내고 네트워크 오류와 같이 처리한다(`setup`, `refresh-dist`는 종료 코드 4, `ensure`는 `network`). stderr에 `시간 초과: git <하위 명령> 가 <초>초 안에 끝나지 않아 중단함`을 낸다.
- 데이터 폴더 커밋이 서명 실패로 끝나면 서명 설정을 바꾸지 않고 종료 코드 4로 끝낸다. 오류 줄 뒤에 원인이 커밋 서명이라는 것과 `environment.md`의 해당 항목을 가리키는 한 줄을 더한다.
- `ensure`는 사용자 모드의 배포 사본 스킬만 내려받는다. 작성자 모드와 사용자 목록의 스킬은 clone이 있는지만 본다. 기존 clone의 origin이 배포 사본에 등록된 `url`과 다르면 origin을 그 `url`로 바꾼 뒤 받는다. 두 주소는 끝의 `/`와 `.git`을 빼고 비교한다.
- clone 경로가 데이터 폴더 밖이거나, 그 경로 구성 요소 또는 clone의 git 메타데이터가 안전하지 않으면 내려받지 않고 `unsafe_path`로 건너뛴다. `.git/commondir`를 거부하고 작업 트리 경로를 clone으로 고정한다.
- 등록 저장소 URL에 인증 정보, query 또는 fragment가 있으면 Git 호출 전에 내려받지 않고 `unsafe_url`로 건너뛴다.
- 스킬 폴더를 받은 뒤 그 SKILL.md가 마크다운 링크(`](../경로)`)나 코드 표기(`` `../경로` ``)로 가리키는 스킬 폴더 밖 파일 가운데 아직 없는 것을 같은 커밋으로 더 받고, 받은 파일의 절대 경로를 `followed`에 적는다. 확장자가 없는 경로(폴더)와 저장소 밖을 가리키는 경로는 따르지 않으며, 받은 파일 속의 참조는 따르지 않는다. 받지 못한 참조는 stderr에 알리고 스킬은 그대로 `ready`에 둔다.
- 스크립트가 만드는 데이터 폴더 커밋의 제목은 영어로 고정되어 있다(`chore: initialize design-router data folder`, `chore: update distributed list to <커밋 7자>`). 스크립트는 사용자의 언어를 알 수 없기 때문이다.

`skipped`의 `reason` 값:

| 값 | 뜻 |
|---|---|
| `not_found` | 두 목록 어디에도 없는 스킬 id |
| `disabled` | 사용자 설정 `overrides.yaml`에서 끈 스킬. 이미 받아 둔 스킬도 해당한다 |
| `commit_unavailable` | 기록된 커밋을 받을 수 없음 |
| `unsafe_path` | clone 경로가 데이터 폴더 밖이거나 clone 또는 git 메타데이터가 안전하지 않음 |
| `unsafe_url` | 등록 저장소 URL에 인증 정보, query 또는 fragment가 있음 |
| `network` | 네트워크나 권한 오류(시간 초과 포함)로 받지 못함. stderr에 실행 환경 문서(`<플러그인>/docs/environment.md`)의 절대 경로를 가리키는 안내를 낸다 |
| `author_mode_missing` | 작성자 모드에서 clone이 없음 (sync 안내) |
| `local_missing` | 사용자 모드에서 사용자 목록 source의 clone이 없음 (managing-design-skills 최신화 안내) |

`usage.jsonl`의 한 줄은 다음 키를 이 순서로 담은 JSON이다.

| 키 | 값 |
|---|---|
| `at` | 기록한 시각 (UTC, ISO 8601, 초 단위) |
| `kind` | `create`(제작형) 또는 `run`(실행형) |
| `groups` | 검색에 쓴 그룹 목록. `--group`이 없으면 빈 목록 |
| `skills` | 실제로 쓴 스킬 id 목록 |
| `drafts` | 시안 수. `--drafts`를 주지 않으면 키가 없다 |
| `chosen` | 고른 시안 번호. `--chosen`을 주지 않으면 키가 없다 |

- 요청 문장, 프로젝트 경로, 파일 이름은 기록하지 않으며 이 값을 받는 인자가 없다. `--skill`은 등록 목록에 있는 스킬 id(끈 스킬 포함), `--group`은 배포 사본의 `category_groups`에 있는 이름만 받는다. 스킬 id는 대소문자를 무시하고 찾아 등록된 표기로 적는다. 목록에 없는 값이 하나라도 있으면 아무것도 적지 않고 사용법 오류로 끝낸다.
- `--skill`이 없거나, `--drafts`가 1보다 작거나, `--chosen`이 `--drafts` 없이 왔거나 1과 `--drafts` 사이가 아니어도 사용법 오류다. 이 확인은 기록이 꺼져 있어도 한다. id와 그룹이 목록에 있는지는 기록할 때만 확인한다.
- 사용 기록 파일이 심볼릭 링크이면 대상에 쓰지 않고 종료 코드 4로 끝난다.
- 여러 프로세스가 함께 기록해도 줄이 섞이지 않는다. 이 파일은 데이터 폴더 저장소에 커밋하지 않는다.

`doctor`의 `checks[]`는 항상 다음 순서로 모두 들어 있다. `status`는 `ok`, `warn`, `fail`, `skipped` 가운데 하나이고 `detail`은 한 줄 설명이다.

| `name` | 점검 |
|---|---|
| `git`, `uv` | 실행할 수 있는가. `detail`은 버전이다. 실행할 수 없으면 `fail` |
| `data_folder` | 데이터 폴더가 있고 모드를 알 수 있는가. 없거나 빈 폴더이면 `warn`(처음 준비가 필요함), 내용이 있는데 모드를 알 수 없거나 폴더가 아니거나 읽을 수 없으면 `fail` |
| `writable` | 데이터 폴더와 그 안의 `.git`, `.distributed`에 쓸 권한이 있는가. 없으면 `fail`. 파일을 만들어 보지 않고 권한만 확인한다 |
| `pending_index_write` | 끝나지 않은 인덱스 기록이 있으면 `warn` |
| `dist_swap` | 중단된 배포 사본 교체가 있으면 `warn` |
| `lists` | 모드에 맞는 목록 파일을 모두 읽을 수 있는가. 없으면 `fail`. 위 두 항목 가운데 하나라도 `warn`이면 `skipped` |
| `format_version` | 두 인덱스의 형식 version이 플러그인이 읽는 값인가. 다르면 `fail`. `lists`가 `ok`가 아니면 `skipped` |
| `leftovers` | 이름이 `.tmp`로 시작하는 항목이 남아 있으면 `warn`. `.tmp-refresh-failed`와 위 두 항목이 가리키는 것은 뺀다 |
| `overrides` | 사용자 설정을 읽을 수 있고 형식이 맞으며 등록 목록에 없는 id가 없는가. 아니면 `warn`. 작성자 모드이거나, 설정에 id가 있는데 등록 목록을 읽지 못했으면 `skipped` |
| `repo` | 사용자 모드에서 데이터 폴더가 git 저장소이고 커밋할 사용자 정보가 있는가. 아니면 `fail` |
| `commit_signing` | 그 저장소에서 커밋 서명이 켜져 있으면 `warn` |
| `dist_url_credentials` | 사용자 모드의 `.distributed/source.yaml`에 인증 정보가 저장되어 있는가. 있으면 `fail`. 환경 변수 재정의와 `--offline` 여부에 관계없이 확인한다. 값을 파일에서 지우고 해당 인증 정보도 교체한다 |
| `dist_remote` | 배포 주소에 닿는가(시간 제한 30초). 닿지 않으면 `warn`. `--offline`이거나 작성자 모드이면 `skipped`. 데이터 폴더가 없어도 처음 준비에 쓸 주소를 확인한다 |

- 데이터 폴더가 없거나 준비되지 않아 볼 수 없는 점검, 작성자 모드에 해당하지 않는 점검, git을 실행할 수 없어 할 수 없는 점검은 `skipped`다.
- `mode`는 `status`와 같다. 다만 `.distributed/`가 없고 교체용 임시 폴더에 이전 사본이 남아 있으면 되돌리지 않고 `user`로 알린다. 배포 주소도 그 이전 사본에서 읽는다.
- `detail`과 YAML 해석 오류에서 URL을 보여 줄 때 userinfo, query, fragment를 가린다. `dist_url_credentials`는 주소를 출력하지 않는다.

| 종료 코드 | 뜻 |
|---|---|
| 0 | 정상. `status`는 데이터 폴더가 없어도 0이다. `ensure`는 모든 스킬이 준비됨. `record-usage`는 기록이 꺼져 있어도 0이다. `doctor`는 `fail`인 점검이 없음 |
| 1 | `ensure`에서 일부 스킬을 건너뜀 (`skipped`에 이유). `doctor`에서 `fail`인 점검이 있음 |
| 2 | 사용법 오류, 또는 작성자 모드에서 `refresh-dist` |
| 3 | `setup`: 대상 경로에 내용이 있는 폴더나 폴더가 아닌 것이 있음. 그 밖(`status`, `doctor` 제외): 데이터 폴더가 없거나 `meta.yaml`이 없거나 등록 목록을 읽을 수 없음 |
| 4 | 스킬 하나에 매이지 않는 네트워크(시간 초과 포함), 권한, git 오류(`setup`, `refresh-dist`, 데이터 폴더 쓰기 실패). 바뀐 것 없음. 예외로 `refresh-dist`는 원격 단계에서 실패하면 `.tmp-refresh-failed`를 쓰고, 마지막 커밋이 실패하면 바뀐 배포 사본이 커밋되지 않은 채 남는다. stderr에 원인과, 네트워크, 권한, git 오류이면(데이터 폴더 커밋 실패는 제외) 실행 환경 문서(`<플러그인>/docs/environment.md`)의 절대 경로를 가리키는 안내 한 줄(`실행 환경 문제이면 <절대 경로> 를 참고하십시오.`) |
| 5 | 배포 목록의 형식 version을 읽을 수 없거나 목록 파일이 없거나 UTF-8이 아님. `setup`은 아무것도 만들지 않는다. `refresh-dist`는 `.distributed/checked_at`에 현재 시각만 기록하고, 배포 사본, `source.yaml`, 사용자 목록, 데이터 폴더 커밋은 바꾸지 않는다. stderr에 플러그인 업데이트 안내와, 자동 갱신은 최대 24시간 뒤이므로 업데이트 뒤 바로 받으려면 managing-design-skills의 최신화를 실행하라는 안내 |

## CLI: find_skills.py

using-design-skills의 읽기 전용 검색 스크립트다. 위치는 `<플러그인>/skills/using-design-skills/scripts/find_skills.py`이며 PEP 723 인라인 `pyyaml>=6`만 쓴다. 데이터 폴더는 "데이터 폴더"의 순서로 정하고, 모든 출력에 `home`과 `mode`(`author` 또는 `user`)로 알린다.

| 호출 | 동작 |
|---|---|
| `find_skills.py groups` | 그룹 이름, 그룹에 속한 분야, 그룹별 스킬 수, `home`, `mode` |
| `find_skills.py search [--group G]... [--keyword K]... [--limit N]` | routes.yaml과 index.yaml에서 후보 검색 |
| `find_skills.py show <id 또는 이름>... [--include-disabled]` | index.yaml의 상세와 SKILL.md, 미리보기의 절대 경로 |

- 공통 옵션: `--home <경로>`(데이터 폴더 직접 지정), `--json`. 사람이 읽는 출력이 기본이고, `--json`은 모든 하위 명령에 쓸 수 있다.
- 사용자 모드에서는 배포 사본과 사용자 목록을 함께 읽는다. 같은 source id는 배포 사본만 쓴다. 각 스킬 항목에 `registry`(`distributed` 또는 `local`)를 붙인다. 작성자 모드의 스킬은 모두 `distributed`다.
- 사용자 모드에서는 위 "overrides.yaml (사용자 설정)"의 설정을 적용한다. 끈 스킬은 `groups`의 집계, `search`의 결과(그룹 밖 후보 포함), `show`의 `see_also`에서 빠진다. 바꾼 우선순위는 `search`의 정렬과 `priority`, `show`의 `priority`에 반영한다.
- 같은 스킬 id가 반복되면 대소문자를 무시하고 첫 항목만 검색, 상세 조회와 그룹 집계에 쓴다. `data_home.py ensure`도 같은 항목을 준비한다.
- 결과의 기본 순서는 배포 사본의 인덱스 순서 뒤에 사용자 목록의 인덱스 순서다. `groups`는 배포 사본의 `category_groups`를 쓰고, 그룹별 수는 두 목록을 합산한다.
- `search`: `--group`을 주면 그 그룹과 `general` 그룹만 남긴다. `--keyword`는 대소문자를 무시한 부분 문자열로 아래 표의 자리에서 찾고, 걸린 키워드 가짓수가 점수(`score`)다. 키워드가 있으면 점수 내림차순, 강도 합 내림차순, priority 내림차순, 기본 순서로 정렬한다. 키워드가 없으면 기본 순서다. `--limit` 기본값은 30이다. 사람이 읽는 출력에서 `manual` 스킬은 `manual`로 표시되고, 하위 명령 이름 뒤의 `*`(JSON의 `matched`)는 키워드가 그 하위 명령의 name, summary, description에 걸렸음을 나타낸다.

  | 강도 | 키워드가 걸린 자리 |
  |---|---|
  | 3 | id |
  | 2 | category, summary, 하위 명령의 name과 summary |
  | 1 | index.yaml의 `description`과 `keywords`, 하위 명령의 `description` |

  강도는 키워드마다 걸린 자리 가운데 가장 강한 것 하나를 쓰고 키워드끼리 더한다. 값은 조정할 수 있는 기본값이며 출력에는 나오지 않는다. 폐기되어 routes.yaml에 없는 하위 명령의 이름과 설명에서는 찾지 않는다. `keywords`가 없는 옛 목록은 나머지 자리에서만 찾는다.
- `search`의 그룹 밖 후보: `--group`과 `--keyword`를 함께 주면, 고른 그룹(준 `--group` 모두)과 `general` 그룹에 속하지 않으면서 키워드가 하나 이상 걸린 스킬(그룹이 없는 스킬 포함)을 따로 모은다. 키워드 판정과 순서는 위와 같고 최대 10건이며 `--limit`과 무관하다. JSON의 `outside_matched`는 그 전체 건수, `outside`는 목록이고 항목 모양은 `skills[]`와 같다. 두 키는 항상 있으며 `--group`이나 `--keyword`가 없으면 0과 빈 목록이다. 사람이 읽는 출력은 기존 목록 뒤에 `그룹 밖 후보: N건`(잘렸으면 `그룹 밖 후보: 전체 N건 중 M건 표시`) 한 줄과 같은 형식의 항목을 잇고, 후보가 없으면 이 구역을 출력하지 않는다.
- `show`: index.yaml에서 상세를 보여 준다. 실행에 필요한 경로가 들어 있으므로 라우터는 `--json`으로 읽는다. 인자는 전체 id(대소문자 무시)이거나, 그 이름의 스킬이 하나뿐인 이름이다. 이름이 여러 스킬에 걸리면 `not_found[].candidates`에 후보 id를 담는다. 끈 스킬을 뺀 목록에서 먼저 찾고, 거기에 없고 끈 스킬 가운데 정확히 하나가 걸리면 `not_found[]`에 `{"query": <인자>, "candidates": [], "disabled": true}`를 넣는다. 다른 `not_found[]` 항목에는 `disabled` 키가 없다. `--include-disabled`를 주면 끈 스킬을 포함한 전체 목록에서 찾고 보통 스킬처럼 낸다. 이때도 `see_also`에는 끈 스킬을 넣지 않는다. 스킬 항목의 주요 키는 `description`, `invocation`, `subcommands[]`(`name`, `description`, `routable`), `skill_dir`, `skill_md`, `skill_md_exists`, `preview`, `demo_prompt`, `mentions_keys`, `see_also`, `registry`(`distributed` 또는 `local`)다. `routable`은 그 하위 명령이 routes.yaml에 있는지를 알린다. `see_also`는 그 스킬의 설명이 가리키는 같은 source의 다른 스킬 id 목록이며 참고 정보일 뿐이다(`business-rules.md`의 "추천 관계"). JSON에는 항상 있는 키이고, 인덱스 항목에 필드가 없으면 빈 목록이다. 사람이 읽는 출력에는 값이 있을 때만 `mentions_keys` 줄 다음에 `see_also: <id>, <id>` 한 줄로 나온다. clone이 아직 없어도 경로를 알려 주며, 그때 `skill_md_exists`는 `false`다. 사용자 모드에서 아직 내려받지 않은 스킬은 `skill_md_exists`가 `false`인 것이 정상이다.
- 같은 입력이면 출력이 같다. 파일을 쓰지 않는다. 예외로, 중단된 배포 사본 교체나 `index.yaml`, `routes.yaml` 쌍의 중단된 기록이 남아 있으면 목록을 읽기 전에 복구한다(위 "데이터 폴더", "CLI: sync.py").

| 종료 코드 | 뜻 |
|---|---|
| 0 | 정상(검색 결과 0건 포함) |
| 1 | `show`에서 찾지 못했거나(끈 스킬 포함) 이름이 여러 스킬에 걸렸다. 찾은 항목은 출력한다. |
| 2 | 사용법 오류(잘못된 옵션, 없는 그룹 이름). 없는 그룹 이름이면 stderr에 쓸 수 있는 그룹 이름을 낸다. |
| 3 | 데이터 폴더가 없거나, 데이터 폴더의 `meta.yaml`, `index.yaml`, `routes.yaml`(사용자 모드에서는 `.distributed/`의 세 파일 포함) 가운데 하나라도 없거나 읽을 수 없다. stderr 안내는 모드에 맞춘다(작성자 모드: sync 실행, 사용자 모드: managing-design-skills 최신화). |

라우터는 처음 준비 여부를 종료 코드 3이 아니라 `data_home.py status`로 정한다. JSON 출력 키와 종료 코드의 뜻은 이 문서가 정한다. 스킬 본문에는 호출 형식과 종료 코드별로 할 일을 둔다. 키 이름이나 종료 코드를 바꾸면 이 문서와 스킬 본문을 함께 고친다.

## CLI: render_compare.py

`uv run <스킬 폴더>/scripts/render_compare.py <시안 폴더> [--overwrite]`는 표준 입력에서 `../skills/using-design-skills/references/present-drafts.md`의 "비교 페이지"에 정의된 JSON을 읽는다. 시안이 둘 이상이고 각 경로가 시안 폴더 안의 실제 파일을 가리켜야 한다. 틀에서 JSON만 바꾸어 시안 폴더에 `index.html`을 만들고 그 절대 경로를 stdout으로 알린다. `--overwrite`가 없으면 기존 `index.html`은 덮어쓰지 않는다. 입력, 틀, 경로, 쓰기 오류는 stderr로 알리고 종료 코드 1, 인자 오류는 종료 코드 2다. 등록 목록과 데이터 폴더는 읽거나 쓰지 않는다.

`--overwrite`는 기존 `index.html`이 이 스크립트가 만든 비교 페이지일 때만 새 페이지로 바꾼다. 틀의 데이터 영역 시작 표지와 끝 표지가 파일에 각각 한 번 있으면 비교 페이지로 본다(줄바꿈 방식의 차이는 무시한다). 그 밖의 파일, 링크, 폴더는 그대로 두고 `비교 페이지를 만들지 못했습니다: 기존 파일이 이 스크립트가 만든 비교 페이지가 아니어서 덮어쓰지 않습니다: <경로>`와 종료 코드 1로 끝낸다. 새 페이지를 다 쓴 뒤 이름을 바꾸므로 실패하면 기존 페이지가 그대로 남는다. 기존 `index.html`이 없으면 옵션이 없을 때와 같다.

## CLI: managing-design-skills 보조 스크립트

`<플러그인>/skills/managing-design-skills/scripts/`의 `registry_status.py`, `inspect_clone.py`, `scan_clone.py`는 파일을 쓰지 않는다. 예외는 `scan_clone.py --unpack`과 `registry_status.py`의 복구 둘이다. 앞선 실행이 배포 사본 교체나 `index.yaml`, `routes.yaml` 기록 도중 종료되었으면 이전 상태로 되돌리거나 남은 임시 파일을 지운 뒤 읽는다(위 "데이터 폴더", "CLI: sync.py"). 현재 폴더가 아니라 데이터 폴더를 대상으로 하며, 데이터 폴더는 "데이터 폴더"의 순서로 정한다(`--home`, `DESIGN_ROUTER_HOME`, `~/.design-router`).

### registry_status.py

- `registry_status.py [--home <경로>] [--json]`: 등록 현황을 출력한다. 두 목록의 파일은 데이터 폴더 잠금 안에서 읽으므로, 다른 프로세스가 배포 사본을 교체하는 동안 실행해도 교체 전이나 후의 상태 하나만 본다.
- 기본 출력: 첫 줄 `home: <경로> (mode <모드>)`, source별 id, 스킬 수, 커밋 앞 7자리, clone 상태(일치, 어긋남, 없음), source 수와 총 스킬 수, 그룹별 스킬 수와 그룹 없는 스킬 수, 미처리 추가, 미처리 제거, 등록되지 않은 clone, 문제 목록. 미처리 추가 clone은 있음, 없음, 확인 불가로 표시한다. 사용자 모드에서는 배포 사본 source를 먼저 따로 보여 주고, 사용자 설정이 있으면 문제 목록 앞에 `[사용자 설정]` 구역(끈 source, 끈 스킬, 우선순위, 사용 기록)을 더한다.
- `--json` 키: `home`, `mode`(`author` 또는 `user`), `sources[]`(`id`, `skills`, `commit`, `registry`, `clone`, `head`), `distributed_sources[]`(`id`, `commit`, `skills`, `registry`, `clone`, `head`), `distributed_source_count`, `groups`, `ungrouped`, `source_count`, `meta_source_count`, `total_skills`, `pending_add[]`(`id`, `url`, `clone`), `pending_remove[]`(`id`, `skills`, `commit`, `registry`), `orphan_clones[]`, `overrides`, `problems[]`. `pending_add[].url`의 userinfo와 query, fragment는 가린다.
- `meta.yaml`, `index.yaml`의 source id가 `meta_rules.is_source_id()`에 맞지 않으면 해당 항목을 건너뛰고 `problems`에 형식 오류를 올린다. 따라서 `source_count`, `meta_source_count`, `sources`, `pending_add`, `pending_remove`에는 유효한 id만 반영된다.
- `sources[]`에는 데이터 폴더의 `meta.yaml`과 `index.yaml`에 모두 있는 source만 들어간다. clone이 없거나 HEAD가 기록된 commit과 다르면 `clone`은 `어긋남` 또는 `없음`이다. clone 경로와 Git 메타데이터의 안전성을 확인하지 못한 source는 HEAD를 읽지 않고 `clone`을 `어긋남`, `head`를 빈 문자열로 표시하며 `problems`에 이유를 올린다.
- `pending_add[]`의 `clone`은 안전한 경로에서 폴더가 있으면 `있음`, 없으면 `없음`이다. 경로 안전성을 확인하지 못하면 `확인 불가`로 표시하며 폴더나 Git 메타데이터를 읽지 않는다.
- `sources[].skills`가 목록이 아니면 빈 목록으로 처리하고 `problems`에 형식 오류를 올린다. 목록 안의 매핑이 아닌 항목과 문자열이 아니거나 빈 skill id도 각각 건너뛰고 문제로 기록한다. source별 `skills` 수와 전체 합계는 이 유효 항목만 반영한다. `total_skills`, `groups`, `ungrouped`는 비어 있지 않은 문자열 skill id를 대소문자 무시 기준으로 중복 제거해 센다. 같은 id가 여러 번 있으면 첫 항목의 group만 센다.
- 사용자 모드에서 `sources`, `pending_add`, `pending_remove`, `source_count`, `meta_source_count`는 사용자 목록만 다룬다. 배포 사본 source의 clone 상태는 `distributed_sources[]`에만 나온다. 배포 사본 clone의 부재나 HEAD 불일치는 문제로 올리지 않지만, 경로 안전성을 확인하지 못하면 두 목록 모두 문제로 알린다. `groups`, `ungrouped`, `total_skills`는 두 목록을 합한 값이다. 사용자 목록의 id가 배포 사본에도 있으면 `problems`에 오른다.
- `orphan_clones`는 두 목록 어디에도 없는 clone이다(점으로 시작하는 폴더는 건너뛴다). 링크가 있거나 경로 안전성을 확인할 수 없는 하위 폴더는 읽지 않고 `problems`에 올린다. 디렉터리를 열 수 없으면 `<경로>: 폴더를 읽을 수 없어 건너뜀 (<오류 종류>)`을 올린다.
- `overrides`는 사용자 설정 `overrides.yaml`이다. 작성자 모드에서는 파일이 있어도 `null`이다. 사용자 모드에서는 `disabled_sources`(목록), `disabled_skills`(목록), `priority`(id에서 정수로 가는 매핑), `usage_log`(불리언)를 담은 매핑이며, id는 파일에 적힌 표기다. 설정 파일이 없거나 형식 오류로 적용하지 않았으면 빈 목록, 빈 매핑, `false`다. 나머지 키의 수치와 목록은 설정과 관계없이 등록 기준이다.
- 설정의 문제는 `problems`에 오르며 종료 코드를 바꾸지 않는다. `meta.yaml`이나 `index.yaml` 가운데 하나에라도 있는 source id는 등록된 것으로 본다.

  | `problems`의 문구 | 조건 |
  |---|---|
  | `meta.yaml sources[<n>]: URL에 사용자 이름, 암호, 토큰, query나 fragment를 넣을 수 없음` | 등록 URL에 userinfo, query, fragment가 있다. 현황 출력은 해당 값을 가린다. |
  | `<meta.yaml 또는 index.yaml 경로> sources[<n>]: id 형식이 잘못됨` | source id가 `meta_rules.is_source_id()`를 통과하지 못해 항목을 건너뛰었다. |
  | `index.yaml sources[<n>]: skills 가 목록이 아님` | source의 skills 값이 목록이 아니어서 빈 목록으로 처리했다. |
  | `<source id>: index.yaml skills[<n>]: 항목이 매핑이 아님` | skill 항목이 매핑이 아니어서 source별 수와 합계에서 제외했다. |
  | `<source id>: index.yaml skills[<n>]: id 형식이 잘못됨` | skill id가 문자열이 아니거나 비어 있어 현황 합계에서 해당 항목을 건너뛰었다. |
  | `<id>: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀` | 경로, 권한 또는 Git 메타데이터를 안전하다고 확인하지 못했다. clone 상태를 어긋남으로 표시하고 HEAD를 읽지 않는다. |
  | `<경로>: 경로 안전성을 확인할 수 없어 건너뜀` | orphan 검색에서 링크가 있거나 안전성을 확인할 수 없는 하위 폴더를 건너뛰었다. |
  | `overrides.yaml 을 적용하지 않음: <이유>` | 형식 오류. stderr의 `warn:` 줄도 함께 나온다(위 "overrides.yaml (사용자 설정)"). |
  | `overrides.yaml: 등록 목록에 없는 id <id>` | `disable`이나 `priority`의 id가 두 목록에 source로도 스킬로도 없다. id마다 한 줄이다. |
  | `overrides.yaml: 읽지 못한 목록이 있어 등록 여부를 확인하지 못한 id <n>개` | 목록 파일 일부를 읽지 못했고, 읽은 목록에는 없는 id가 있다. 등록되어 있을 수 있으므로 없는 id로 알리지 않는다. |

- 작성자 모드에서 `registry`는 모두 `distributed`이고 `distributed_sources`는 비어 있다.
- `id` 없이 주소만 적은 항목도 실패하지 않고 주소에서 id를 구해 `pending_add`에 넣는다.
- `registry_status.py --parse-url <주소> [--json]`: GitHub 주소나 `<owner>/<repo>`를 해석한다. 데이터 폴더는 읽지 않는다. 인증 정보를 직접 넣은 주소는 거부하고 입력을 오류에 다시 출력하지 않는다. 출력 키는 다음과 같다.
  - `id`: `<owner>/<repo>`. source id의 규칙(위 "meta.yaml (입력)")에 맞지 않으면 해석 실패다.
  - `url`: `https://github.com/<owner>/<repo>.git`
  - `branch`: 주소의 브랜치 힌트. `tree`나 `blob` 뒤의 첫 구간이며 없으면 빈 값이다.
  - `branch_candidates`: 브랜치 이름일 수 있는 값의 목록. `tree`나 `blob` 뒤의 구간을 앞에서부터 이어 붙인 이름을 짧은 것부터 모두 담는다. `.../tree/feature/x/skills`이면 `feature`, `feature/x`, `feature/x/skills`다. `tree`나 `blob`이 없으면 빈 목록이다. 사람이 읽는 출력에는 둘 이상일 때만 쉼표로 이은 한 줄로 나온다.
- `--parse-url`이 받는 주소는 `http://`나 `https://`의 `github.com`, `www.github.com` 주소, 스킴 없이 이 호스트로 시작하는 주소, `git@github.com:<owner>/<repo>`, `ssh://git@github.com/<owner>/<repo>`, `<owner>/<repo>`다. SSH 이외의 URL 사용자 이름과 모든 URL 암호, 토큰은 거부한다. 끝의 `.git`과 `/`를 허용하고, 쿼리(`?...`)와 프래그먼트(`#...`)는 떼고 해석한다. `github.com` 주소에서 저장소 이름 뒤의 `tree`나 `blob`이 아닌 경로(`issues`, `pull/3` 등)는 무시한다.

| 종료 코드 | 뜻 |
|---|---|
| 0 | 정상. 문제는 `problems`로 알리고 0을 유지한다. |
| 1 | `--parse-url`: GitHub 주소가 아니거나 해석할 수 없거나 URL에 인증 정보가 있다. |
| 2 | 사용법 오류 |
| 3 | 데이터 폴더가 없거나 `meta.yaml`이 없다. |

### inspect_clone.py

- `inspect_clone.py <owner>/<repo> [--home <경로>] [--include <glob>]... [--exclude <glob>]... [--json]`: 상대 경로 `<owner>/<repo>`는 데이터 폴더 기준으로 해석하고, 절대 경로도 받는다. clone이 디렉토리가 아니거나 `--include` 없이 `--exclude`만 주면 종료 코드 1이다.
- glob 없이 실행하면 clone 안의 모든 SKILL.md를 경로, 이름, description 요약(120자)과 함께 나열한다. 같은 이름이 여러 위치에 있으면 `[사본]`으로 표시하고 이름별 위치를 묶어 보여 준다.
- 이름은 sync와 같은 규칙으로 정한다. frontmatter의 `name`을 쓰고, `name`이 없거나 쓸 수 없는 값이면(`/`, `\`, 제어 문자가 있거나, 앞뒤에 공백이 있거나, `.`이나 `..`) 스킬 폴더 이름을 쓴다. BOM으로 시작하는 파일도 읽고, UTF-8로 해석할 수 없는 바이트는 대체 문자로 읽는다. 이에 관한 경고는 내지 않는다.
- `--include`, `--exclude`를 주면 `sync.py`와 같은 방식으로 인덱싱될 SKILL.md 목록과 `count`를 출력한다. 이 모드에서 같은 이름이 둘 이상이면 sync에서 스킬 id 중복 경고가 난다는 뜻이다. sync와 같은 조건의 `warn:` 줄(include 결과 없음, exclude 결과 없음)도 출력한다.
- `--json` 키: `mode`(`all` 또는 `glob`), `count`, `skills[]`(`path`, `name`, `description`, `copy`), `duplicates[]`(`name`, `count`, `paths`), `warnings[]`.

### scan_clone.py

- `scan_clone.py <owner>/<repo> [--home <경로>] [--commit <커밋>]`: 유효한 source id의 데이터 폴더 안 안전한 clone에서 커밋 하나(생략하면 HEAD)의 모든 파일을 검사한다. 작업 트리를 읽지 않으므로 `--no-checkout`으로 받은 clone도 검사한다. 출력은 JSON이며 키는 `clone`(clone의 절대 경로)과 위 "커밋 검사"의 검사 결과 키다. `base`는 언제나 `null`이다. 정지 신호가 있어도 종료 코드는 0이다.
- `scan_clone.py <owner>/<repo> [--home <경로>] --commit <커밋> --unpack`: 데이터 폴더 안의 안전한 clone에만 그 커밋을 푼다. 저장소의 `.gitattributes`는 적용하지 않는다. 출력 키는 `clone`, `unpacked`(커밋 id)다. `--commit`이 없으면 종료 코드 2다.
- clone id가 source 형식에 맞지 않거나, clone이 없거나, 경로 또는 git 메타데이터가 안전하지 않거나, 커밋이 없거나, 끝까지 읽지 못하면 stderr에 `error:` 한 줄을 내고 종료 코드 1로 끝낸다.

세 스크립트의 JSON 출력 키와 종료 코드의 뜻은 이 문서가 정한다. 스킬 본문에는 호출 형식과 종료 코드별로 할 일을 둔다. 키 이름이나 종료 코드를 바꾸면 이 문서와 스킬 본문을 함께 고친다.

## CLI: read_sections.py

규칙 문서의 절을 제목으로 골라 원문 그대로 출력하는 읽기 전용 스크립트다. 위치는 `<플러그인>/scripts/read_sections.py`다. 의존성이 없고 공용 모듈을 import하지 않으며 데이터 폴더에 접근하지 않는다.

```
uv run <플러그인>/scripts/read_sections.py --doc <문서 경로> ["<절 제목>"...] [--doc <문서 경로> ["<절 제목>"...]]...
```

- 절의 범위는 위 "문서 참조 표기"와 같다. 코드 블록은 백틱이나 물결표 세 개 이상으로 시작하는 줄(들여쓴 줄 포함)에서 시작하고, 같은 문자로만 이루어지고 시작 줄보다 짧지 않은 줄에서 끝난다.
- 절 제목은 제목 줄에서 앞의 `#`과 공백을 뺀 글자와 같아야 한다. 같은 제목이 여러 번 있으면 처음 것을 쓴다. `--doc` 뒤에 제목이 없으면 문서 전체를 출력한다.
- stdout: 인자로 준 순서대로 절마다 `=== <문서 파일 이름> :: <절 제목> ===` 한 줄 뒤에 원문을 낸다. 문서 전체이면 `=== <문서 파일 이름> ===`이다. 원문이 줄바꿈 없이 끝나면 다음 `===` 줄 앞에만 줄바꿈을 더한다.
- 문서나 절 일부를 찾지 못해도 나머지는 출력한다. 문서 경로는 인자로 준 그대로 stderr에 적는다.

| stderr 오류 (종료 코드 1) | 조건 |
|---|---|
| `error: <문서 경로>: 절 "<제목>" 없음` | 문서에 그 제목이 없다. 찾지 못한 제목마다 한 줄이며, 그 뒤에 `<문서 경로>의 제목 목록:` 줄과 그 문서의 제목을 한 줄에 하나씩 낸다. |
| `error: <문서 경로>: 파일 없음` | 문서 파일이 없다. |
| `error: <문서 경로>: 읽을 수 없음 (<원인>)` | 경로가 폴더이거나, 권한이 없거나, UTF-8이 아니다. |

| 종료 코드 | 뜻 |
|---|---|
| 0 | 정상. 요청한 절과 문서를 모두 출력했다. |
| 1 | 위 표의 오류가 하나 이상 있다. 찾은 절은 출력했다. |
| 2 | 사용법 오류(`--doc` 없음, `--doc` 앞의 제목, 문서 경로 없는 `--doc`, 모르는 옵션). stdout에는 아무것도 내지 않는다. |

## 데이터 폴더 커밋

managing-design-skills와 `data_home.py`는 데이터 폴더의 등록 변경과 설정 변경을 데이터 폴더 저장소에 커밋한다. managing-design-skills는 동작이 성공하면 커밋한다. push는 하지 않는다. 사용자가 한다.

- 커밋에는 그 동작이 실제로 바꾼 파일만 데이터 폴더 기준 경로로 지정해 담는다. managing-design-skills가 담는 파일은 `meta.yaml`, `index.yaml`, `routes.yaml` 가운데 바뀐 것이며, 작성자 모드 제거 동작에서 고친 문서는 같은 커밋에 넣는다. 설정 변경(사용자 모드)이 담는 파일은 `overrides.yaml`이며, 사용 기록 켜기가 `.gitignore`에 `/usage.jsonl`을 더했으면 `.gitignore`도 같은 커밋에 넣는다. 작업 트리의 다른 변경, 사용자가 손으로 바꾸고 커밋하지 않은 파일, 이미 스테이징된 다른 파일을 함께 담지 않는다. 경로를 지정한 `git commit`은 지정한 경로만 커밋한다.
- 등록 변경 커밋에는 `meta.yaml`과, 같은 sync 실행으로 다시 만든 `index.yaml`, `routes.yaml`을 함께 넣는다.
- author는 git 설정의 `user.name`, `user.email`이다. `--author`, `--no-verify`, `-a`를 쓰지 않고 `Co-Authored-By` 같은 트레일러를 붙이지 않는다. 실행 환경이 트레일러 추가를 안내해도 이 규칙이 우선한다.
- 본문에는 대상 source의 전체 id를 한 줄에 하나씩 적는다(예: `pbakaus/impeccable`). 설정 변경의 본문에는 바뀐 source id나 skill id를 한 줄에 하나씩 적고, 사용 기록을 켜거나 끈 커밋이면 `usage_log: true` 또는 `usage_log: false` 한 줄을 적는다.
- `data_home.py`가 만드는 커밋(처음 준비, 배포 목록 갱신)은 제목이 영어로 고정되어 있으며(위 "CLI: data_home.py") 아래 제목 규칙의 대상이 아니다.

### 커밋 제목

- 작성자 모드: Conventional Commits `<type>(<scope>): <subject>` 형식, 한국어 50자 이내의 명사형 종결 제목을 쓴다. 기본 형식은 다음과 같다. `<repo>`는 owner를 뺀 저장소 이름이다.

  | 동작 | 제목 |
  |---|---|
  | 추가 | `feat(repo): <repo> source 추가` |
  | 제거 | `chore(repo): <repo> source 제거` |
  | 미처리 제거 여러 개 | `chore(repo): source <N>개 제거` |
  | 최신화 | `chore(repo): source 최신화` |
  | 설정 변경 (사용자 모드에만 있다) | `chore(repo): 스킬 설정 변경` |

  글자 수는 `printf '%s' "<제목>" | wc -m`으로 센다. 50자를 넘으면 이름을 빼고 `feat(repo): 디자인 스킬 source 추가`, `chore(repo): 디자인 스킬 source 제거`처럼 쓴다.
- 사용자 모드: 같은 Conventional Commits 형식(`feat(repo):`, `chore(repo):`)을 쓰되 제목과 본문의 설명은 사용자의 언어로 쓴다. 한국어 사용자에게는 위 표의 제목을 그대로 쓴다. 예: 영어 사용자의 추가는 `feat(repo): add <repo> source`.
