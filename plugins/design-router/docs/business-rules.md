# 도메인 규칙

## 용어

- **source**: 수집 대상 저장소 하나. 식별자는 `<owner>/<repo>`이며 데이터 폴더 안의 clone 경로 `<owner>/<repo>/`와 같다.
- **skill**: source 안의 SKILL.md 하나. 식별자는 `<source.id>/<name>`이다. `name`은 frontmatter `name`이며, 없으면 SKILL.md가 있는 디렉토리 이름이다.
- **category(분야)**: 스킬이 속한 분야. 저장소마다 고유 명칭을 그대로 쓴다. 그래서 `web-design`(MengTo)과 `ui-design`(Owl-Listener, jakubkrehel 등)처럼 비슷한 분야가 다른 이름으로 공존한다.
- **group(공통 그룹)**: 여러 저장소의 분야를 묶은 공통 분류. 라우터가 후보를 좁히는 기준이다.
- **invocation**: `auto`는 라우터가 자동으로 고를 수 있는 스킬, `manual`은 사용자가 이름을 지정했을 때만 쓰는 스킬이다.
- **subcommand**: 스킬 하나 안의 하위 명령 (예: impeccable의 `typeset`, `polish`). 라우팅 단위가 스킬보다 작아지는 경우다.
- **데이터 폴더**: `meta.yaml`이 있는 폴더. 등록 목록, 인덱스, clone을 담는다. 위치와 구성은 `contracts.md`의 "데이터 폴더"에 있다.
- **작성자 모드, 사용자 모드**: 데이터 폴더에 `.distributed/`가 없으면 작성자 모드(배포 목록의 원본), 있으면 사용자 모드(다른 설치자의 데이터 폴더)다.
- **배포 목록**: 배포 저장소 main 브랜치의 `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`. 작성자가 관리한다.
- **배포 사본**: 사용자 모드 데이터 폴더의 `.distributed/`에 받아 둔 배포 목록.
- **사용자 목록**: 사용자 모드 데이터 폴더 최상위의 `meta.yaml`, `index.yaml`, `routes.yaml`. 사용자가 managing-skills로 직접 추가한 저장소만 담는다.

## 데이터 폴더 모드

- 작성자 모드는 모든 source의 전체 clone을 가진다. sync는 인덱스 전체를 다시 만들고, managing-skills는 등록 변경을 커밋한다. push는 사용자가 한다. 라우터는 데이터 폴더를 읽기만 하며 내려받지 않는다.
- 사용자 모드는 배포 사본과 사용자 목록 두 목록을 함께 쓴다. clone 폴더(`<owner>/<repo>/`)는 두 목록이 함께 쓴다. 사용자 목록의 clone은 managing-skills가 추가할 때 받은 전체 clone이고, 배포 사본의 clone은 필요 시 내려받은 일부 clone이다.
- 데이터 폴더가 없으면 두 스킬 가운데 어느 쪽을 불러도 처음 준비를 진행한다. 확인은 한 번이며, 처음에는 배포 목록 파일 세 개만 받는다. 경로에 무언가 있는데 `meta.yaml`이 없으면 데이터 폴더가 아니라고 알리고 아무것도 바꾸지 않는다.

## 두 목록의 우선순위

- 같은 source id가 배포 사본과 사용자 목록에 모두 있으면 배포 사본이 이긴다. 검색, 상세 보기, 내려받기, 현황 집계 모두 배포 사본의 항목을 쓴다.
- 배포 사본을 갱신할 때 사용자 목록에서 배포 사본과 같은 id의 항목을 뺀다. 그 저장소의 clone은 지우지 않는다(배포 사본이 이어서 쓴다). 사용자 목록 세 파일에 커밋하지 않은 변경이 있거나 sync가 실패하면 이 정리를 건너뛰고 이유를 알린다. 정리를 미루는 동안에도 검색은 배포 사본만 쓰므로 결과가 틀리지 않는다.
- 사용자 목록의 `category_groups`는 배포 사본을 따른다. 처음 준비 때 복사하고, 배포 사본을 갱신할 때 다르면 덮어쓴다. 사용자 목록에서 그룹을 따로 바꾸는 기능은 없다.
- 사용자는 배포 사본의 source를 제거하거나 숨길 수 없다. managing-skills의 제거는 사용자 목록의 source만 다루며, 배포 사본의 source를 지정하면 거부하고 배포 목록은 작성자가 관리한다고 알린다.
- 사용자 모드의 추가는 배포 사본에 이미 있는 source를 거부한다. 새 분야를 만들지 않으며, 분야는 `category` 하나로 정한다. 대응표에 이미 있는 분야 이름 가운데 맞는 것을 고르고, 맞는 것이 없으면 `general`을 쓴다. `category_from_path`는 쓰지 않는다(저장소 폴더 이름이 새 분야가 되기 때문이다).

