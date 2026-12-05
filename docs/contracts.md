# 외부 계약

이 프로젝트의 외부 소비자는 두 종류다. 사람은 `repo/meta.yaml`을 편집하고 sync CLI를 실행한다. orchestration 스킬(라우터)은 `repo/routes.yaml`과 `repo/index.yaml`을 읽는다.

## 공통 규칙

- 모든 경로는 `repo/` 기준 상대 경로다.
- skill id는 `<source.id>/<name>`이며 전역에서 유일하다. 두 인덱스 사이의 연결 키는 id다.
- 생성 파일은 block 스타일 YAML이고 UTF-8이다. 파일 앞부분에 `#` 주석 헤더가 있다.
- 값이 없는 선택 필드는 키 자체가 없다. 소비자는 키가 없는 경우를 값이 없는 것으로 처리해야 한다.
- 스킬 순서는 meta.yaml의 source 순서, source 안에서는 SKILL.md 경로의 정렬 순서다.

## repo/meta.yaml (입력)

```yaml
version: 1
sources:
- id: <owner>/<repo>          # 필수. clone 경로 repo/<owner>/<repo>/와 같다.
  url: <git url>              # 필수
  branch: main                # 생략 시 main
  include: [<glob>, ...]      # 필수. 저장소 루트 기준 SKILL.md glob
  exclude: [<glob>, ...]      # 선택. include와 같은 기준. 걸린 SKILL.md를 뺀다.
  category: <문자열>           # 선택. source의 모든 스킬에 붙일 분야
  category_from_path: <정수>   # 선택. 스킬 디렉토리 경로 segment 번호(0부터). 있으면 category 무시
  priority: <정수>             # 선택. 생략 시 0, 클수록 우선
```

## repo/index.yaml (상세 인덱스, version 2)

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

## repo/routes.yaml (라우팅 인덱스, version 1)

```yaml
version: 1
skills:
- id: <source.id>/<name>
  category: <문자열>          # 선택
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
- 라우터는 `invocation: manual` 스킬을 사용자가 이름을 지정한 경우에만 고른다. `mentions_keys`로 후보를 제외하지 않는다. `priority`는 비슷한 후보 사이의 동점 판정에만 쓴다.

## CLI: scripts/sync.py

| 호출 | 동작 |
|---|---|
| `uv run scripts/sync.py` | 모든 source를 clone 또는 fetch한 뒤 두 인덱스를 다시 쓴다. |
| `uv run scripts/sync.py --offline` | 네트워크 접근 없이 기존 clone으로 두 인덱스를 다시 쓴다. |

- stdout: source마다 `<id>: <n> skills @ <커밋 7자>`, 마지막에 `total: <n> skills`
- 종료 코드: 데이터 문제는 0을 유지한다. git 명령 실패(clone이 없는데 `--offline`, 네트워크 오류 등)는 예외와 함께 0이 아닌 코드로 끝난다.
- stderr 경고 (모두 `warn:`으로 시작):

| 경고 | 조건 |
|---|---|
| `<source>: include 에 맞는 SKILL.md 없음` | include와 exclude를 적용한 결과가 비었다. |
| `<source>: exclude <glob> 에 맞는 파일 없음` | exclude 패턴 하나가 아무 파일에도 걸리지 않았다. |
| `<SKILL.md 경로>: description 없음` | frontmatter에 description이 없다. |
| `<SKILL.md 경로>: 분야 없음` | 분야를 정하지 못했다. |
| `스킬 id 중복 <id> (<경로1>, <경로2>)` | 같은 id가 두 번 나왔다. |
| `스킬 이름 중복 <name> (<source1>, <source2>)` | 서로 다른 source에 같은 name이 있다. |
| `meta.yaml 에 없는 clone <경로>` | `repo/` 아래 clone이 meta.yaml에 없다. |
