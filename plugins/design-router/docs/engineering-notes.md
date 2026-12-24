# 엔지니어링 노트

## 저장소별 SKILL.md 위치와 사본

- **증상**: source를 추가했더니 같은 스킬이 수십 번 인덱싱되거나 skill id 중복 경고가 쏟아진다.
- **원인**: 저장소가 에이전트별 배포 사본을 여러 벌 둔다. pbakaus/impeccable은 `.claude/`, `.cursor/` 등 20여 개 사본이 있고, nextlevelbuilder/ui-ux-pro-max-skill은 `cli/assets/skills`에 사본이 있다.
- **대응**: 정규 사본 한 벌만 `include`로 지정한다. impeccable은 `plugin/skills/*/SKILL.md`, ui-ux-pro-max는 `.claude/skills/*/SKILL.md`다. anthropics/skills는 문서, 개발 스킬이 섞여 있어 디자인 스킬을 경로로 하나씩 지정한다(2026-12-05 기준 6개).
- **확인**: `--offline` 실행 후 stderr에 id 중복 경고가 없는지 본다.

## 중첩 스킬

- codeswithroh/tastemaker는 `skills/tastemaker/` 안에 하위 스킬 `ideagram/`이 있어 `include`가 재귀 glob(`skills/**/SKILL.md`)이다.
- 상위 스킬의 API 키 스캔은 자체 SKILL.md를 가진 하위 디렉토리를 건너뛴다. 건너뛰지 않으면 하위 스킬의 키가 상위 스킬에 중복으로 붙는다.

## 깨진 frontmatter

- **증상**: 인덱싱 대상 SKILL.md 중 일부(2026-12-05 기준 9개, MengTo의 3d, illustration 등)는 따옴표 없는 콜론 때문에 YAML 파싱에 실패한다.
- **메커니즘**: `parse_frontmatter`가 실패하면 들여쓰기 없는 `key: value` 줄을 한 줄씩 읽는 fallback으로 넘어간다. fallback은 모든 값을 문자열로 돌려준다.
- **함정**: 불리언 필드를 truthy로 판정하면 문자열 `"false"`도 참이 된다. 불리언 의미의 필드는 반드시 `str(v).lower() == "true"`처럼 문자열로 비교한다.

## 명령표 파서

- 표 헤더를 찾은 뒤 `|`로 시작하지 않는 줄이 나오면 표가 끝난 것으로 본다.
- 셀은 `|`로 나누므로, 설명 안에 `|` 문자가 들어 있으면 칸이 밀린다. 2026-12-05 기준 impeccable 명령표에는 해당하는 행이 없다.
- 구분선 행(`|---|---|`)은 `|-: ` 문자만으로 이루어졌는지로 걸러낸다.

## 매니페스트 키워드

- **메커니즘**: `keywords()`가 스킬 폴더에서 clone 루트까지 올라가며 가장 가까운 매니페스트 하나를 고른다. 저장소 루트에 매니페스트 하나만 둔 저장소는 모든 스킬의 키워드가 같다. Owl-Listener/designer-skills는 플러그인마다 매니페스트가 있어 플러그인 단위로 다르다.
- **함정**: 키워드는 스킬 하나가 아니라 플러그인을 설명하는 값이다. 같은 매니페스트를 쓰는 스킬은 키워드로 구분되지 않는다.
- **함정**: 스킬마다 새 목록을 만들어야 한다. 같은 목록 객체를 여러 스킬에 넣으면 PyYAML이 두 번째부터 별칭(`*id001`)으로 적어 `index.yaml`의 모양이 달라진다.
- **확인**: `--offline` 실행 후 `keywords` 필드를 가진 스킬 수를 직전 커밋과 비교한다(2026-12-23 기준 source 9곳의 155개).

## clone에서 실행하는 git

- **메커니즘**: sync는 clone에서 git을 실행할 때 `--git-dir=.git`을 준다. origin 주소는 `git config --get-all remote.origin.url`로 읽는다.
- **함정**: 이 옵션이 없으면 `.git`이 비었거나 손상된 clone에서 git이 상위 폴더의 저장소를 찾는다. 작성자 모드에서는 배포 저장소, 사용자 모드에서는 데이터 폴더 저장소의 origin이 바뀌고 `reset --hard`로 커밋하지 않은 변경이 사라진다.
- **함정**: `git remote get-url`은 사용자의 `insteadOf` 설정을 적용한 주소를 돌려준다. 이 값을 `meta.yaml`의 `url`과 비교하면 같은 clone도 매번 다르다고 나온다.

## 커밋 검사와 적용

