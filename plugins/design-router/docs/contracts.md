# 외부 계약

이 프로젝트의 외부 소비자는 세 종류다. 사람과 managing-skills 스킬은 데이터 폴더의 `meta.yaml`을 편집하고 sync CLI를 실행한다. 라우터 스킬 using-design-skills는 데이터 폴더의 `routes.yaml`, `index.yaml`, `meta.yaml`을 보조 스크립트 `find_skills.py`로 읽는다. 두 스킬은 데이터 폴더의 위치, 준비, 배포 사본 갱신, 필요 시 내려받기를 보조 스크립트 `data_home.py`에 맡긴다.

아래에서 `<플러그인>`은 설치된 플러그인 폴더(이 문서가 든 `docs/`의 상위 폴더)다. 스크립트 경로는 모두 이 폴더 기준이다.

## 공통 규칙

- 모든 경로는 데이터 폴더 기준 상대 경로다. 사용자 모드의 배포 사본도 같은 기준이다(`.distributed/`가 아니라 데이터 폴더 기준).
- skill id는 `<source.id>/<name>`이며 전역에서 유일하다. 두 인덱스 사이의 연결 키는 id다.
- 생성 파일은 block 스타일 YAML이고 UTF-8이다. 파일 앞부분에 `#` 주석 헤더가 있다.
- 값이 없는 선택 필드는 키 자체가 없다. 소비자는 키가 없는 경우를 값이 없는 것으로 처리해야 한다.
- 스킬 순서는 meta.yaml의 source 순서, source 안에서는 SKILL.md 경로의 정렬 순서다.

## 데이터 폴더

`meta.yaml`이 있는 폴더다. 등록 목록, 인덱스, clone을 담는다. 플러그인 폴더는 설치와 업데이트 때 새로 복사되므로 상태를 쓰지 않고, 모든 상태는 데이터 폴더에 둔다.

모든 스크립트는 같은 순서로 데이터 폴더를 정하고, 링크를 따라간 실제 경로를 쓴다.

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
├── .gitignore            ← 추적하지 않음: clone 폴더, .distributed/checked_at, 임시 폴더
├── .distributed/         ← 배포 사본
│   ├── meta.yaml         ← 배포 목록 사본 (세 파일은 같은 커밋에서 받은 것)
│   ├── index.yaml
│   ├── routes.yaml
│   ├── source.yaml       ← 받은 출처 기록 (추적)
│   └── checked_at        ← 마지막으로 최신 커밋을 확인한 시각 (추적하지 않음)
├── meta.yaml             ← 사용자 목록 (처음에는 sources: [])
├── index.yaml
├── routes.yaml
└── <owner>/<repo>/       ← clone (두 목록 공용)
```

`source.yaml`의 키:

| 키 | 값 |
|---|---|
| `url` | 배포 목록을 받은 git 주소 |
| `ref` | 받은 브랜치 이름 (`main`) |
| `commit` | 세 파일을 받은 커밋 (40자 16진수) |
| `fetched_at` | 세 파일을 받은 시각 (UTC, ISO 8601, 초 단위) |

- `checked_at`은 같은 형식의 시각 한 줄이다. 확인만 하고 받을 것이 없을 때 커밋할 변경이 생기지 않도록 추적하지 않는다. 없으면 `fetched_at`을 쓴다.
- `.gitignore`는 최상위의 모든 폴더(clone)를 추적하지 않고 `.distributed/`만 추적한다. `.distributed/checked_at`과 `.tmp`로 시작하는 임시 폴더도 추적하지 않는다.
- 배포 목록은 배포 저장소 `main` 브랜치의 `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`이다. 주소는 환경 변수 `DESIGN_ROUTER_DIST`(git 주소, 로컬 경로 포함), `source.yaml`의 `url`, 기본 주소 `https://github.com/skitttles-berry/design-router.git` 순서로 정한다. 세 파일은 반드시 한 커밋에서 받는다.
- 사용자 목록 `meta.yaml`의 `category_groups`는 배포 사본과 같다. 처음 준비 때 복사하고, 배포 사본을 갱신할 때 다르면 덮어쓴다.