## 배포 사본 갱신

- 라우터는 사용자 모드에서 시작할 때 마지막 확인 시각(`checked_at`, 없으면 `fetched_at`)이 24시간보다 오래되었으면 묻지 않고 갱신한다. managing-skills의 최신화는 나이와 관계없이 먼저 갱신한 뒤 사용자 목록의 source를 최신화한다.
- 최신 커밋이 받아 둔 커밋과 같고 사본을 읽을 수 있으면 확인 시각만 고치고 커밋하지 않는다. 다르면 세 파일을 그 커밋에서 받아 통째로 바꾸고, 사용자 목록을 정리한 뒤 바꾼 파일만 커밋한다.
- 받은 목록의 형식 version이 플러그인이 읽을 수 있는 값과 다르면 사본을 바꾸지 않고 플러그인 업데이트를 안내한다.
- 네트워크 오류 등으로 실패하면 기존 사본으로 계속하고 결과 보고에 실패를 적는다.

## 필요 시 내려받기

- 사용자 모드에서 라우터가 실행하려고 고른 스킬, 또는 미리보기를 보려는 스킬의 SKILL.md가 없거나 그 clone이 기록된 커밋이 아니면 내려받는다. 확인 없이 진행하고 결과 보고에 적는다.
- 받는 범위는 그 스킬의 폴더다. 같은 저장소에서 여러 스킬을 쓰면 폴더를 더한다. SKILL.md가 스킬 폴더 밖의 파일을 상대 경로로 참조하면 그 경로도 더해 받는다.
- 받는 커밋은 인덱스에 기록된 `commit`이다. 그 커밋을 받을 수 없으면(원본 저장소에서 사라짐) 그 스킬은 쓰지 않고 다음 후보로 넘어가며, 결과 보고에 이유를 적고 목록 갱신을 안내한다. 최신 내용으로 대신하지 않는다. 네트워크 오류도 같은 방식으로 건너뛴다.
- 이미 받은 clone이 다른 커밋이면 기록된 커밋으로 맞춘다. 사용자 목록의 전체 clone은 맞추지 않는다(managing-skills가 관리한다).
- 작성자 모드에서는 내려받지 않는다. clone이 없으면 건너뛰고 sync를 안내한다.

## 수집 규칙

- 한 source에서 인덱싱하는 SKILL.md는 `include` glob에 걸리고 `exclude` glob에 걸리지 않는 파일이다. 둘 다에 걸리면 제외한다.
- 저장소가 배포용 사본(에이전트별 디렉토리 등)을 여러 벌 두면 정규 사본 한 벌만 `include`로 고른다. 같은 스킬이 두 번 인덱싱되면 안 된다.
- MengTo/Skills에서 `game-development`, `game-combat`, `codex`, `workflow` 범주를 제외한다. 영상(`video-editing`, `procedural-film`, `media`), `3d`, `illustration`은 웹 3D 히어로나 일러스트 제작에 쓰일 수 있어 유지한다.
- 스킬 파일 없이 원격 레지스트리만 제공하는 저장소는 수집 대상이 아니다.
- skill id는 전역에서 유일해야 한다. `name`은 source가 달라도 겹칠 수 있으며(2026-12-05 기준으로 `state-machine`이 jakubkrehel과 Owl-Listener에 있음), 라우팅과 참조는 반드시 id로 한다.

## 분야 결정

1. source에 `category_from_path`(0부터 세는 정수)가 있으면, 저장소 루트 기준 스킬 디렉토리 경로를 `/`로 나눈 segment 중 그 번호의 값을 분야로 쓴다. 이때 `category`는 무시한다.
   - MengTo/Skills: `agent-skills/<category>/<skill>`이므로 1
   - Owl-Listener/designer-skills: `<plugin>/skills/<skill>`이므로 0
2. `category_from_path`가 없으면 `category` 값을 쓴다.
3. 둘 다 없거나, 번호가 음수이거나 segment 개수 이상이면 분야를 비운다.

`general`(ConardLi/garden-skills, anthropics/skills)은 글, 이미지, 웹, 브랜드가 섞인 source에 붙인 값이라 후보를 좁히지 못한다.

## 공통 그룹

- meta.yaml `category_groups`의 대응표로 분야를 그룹에 넣는다. 분야 이름은 그대로 두고 그룹을 별도 필드로 붙인다.
- 한 분야는 한 그룹에만 속한다. 두 그룹에 적혀 있으면 meta.yaml에서 먼저 나온 그룹을 쓴다.
- 대응표에 없는 분야의 스킬은 그룹 없이 인덱싱된다. 라우터가 그룹으로 거르면 이 스킬은 빠지므로, 새 분야가 생기면 바로 대응표에 넣는다.
- 분야가 없는 스킬은 그룹도 없다.