- **메커니즘**: sync는 새 커밋을 git 객체로만 받고(`clone --no-checkout`, `fetch`), `git ls-tree`와 `git cat-file --batch`로 읽어 검사한 뒤 커밋 id로 `reset --hard`한다. `FETCH_HEAD`는 id로 한 번만 바꾸어 읽는다. 검사와 적용 사이에 다른 fetch가 이름의 대상을 바꿀 수 있기 때문이다.
- **함정**: 저장소의 `.gitattributes`는 작업 트리에 풀리는 바이트를 바꾼다. `working-tree-encoding`을 쓰면 검사한 글과 전혀 다른 글이 풀리고, 이 컴퓨터에 설정된 filter를 지정하면 그 명령이 실행된다. `.git/info/attributes`가 우선순위가 가장 높으므로 여기서 모두 끈다. 대소문자만 다른 이름이나 링크로 둔 속성 파일도 막힌다.
- **함정**: git은 파일의 시각과 크기가 `.git/index`의 기록과 같으면 `reset --hard`에서도 다시 쓰지 않는다. 속성을 적용해 이미 풀어 둔 clone은 속성을 꺼도 변환된 내용이 남는다. 그래서 `ignore_attributes()`는 index의 시각을 과거로 돌려 모든 파일의 내용을 비교하게 하고, `unpack()`은 `core.fsmonitor`를 끈다. 이때 변환되어 있던 파일은 고친 파일로 보이므로 `checkout`에는 `--force`가 필요하다. 파일과 index의 시각이 같은 초이면 git이 원래 내용을 비교하므로, 빠르게 실행하는 시험에서는 이 문제가 드러나지 않는다.
- **함정**: YAML의 별칭과 `<<`는 몇백 바이트로도 메모리와 시간을 끝없이 쓰게 할 수 있다. PyYAML의 별칭은 같은 객체를 가리키므로 해석은 빠르지만, 값을 이어 붙이거나 `str()`로 바꾸는 순간 펼쳐진다. clone에서 읽은 값은 `as_line()`으로 바꾼다. `<<`는 해석할 때 펼치는 PyYAML 판이 있으므로 `CloneLoader`가 버린다.
- **함정**: 셸은 NUL, UTF-16 표시, 그림의 머리말(`BM`, `GIF8`, `BZh`)이 있는 파일도 실행한다. 머리 바이트만 보고 글 검사를 건너뛰지 않는다.
- **함정**: shallow clone은 새 커밋을 fetch해도 이전 커밋을 남긴다. `git gc --prune=now` 뒤에도 두 커밋이 남는 것을 git 2.54.0에서 확인했다. 이전 커밋으로 되돌릴 때 네트워크가 필요 없다.
- **함정**: 검사 규칙의 정규식에서 겹치는 반복에는 길이 상한을 두거나 앞을 내다보는 확인(`(?=\w*r)\w+`)을 쓴다. `\w*r\w*`나 역참조를 쓰면 같은 글자가 이어진 파일 하나로 검사가 몇 분 넘게 멈춘다. 걸린 곳마다 줄 번호를 처음부터 세거나, Python 3.12 이하에서 긴 글을 한 번에 NFKC로 바꿔도 같다. `tests/test_skill_scan.py`가 확인한다. Python 3.10을 지원하므로 소유 수량자와 원자 그룹은 쓰지 않는다.
- **확인**: 규칙을 바꾸면 등록된 clone에서 정지 신호가 늘지 않는지 `scan_clone.py`로 본다. 2026-12-24 기준 21개 저장소를 처음부터 검사하면 정지 신호는 2건(MengTo/Skills, pbakaus/impeccable)이고 모두 정상이다.

## MengTo 미리보기 위치

- **증상**: MengTo 스킬 대부분은 `demo/preview.jpg`, `demo/PROMPT.md`를 두지만, 일부(2026-12-05 기준 9개: 3d 6개, web-design 3개. 예: `3d/3d-cloth-material`)는 두 파일을 스킬 디렉토리 바로 아래에 둔다.
- **메커니즘**: `demo_file()`이 `demo/<파일>`을 먼저 찾고, 없으면 `<스킬 디렉토리>/<파일>`을 찾는다. 둘 다 있으면 `demo/` 쪽을 기록한다.
- **확인**: `--offline` 실행 후 `preview` 필드를 가진 스킬 수가 직전 커밋과 같은지 본다(2026-12-05 기준 152개: demo/ 143개, 스킬 루트 9개).

## 실행 시 생기는 부산물