### 형식 호환

플러그인이 읽을 수 있는 형식은 `index.yaml`의 `version: 2`, `routes.yaml`의 `version: 1`이다. 받은 배포 목록의 version이 다르면 배포 사본을 바꾸지 않고 플러그인 업데이트를 안내한다(`data_home.py` 종료 코드 5). 인덱스 형식을 바꾸는 쪽은 version 값을 올린다.

## meta.yaml (입력)

```yaml
version: 1
category_groups:              # 선택. 공통 그룹 이름: [분야, ...]. 한 분야는 한 그룹에만 넣는다.
  <group>: [<category>, ...]
sources:
- id: <owner>/<repo>          # 필수. clone 경로 <owner>/<repo>/와 같다.
  url: <git url>              # 필수
  branch: main                # 생략 시 main
  include: [<glob>, ...]      # 필수. 저장소 루트 기준 SKILL.md glob
  exclude: [<glob>, ...]      # 선택. include와 같은 기준. 걸린 SKILL.md를 뺀다.
  category: <문자열>           # 선택. source의 모든 스킬에 붙일 분야
  category_from_path: <정수>   # 선택. 스킬 디렉토리 경로 segment 번호(0부터). 있으면 category 무시
  priority: <정수>             # 선택. 생략 시 0, 클수록 우선
```

`sources: []`도 올바른 입력이다. sync는 source 없는 인덱스 두 개를 만든다.

## meta.yaml 편집 패턴

- source 추가, 제거, 최신화는 `managing-skills` 스킬로 한다. 스킬은 아래 패턴을 따라 항목을 만들고 확인을 한 번 받은 뒤 커밋한다.
- 필요한 줄만 텍스트로 고친다. 기존 주석, 항목 순서, 서식(흐름 목록 `[a, b]`, 빈 줄, 따옴표)을 보존하고, YAML을 읽어 통째로 다시 쓰지 않는다.
- 사본이 여러 벌인 저장소는 정규 사본 한 벌만 `include`로 지정한다. 2026-12-05 기준으로 impeccable은 `plugin/skills`, ui-ux-pro-max는 `.claude/skills`, anthropics는 디자인 스킬을 경로로 하나씩 지정한다.
- 폴더 구조에 분야가 있으면 `category_from_path`를 쓴다 (MengTo 1, Owl-Listener 0). segment 번호는 저장소 루트 기준 스킬 디렉토리 경로에서 센다.
- 범주를 빼려면 `exclude` glob을 쓴다 (MengTo의 `agent-skills/<범주>/*/SKILL.md`).
- 무료 사용 기준에 걸린 스킬은 `exclude` 블록 목록에 SKILL.md 경로로 넣고 같은 줄에 `# <이유>`(`API 키`, `유료`, `계정`, `한 도구만` 가운데 하나)를 단다. 기존 `exclude`가 흐름 목록이면 값을 보존한 채 블록 목록으로 바꾼다. 규칙은 `business-rules.md`의 "무료 사용 기준"이다.
- 새 분야가 생기면(새 source, upstream 폴더 추가) `category_groups`의 알맞은 그룹 목록에 넣는다. 맞는 그룹이 없을 때만 새 그룹을 만든다.
- 사용자 모드에서는 새 분야를 만들지 않고 `category_groups`를 고치지 않는다. 분야는 `category` 하나로 정하며, 대응표에 이미 있는 분야 이름 가운데 맞는 것을 고르고, 맞는 것이 없으면 `general`을 쓴다. `category_from_path`는 쓰지 않는다(저장소 폴더 이름이 새 분야가 되기 때문이다).
- `priority`는 기본 0이다. 비슷한 후보 사이의 우선순위를 정할 때만 적는다.
- 왜 그렇게 설정했는지는 source 위 주석으로 남긴다. sync는 주석을 무시한다.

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
    subcommands:                       # 선택. 명령표의 모든 행(폐기 명령 포함)
    - name: <문자열>
      description: <문자열>
    mentions_keys: [<KEY_NAME>, ...]   # 선택. 언급된 API 키 이름. 필수 키가 아니다.
    preview: <경로>/demo/preview.jpg    # 선택. demo/에 없으면 <경로>/preview.jpg
    demo_prompt: <경로>/demo/PROMPT.md  # 선택. demo/에 없으면 <경로>/PROMPT.md