그룹 이름과 그룹별 분야 목록은 데이터 폴더 `meta.yaml`(사용자 모드에서는 배포 사본 `meta.yaml`)의 `category_groups`가 정한다. 그룹별 스킬 수는 등록 현황(managing-skills 스킬의 현황 동작)으로 확인한다.

`general` 그룹은 성격이 섞인 스킬이므로, 라우터가 그룹으로 후보를 거를 때도 함께 후보에 넣는다.

## 자동 호출 판정

다음 중 하나라도 해당하면 `manual`, 아니면 `auto`다.
- frontmatter `disable-model-invocation` 값을 문자열로 바꿔 소문자로 만든 결과가 `true`다.
- `agents/openai.yaml`의 `policy.allow_implicit_invocation` 값을 문자열로 바꿔 소문자로 만든 결과가 `false`다.

문자열 `"false"`인 `disable-model-invocation`은 `auto`다. `user-invocable: true`는 사용자가 직접 호출할 수 있다는 뜻일 뿐 자동 호출을 막지 않으므로 `auto`다. 2026-12-05 기준으로 `manual`은 emilkowalski 5개, jakubkrehel 7개다.

`manual` 스킬은 라우팅 후보 목록에서 빠지지 않는다. 라우터는 사용자가 이름을 지정한 경우에만 고른다.

## 하위 명령

- SKILL.md 본문에서 첫 칸이 `Command`(대소문자 무시)이고 `Description` 열이 있는 표를 명령표로 본다.
- 명령 이름은 첫 칸의 backtick을 벗긴 뒤 첫 단어다. `` `generate [n] [action] [element]` ``는 `generate`가 된다.
- 칸 수가 헤더보다 적은 행은 버린다.
- 상세 인덱스에는 표의 모든 행을 남긴다. 라우팅 인덱스에서는 설명에 `deprecated`(대소문자 무시)가 들어간 명령을 뺀다. 폐기된 별칭으로 라우팅하지 않기 위해서다. 2026-12-05 기준으로 impeccable은 24개 중 `craft`를 뺀 23개가 라우팅 대상이다.

## 요약

- `agents/openai.yaml`의 `interface.short_description`이 있으면 그대로 쓴다.
- 없으면 description의 첫 문장을 쓴다. 첫 문장은 처음으로 `.`, `!`, `?` 뒤에 공백이 오거나 문자열이 끝나는 지점까지다. `v1.2`처럼 문장 부호 뒤에 공백이 없으면 끊지 않는다. 끊을 지점이 없으면 description 전체를 쓴다.
- 결과가 200자를 넘으면 앞 199자에 `…`를 붙여 정확히 200자로 만든다. 하위 명령 요약에도 같은 규칙을 적용한다.

## API 키 언급

- 스킬 디렉토리 아래 텍스트 파일(`.md .py .js .mjs .cjs .ts .sh .yaml .yml .json .toml`)에서 `\b[A-Z][A-Z0-9_]*_API_KEY\b`에 걸리는 이름을 모아 정렬하고 중복을 없앤다.
- `test`, `tests`, `node_modules` 디렉토리와 자체 SKILL.md를 가진 하위 디렉토리(별도 스킬)는 건너뛴다.
- 이 값은 필수 키 목록이 아니다. 선택 키(예: tastemaker의 `PIXABAY_API_KEY`는 키 없이도 동작)와 대체 키(예: ui-ux-pro-max `design`은 공급자별 키 5개 중 하나만 있으면 됨)가 섞여 있다. 라우터는 이 값으로 후보를 제외하지 않고, 스킬을 고른 뒤 키가 필요할 수 있다고 안내하는 데만 쓴다. 라우터(using-design-skills)는 키가 필요한 호출을 요청이 허용하지 않는 한 하지 않고, 건너뛴 부분을 보고한다.

## 우선순위

- source 단위 정수이며 생략하면 0이다. 값이 클수록 우선한다.
- 라우터가 비슷한 후보 여럿을 두고 고를 때만 동점 판정에 쓴다. 설명 적합도보다 앞서지 않는다.
- 2026-12-05 기준으로 모든 source가 0이다.

## 미리보기

`preview.jpg`와 `PROMPT.md`를 각각 `demo/` 아래에서 먼저 찾고, 없으면 스킬 디렉토리 바로 아래에서 찾아 그 경로를 기록한다. 두 곳에 모두 있으면 `demo/` 쪽을 기록하고, 둘 다 없으면 필드를 생략한다. 스타일을 시각적으로 고르는 요청에 쓴다. 2026-12-05 기준으로 MengTo 스킬 152개가 두 파일을 갖는다.