- 여섯 스크립트는 `scripts/`의 공용 모듈(`common.py`, `data_folder_state.py`, `registry.py`, `distribution.py`, `meta_rules.py`, `overrides.py`, `meta_edit.py`, `partial_clone.py`, `doctor.py`, `skill_scan.py`)을 import한다. import 전에 `sys.dont_write_bytecode = True`를 켜므로 플러그인 폴더에 `__pycache__/`가 생기지 않는다. 새 스크립트도 같은 순서를 지킨다.
- 다른 Python 코드에서 플러그인 스크립트나 공용 모듈을 import하면 같은 폴더에 `__pycache__/`가 생긴다. 커밋하지 않도록 확인하고 지운다. 자동 테스트는 `python -B`로 실행하는 `tests/helpers.py`의 `run_module`을 써서 이 문제를 피한다. `data_home.py`는 sync.py를 import하지 않고 하위 프로세스로 실행한다.
- `--offline` 없이 실행하면 모든 source를 fetch하고 새 커밋을 검사하므로 시간이 걸리고 upstream 변경이 index.yaml에 섞인다. 추출 규칙만 확인할 때는 `--offline`을 쓴다.

## 데이터 폴더 링크

- **증상**: 작성자 컴퓨터에서 `data_home.py status`의 `home`이 `~/.design-router`가 아니라 저장소의 `repo/` 경로로 나온다.
- **메커니즘**: 모든 스크립트는 데이터 폴더 경로를 링크를 따라간 실제 경로로 바꿔 쓴다. 작성자는 `~/.design-router`를 저장소의 `repo/`를 가리키는 링크로 두므로, 출력과 인덱스 재생성 안내에는 실제 경로가 나온다.
- **함정**: 작성자 데이터 폴더는 별도 git 저장소가 아니라 배포 저장소 작업 트리 안의 폴더다. `git -C <데이터 폴더>` 명령은 배포 저장소를 대상으로 하므로, 커밋에는 반드시 경로를 지정해 등록 파일만 담는다.

## 일부 clone

- **메커니즘**: `data_home.py ensure`는 배포 사본 source를 `git clone --filter=blob:none --depth 1 --no-checkout`으로 받고, 기록된 커밋이 없으면 그 커밋만 fetch한 뒤, `sparse-checkout`(no-cone)으로 스킬 폴더만 펼쳐 기록된 커밋으로 checkout한다. 데이터 폴더 안 `.tmp-clone-` 임시 폴더에 받은 뒤 이름을 바꾸며, 다른 실행이 먼저 끝냈으면 그 clone을 이어서 쓴다.
- **함정**: 일부 clone은 스킬 폴더만 작업 트리에 있다. 이런 clone에 sync를 실행하면 include glob이 펼쳐진 파일만 보고 스킬 수를 줄여 기록한다. 그래서 작성자 데이터 폴더에는 일부 clone을 만들지 않는다. `ensure`는 작성자 모드에서 내려받지 않으며, 작성자 데이터 폴더에 `.distributed/`를 만들면 사용자 모드로 바뀌므로 만들지 않는다.
- **확인**: 사용자 모드 시험은 임시 데이터 폴더(`DESIGN_ROUTER_HOME`)와 로컬 배포 원본(`DESIGN_ROUTER_DIST`)으로 하고, 받은 폴더의 크기와 `git rev-parse HEAD`가 기록된 커밋인지 본다.

## 사용자 목록 정리

- `refresh-dist`가 사용자 목록에서 중복 항목을 빼면 `meta.yaml`을 줄 단위로 고친다. 뺀 항목과 그 바로 위의 주석 줄만 지우고, 남은 항목의 주석과 서식, 파일 앞의 주석 블록은 그대로 둔다. `category_groups` 블록은 배포 사본의 원문으로 바꾼다.
- 정리는 임시 폴더에서 sync까지 성공한 뒤에 반영한다. 임시 폴더에는 남은 source의 clone을 가리키는 링크를 두어 sync가 읽게 한다. sync는 추적 파일이 HEAD와 다른 clone만 커밋의 내용으로 다시 풀고, 그 밖에는 clone을 바꾸지 않는다.

## 변경 확인 체크리스트

`<플러그인>`은 플러그인 폴더, `<데이터 폴더>`는 확인할 데이터 폴더다.

1. `uv run <플러그인>/scripts/sync.py --offline --home <데이터 폴더>` 실행, 종료 코드 0 확인
2. stdout의 source별 스킬 수를 직전 커밋과 비교
3. stderr 경고 확인 (2026-12-05 기준 작성자 데이터 폴더의 정상 상태 경고는 `state-machine` 이름 중복 한 건)
4. 한 번 더 실행해 `shasum <데이터 폴더>/index.yaml <데이터 폴더>/routes.yaml` 결과가 같은지 확인
5. `git -C <데이터 폴더> diff --stat -- index.yaml routes.yaml`로 생성 파일 변경 범위가 의도와 맞는지 확인