```

- 사용자 모드에서 필요 시 내려받기는 `sources[].commit`의 커밋을 받는다.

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
- 라우터는 routes.yaml로 후보를 좁힌 뒤, 고른 스킬의 상세(description, default_prompt, preview 등)를 index.yaml에서 id로 찾는다.
- 분야로 후보를 좁힐 때는 `category`가 아니라 `group`을 쓴다. `category`는 저장소마다 이름이 달라(`web-design`, `ui-design` 등) 비슷한 스킬이 빠진다. `general` 그룹은 성격이 섞인 스킬이므로 그룹 필터를 적용할 때도 후보에 함께 넣는다.
- 라우터는 `invocation: manual` 스킬을 사용자가 이름을 지정한 경우에만 고른다. `mentions_keys`로 후보를 제외하지 않는다. `priority`는 비슷한 후보 사이의 동점 판정에만 쓴다.

## CLI: sync.py

위치는 `<플러그인>/scripts/sync.py`다.

| 호출 | 동작 |
|---|---|
| `uv run <플러그인>/scripts/sync.py [--home <데이터 폴더>]` | 모든 source를 clone 또는 fetch한 뒤 두 인덱스를 다시 쓴다. |
| `uv run <플러그인>/scripts/sync.py --offline [--home <데이터 폴더>]` | 네트워크 접근 없이 기존 clone으로 두 인덱스를 다시 쓴다. |

- 데이터 폴더는 "데이터 폴더"의 순서로 정한다. 읽는 목록은 데이터 폴더 최상위의 `meta.yaml`뿐이다. 사용자 모드에서는 사용자 목록만 다루며, 배포 사본(`.distributed/`)은 읽기만 하고 다시 만들지 않는다.
- stdout: source마다 `<id>: <n> skills @ <커밋 7자>`, 마지막에 `total: <n> skills`
- 생성 파일 머리말은 실행 경로를 적지 않는다. 같은 입력이면 설치 위치와 관계없이 바이트가 같다.
- 종료 코드는 아래 표와 같다. 데이터 문제는 `warn:`으로 알리고 0을 유지한다. 실패하면 stderr에 `error:`로 시작하는 원인 한 줄을 낸다. git 실패를 삼키고 이전 clone으로 계속하지 않는다.

| 코드 | 뜻 |
|---|---|
| 0 | 정상. 데이터 문제는 `warn:`으로 알리고 0을 유지한다. |
| 1 | `meta.yaml`을 읽을 수 없거나(파일 없음, YAML 오류, 최상위가 매핑이 아님), source 항목에 필수 필드(`id`, `url`, `include`)가 없거나, `--offline`인데 clone이 없거나, git 명령(clone, fetch, reset, rev-parse)이 실패했다. 생성 파일을 쓰지 않았다. 실패 전에 처리한 source의 stdout 집계 줄은 남는다. |
| 2 | 사용법 오류(모르는 옵션이나 인자). 아무것도 내려받지 않고 아무 파일도 쓰지 않았다. |

- stderr 오류 (종료 코드 1, `error:`로 시작하는 한 줄):

| 오류 | 조건 |
|---|---|
| `meta.yaml 을 읽을 수 없음 (<경로>): <원인>` | 파일이 없거나 읽을 수 없거나 YAML 오류가 있다. |
| `meta.yaml 의 최상위가 매핑이 아님 (<경로>)` | 빈 파일이거나 최상위가 목록 등이다. |
| `meta.yaml 의 sources 가 목록이 아님 (<경로>)`, `meta.yaml 의 sources <n>번째 항목이 매핑이 아님 (<경로>)` | `sources`나 그 항목의 형태가 다르다. `<n>`은 1부터 센다. |
| `meta.yaml 의 sources <n>번째 항목에 필수 필드 <필드> 없음 (<경로>)` | `id`, `url`, `include` 중 하나가 없거나 값이 null이다. `<n>`은 1부터 센다. 인덱싱을 시작하기 전에 확인한다. |
| `<source>: clone 없음 (<clone 경로>), --offline 없이 실행하면 내려받음` | `--offline`인데 clone 폴더가 없다. |
| `<source>: git <동작> 실패 (<clone 경로>): <git 오류 원문>` | `<동작>`은 clone, fetch, reset, rev-parse다. 원문은 git stderr의 `fatal:`, `error:` 줄이며, 없으면 마지막 줄이다. |

- stderr 경고 (모두 `warn:`으로 시작):

| 경고 | 조건 |
|---|---|
| `<source>: include 에 맞는 SKILL.md 없음` | include와 exclude를 적용한 결과가 비었다. |
| `<source>: exclude <glob> 에 맞는 파일 없음` | exclude 패턴 하나가 아무 파일에도 걸리지 않았다. |
| `<SKILL.md 경로>: description 없음` | frontmatter에 description이 없다. |
| `<SKILL.md 경로>: 분야 없음` | 분야를 정하지 못했다. |
| `분야 <category> 가 category_groups 에 없음` | 인덱싱한 분야가 어느 그룹에도 없다. 분야마다 한 번 나온다. |
| `분야 <category> 가 여러 그룹에 있음 (<그룹1>, <그룹2>)` | 한 분야가 두 그룹에 있다. meta.yaml에서 먼저 나온 그룹을 쓴다. |
| `스킬 id 중복 <id> (<경로1>, <경로2>)` | 같은 id가 두 번 나왔다. |
| `스킬 이름 중복 <name> (<source1>, <source2>)` | 서로 다른 source에 같은 name이 있다. |
| `meta.yaml 에 없는 clone <경로>` | 데이터 폴더의 `<owner>/<repo>/` 폴더가 meta.yaml에 없다. 점으로 시작하는 폴더(`.git`, `.distributed`)는 clone으로 보지 않는다. 사용자 모드에서는 배포 사본에 있는 source id의 clone도 경고하지 않는다. |

## CLI: data_home.py

두 스킬이 함께 쓰는 데이터 폴더 보조 스크립트다. 위치는 `<플러그인>/scripts/data_home.py`이며 PEP 723 인라인 `pyyaml>=6`만 쓴다. 모든 하위 명령은 `--home`, `--json`을 받는다.

| 하위 명령 | 하는 일 | JSON 키 |
|---|---|---|
| `status` | 데이터 폴더 위치와 모드를 알린다. 파일을 쓰지 않는다. | `home`, `exists`(경로가 있는가), `mode`(`author`, `user`, 경로가 없거나 `meta.yaml`이 없으면 `null`), `dist`(사용자 모드: `commit`, `fetched_at`, `checked_at`, `stale`, 그 밖: `null`) |
| `setup` | 사용자 모드 데이터 폴더를 준비한다. 확인은 스킬이 받는다. | `home`, `dist_commit`, `git_identity_set`(데이터 폴더에 사용자 정보를 설정했는가) |
| `refresh-dist [--if-stale]` | 배포 사본을 갱신하고 사용자 목록을 정리한다. `--if-stale`이면 마지막 확인에서 24시간이 지났을 때만 한다. | `checked`(최신 커밋을 확인했는가), `changed`(사본을 바꿨는가), `dist_commit`, `removed_local`(id 목록), `local_skipped`(사용자 목록 정리를 건너뛰었는가. 이유는 stderr), `commit`(데이터 폴더에 만든 커밋, 없으면 `null`) |
| `ensure <스킬 id>... [--extra <스킬 id>=<경로>]...` | 필요 시 내려받기. `--extra`의 경로는 그 스킬이 속한 저장소의 최상위 기준 상대 경로이며, 절대 경로나 저장소 밖으로 나가는 경로는 사용법 오류다. | `ready[]`(`id`, `skill_dir`, `skill_md`), `skipped[]`(`id`, `reason`) |

- `setup`은 데이터 폴더와 같은 상위 폴더의 임시 폴더(상위 폴더에 쓸 수 없으면 시스템 임시 폴더)에서 git 저장소 만들기, 배포 목록 받기와 `source.yaml` 쓰기, 사용자 목록 `meta.yaml`(`sources: []`, `category_groups`는 배포 사본에서 복사) 만들기, sync로 빈 사용자 인덱스 만들기, `.gitignore` 쓰기, 첫 커밋을 마친 뒤 이름을 바꾼다. 시스템 임시 폴더가 다른 파일 시스템이면 복사한다. 실패하면 임시 폴더를 지우며 데이터 폴더는 생기지 않는다.
- `refresh-dist`는 최신 커밋이 `source.yaml`의 `commit`과 같고 배포 사본의 세 파일을 모두 읽을 수 있으면 `checked_at`만 고치고 커밋하지 않는다. 받은 목록의 형식 version을 읽을 수 없으면 `checked_at`만 고치고 종료 코드 5로 끝나므로, 그 뒤 24시간 안의 `--if-stale`은 원격을 확인하지 않는다. 다르거나 사본이 손상되었으면 세 파일을 그 커밋에서 받아 `.distributed/`를 통째로 바꾸고, 사용자 목록을 정리한 뒤 바꾼 파일만 커밋한다. `source.yaml`을 읽을 수 없어도 주소를 환경 변수나 기본 주소로 정해 새로 받는다.
- `ensure`는 사용자 모드의 배포 사본 스킬만 내려받는다. 작성자 모드와 사용자 목록의 스킬은 clone이 있는지만 본다.
- 스크립트가 만드는 데이터 폴더 커밋의 제목은 영어로 고정되어 있다(`chore: initialize design-router data folder`, `chore: update distributed list to <커밋 7자>`). 스크립트는 사용자의 언어를 알 수 없기 때문이다.

`skipped`의 `reason` 값:

| 값 | 뜻 |
|---|---|
| `not_found` | 두 목록 어디에도 없는 스킬 id |
| `commit_unavailable` | 기록된 커밋을 받을 수 없음 |
| `network` | 네트워크나 권한 오류로 받지 못함. stderr에 실행 환경 문서(`<플러그인>/docs/environment.md`)의 절대 경로를 가리키는 안내를 낸다 |
| `author_mode_missing` | 작성자 모드에서 clone이 없음 (sync 안내) |
| `local_missing` | 사용자 모드에서 사용자 목록 source의 clone이 없음 (managing-skills 최신화 안내) |

| 종료 코드 | 뜻 |
|---|---|
| 0 | 정상. `status`는 데이터 폴더가 없어도 0이다. `ensure`는 모든 스킬이 준비됨 |
| 1 | `ensure`에서 일부 스킬을 건너뜀 (`skipped`에 이유) |
| 2 | 사용법 오류, 또는 작성자 모드에서 `refresh-dist` |
| 3 | `setup`: 대상 경로가 이미 있음. 그 밖: 데이터 폴더가 없거나 `meta.yaml`이 없음 |
| 4 | 스킬 하나에 매이지 않는 네트워크, 권한, git 오류(`setup`, `refresh-dist`, 데이터 폴더 쓰기 실패). 바뀐 것 없음. 예외로 `refresh-dist`의 마지막 커밋이 실패하면 바뀐 배포 사본이 커밋되지 않은 채 남는다. stderr에 원인과, 네트워크, 권한, git 오류이면(데이터 폴더 커밋 실패는 제외) 실행 환경 문서(`<플러그인>/docs/environment.md`)의 절대 경로를 가리키는 안내 한 줄(`실행 환경 문제이면 <절대 경로> 를 참고하십시오.`) |
| 5 | 배포 목록의 형식 version을 읽을 수 없거나 목록 파일이 없음. `setup`은 아무것도 만들지 않는다. `refresh-dist`는 `.distributed/checked_at`에 현재 시각만 기록하고, 배포 사본, `source.yaml`, 사용자 목록, 데이터 폴더 커밋은 바꾸지 않는다. stderr에 플러그인 업데이트 안내와, 자동 갱신은 최대 24시간 뒤이므로 업데이트 뒤 바로 받으려면 managing-skills의 최신화를 실행하라는 안내 |

## CLI: find_skills.py

using-design-skills의 읽기 전용 검색 스크립트다. 위치는 `<플러그인>/skills/using-design-skills/scripts/find_skills.py`이며 PEP 723 인라인 `pyyaml>=6`만 쓴다. 데이터 폴더는 "데이터 폴더"의 순서로 정하고, 모든 출력에 `home`과 `mode`(`author` 또는 `user`)로 알린다.

| 호출 | 동작 |
|---|---|
| `find_skills.py groups` | 그룹 이름, 그룹에 속한 분야, 그룹별 스킬 수 |
| `find_skills.py search [--group G]... [--keyword K]... [--limit N]` | routes.yaml에서 후보 검색 |
| `find_skills.py show <id 또는 이름>...` | index.yaml의 상세와 SKILL.md, 미리보기의 절대 경로 |

- 공통 옵션: `--home <경로>`(데이터 폴더 직접 지정), `--json`.
- 사용자 모드에서는 배포 사본과 사용자 목록을 함께 읽는다. 같은 source id는 배포 사본만 쓴다. 각 스킬 항목에 `registry`(`distributed` 또는 `local`)를 붙인다. 작성자 모드의 스킬은 모두 `distributed`다.
- 결과의 기본 순서는 배포 사본의 인덱스 순서 뒤에 사용자 목록의 인덱스 순서다. `groups`는 배포 사본의 `category_groups`를 쓰고, 그룹별 수는 두 목록을 합산한다.
- `search`: `--group`을 주면 그 그룹과 `general` 그룹만 남긴다. `--keyword`는 대소문자를 무시한 부분 문자열로 id, category, summary, 하위 명령의 name과 summary에서 찾고, 걸린 키워드 가짓수가 점수다. 키워드가 있으면 점수 내림차순, priority 내림차순, 기본 순서로 정렬한다. 키워드가 없으면 기본 순서다. `--limit` 기본값은 30이다.
- `search`의 그룹 밖 후보: `--group`과 `--keyword`를 함께 주면, 고른 그룹(준 `--group` 모두)과 `general` 그룹에 속하지 않으면서 키워드가 하나 이상 걸린 스킬(그룹이 없는 스킬 포함)을 따로 모은다. 키워드 판정과 순서는 위와 같고 최대 10건이며 `--limit`과 무관하다. JSON의 `outside_matched`는 그 전체 건수, `outside`는 목록이고 항목 모양은 `skills[]`와 같다. 두 키는 항상 있으며 `--group`이나 `--keyword`가 없으면 0과 빈 목록이다. 사람이 읽는 출력은 기존 목록 뒤에 `그룹 밖 후보: N건`(잘렸으면 `그룹 밖 후보: 전체 N건 중 M건 표시`) 한 줄과 같은 형식의 항목을 잇고, 후보가 없으면 이 구역을 출력하지 않는다.
- `show`: 인자는 전체 id(대소문자 무시)이거나, 그 이름의 스킬이 하나뿐인 이름이다. 하위 명령마다 routes.yaml에 있는지를 `routable`로 알린다. clone이 아직 없어도 경로를 알려 주며, 그때 `skill_md_exists`는 `false`다.
- 같은 입력이면 출력이 같다. 파일을 쓰지 않는다.

| 종료 코드 | 뜻 |
|---|---|
| 0 | 정상(검색 결과 0건 포함) |
| 1 | `show`에서 찾지 못했거나 이름이 여러 스킬에 걸렸다. 찾은 항목은 출력한다. |
| 2 | 사용법 오류(잘못된 옵션, 없는 그룹 이름) |
| 3 | 데이터 폴더가 없거나, 데이터 폴더의 `meta.yaml`, `index.yaml`, `routes.yaml`(사용자 모드에서는 `.distributed/`의 세 파일 포함) 가운데 하나라도 없거나 읽을 수 없다. stderr 안내는 모드에 맞춘다(작성자 모드: sync 실행, 사용자 모드: managing-skills 최신화). |

라우터는 처음 준비 여부를 종료 코드 3이 아니라 `data_home.py status`로 정한다. JSON 출력의 키는 `skills/using-design-skills/SKILL.md`의 "보조 스크립트" 절과 스크립트 본문이 정한다. 키 이름이나 종료 코드를 바꾸면 스킬 본문도 함께 고친다.

## CLI: managing-skills 보조 스크립트

`<플러그인>/skills/managing-skills/scripts/`의 `registry_status.py`, `inspect_clone.py`는 읽기 전용이다. 현재 폴더가 아니라 데이터 폴더를 대상으로 하며, 데이터 폴더는 "데이터 폴더"의 순서로 정한다(`--home`, `DESIGN_ROUTER_HOME`, `~/.design-router`).

- `registry_status.py [--home <경로>] [--json]`: 등록 현황을 출력한다. 출력에 `home`과 `mode`를 담는다. 사용자 모드에서는 배포 사본 source(`distributed_sources`)와 사용자 목록 source(`sources`)를 나눠 보여 준다. 배포 사본 source의 clone이 없는 것은 정상이며 문제로 올리지 않는다. 어긋난 clone 판정은 사용자 목록에만 적용한다. 두 목록 어디에도 없는 clone은 `orphan_clones`에 담는다. 데이터 폴더에 `meta.yaml`이 없으면 종료 코드 1이다.
- `registry_status.py --parse-url <주소> [--json]`: GitHub 주소를 해석해 `id`, `url`, `branch`를 출력한다. 해석할 수 없으면 종료 코드 1이다.
- `inspect_clone.py <owner>/<repo> [--home <경로>] [--include <glob>]... [--exclude <glob>]... [--json]`: 상대 경로는 데이터 폴더 기준으로 해석한다. clone이 디렉토리가 아니거나 `--include` 없이 `--exclude`만 주면 종료 코드 1이다.

JSON 키는 `skills/managing-skills/SKILL.md`의 "보조 스크립트" 절과 스크립트 본문이 정한다.

## 데이터 폴더 커밋

managing-skills와 `data_home.py`는 데이터 폴더의 등록 변경을 데이터 폴더 저장소에 커밋한다. push는 하지 않는다. 사용자가 한다.

- 커밋에는 그 동작이 바꾼 파일만 경로를 지정해 담는다. 사용자가 손으로 바꾸고 커밋하지 않은 파일, 이미 스테이징된 다른 파일을 함께 담지 않는다.
- author는 git 설정의 `user.name`, `user.email`이다. `--author`를 쓰지 않고 `Co-Authored-By` 같은 트레일러를 붙이지 않는다. 실행 환경이 트레일러 추가를 안내해도 이 규칙이 우선한다.
- 작성자 모드: Conventional Commits `<type>(<scope>): <subject>` 형식, 한국어 50자 이내의 명사형 제목을 쓴다.
- 사용자 모드: 같은 Conventional Commits 형식을 쓰되 제목과 본문의 설명은 사용자의 언어로 쓴다.
- 등록 변경 커밋에는 `meta.yaml`과, 같은 sync 실행으로 다시 만든 `index.yaml`, `routes.yaml`을 함께 넣는다.
