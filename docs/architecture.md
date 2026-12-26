# 아키텍처

## 구성 요소

| 구성 요소 | 역할 | 의존 방향 |
|---|---|---|
| `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json` | 마켓플레이스 `design-router`. 플러그인 `design-router` 하나를 상대 경로 `./plugins/design-router`로 가리킨다. Claude Code는 앞 파일을, Codex는 두 파일을 읽는다. | 플러그인 폴더 |
| `plugins/design-router/` | 플러그인 폴더. `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`(같은 이름, 설명, 저장소 주소, `version` 없음), 두 스킬, 스크립트, 실행 중에 읽는 규칙 문서(`docs/`)를 담는다. 설치하면 각 도구가 자기 캐시로 복사하므로 상태를 쓰지 않고, 폴더 밖의 파일을 참조하지 않는다. | 없음 |
| 데이터 폴더의 `meta.yaml` | 수집할 source 목록과 source별 수집, 분야, 우선순위, 스킬별 검색어 설정, 분야를 묶는 공통 그룹 대응표. 사람이나 managing-design-skills 스킬이 편집한다. 작성자의 데이터 폴더는 `repo/`다. | 없음 (입력) |
| `plugins/design-router/scripts/sync.py` | 데이터 폴더의 meta.yaml을 읽어 clone을 최신화하고 두 인덱스를 생성한다. 새 커밋은 악성 신호를 검사한 뒤에 적용한다. `--check`이면 검사 결과만 낸다. `--source`로 받을 source를 고르고, `--keep-going`이면 받지 못했거나 검사에 걸린 source를 이전 상태로 둔 채 계속한다. `--report`이면 최신화 판정 자료를 JSON으로 낸다. | meta.yaml, clone, git CLI, PyYAML |
| `plugins/design-router/scripts/`의 공용 모듈 | 단독으로 실행하지 않는 파일 열 개다. `common.py`는 YAML, 일반 파일을 링크 없이 여는 함수, 경로와 git 메타데이터 심볼릭 링크 검사, frontmatter, SKILL.md 선택, git 실행을 맡는다. `data_folder_state.py`는 잠금과 모드 판정, 생성 파일 쌍과 `.distributed` 교체 및 복구를 맡는다. `registry.py`는 목록과 사용자 설정 해석, `distribution.py`는 배포 사본 초기 준비와 전체 갱신 절차를 맡는다. `meta_rules.py`는 source id와 Git URL 규칙 및 `meta.yaml` 검증, `overrides.py`는 사용자 설정 원문 해석, `meta_edit.py`는 `meta.yaml` 줄 단위 편집, `partial_clone.py`는 일부 clone 준비, `doctor.py`는 점검, `skill_scan.py`는 악성 신호 검사를 맡는다. import해도 `__pycache__`를 남기지 않는다. | PyYAML, git CLI |
| `plugins/design-router/scripts/data_home.py` | 데이터 폴더 명령행, 사용자 모드 처음 준비, 필요 시 내려받기, 사용 기록을 맡는다. 배포 사본 갱신은 `distribution.py`에 위임한다. 처음 준비와 갱신은 배포 저장소를 blob:none 부분 clone해 목록 세 파일만 읽는다. `doctor`는 데이터 폴더와 실행 환경을 읽기 전용으로 점검한다. 두 스킬이 함께 쓴다. | 데이터 폴더, distribution.py, sync.py(하위 프로세스), git CLI, 배포 저장소, 등록 저장소 |
| `plugins/design-router/scripts/read_sections.py` | 규칙 문서의 절을 제목으로 찾아 원문을 출력한다. 두 스킬이 필요한 절을 읽을 때 쓴다. 공용 모듈을 import하지 않고 데이터 폴더에 접근하지 않는다. | 없음 |
| 데이터 폴더의 `<owner>/<repo>/` | source별 clone. 작성자 모드는 전체 shallow clone(upstream 미러, git 미추적), 사용자 모드의 배포 사본 source는 스킬 폴더만 펼친 일부 clone이다. | GitHub 원격 저장소 |
| 데이터 폴더의 `index.yaml` | 스킬별 상세 메타데이터 (생성 파일) | sync.py가 기록 |
| 데이터 폴더의 `routes.yaml` | 라우터가 먼저 읽는 축약 인덱스 (생성 파일) | sync.py가 기록 |
| 데이터 폴더의 `.distributed/` | 사용자 모드에만 있는 배포 사본. 배포 저장소 main의 `repo/` 세 파일을 한 커밋에서 받은 것과 출처 기록 `source.yaml`. | distribution.py가 기록 |
| 데이터 폴더의 `overrides.yaml` | 사용자 모드의 설정. 끌 스킬, 우선순위, 사용 기록 여부를 적는다. 등록 목록을 읽을 때 적용하며 두 인덱스에는 영향을 주지 않는다. | 없음 (입력) |
| 데이터 폴더의 `usage.jsonl` | 사용자가 켰을 때만 쌓이는 사용 기록. 커밋하지 않는다. | data_home.py가 기록 |
| `plugins/design-router/skills/managing-design-skills/` | source 추가, 제거, 최신화, 현황과 사용자 설정, 점검. 저장소를 악성 검사하고 분석해 meta.yaml 항목을 만들고, 확인을 한 번 받은 뒤 sync를 실행하고 데이터 폴더에 커밋한다. 이름으로 부를 때만 동작한다. 보조 스크립트 3개를 포함한다. | 데이터 폴더, sync.py, data_home.py, git CLI, GitHub |
| `plugins/design-router/skills/using-design-skills/` | 라우터. 사용자가 직접 부르면 디자인 요청에 맞는 등록 스킬 여러 개를 골라 조합하고(조사, 만들기, 다듬기, 점검) clone 안의 SKILL.md를 따라 실행한다. `scripts/find_skills.py`가 두 인덱스에서 후보와 상세를 읽는다. 제작 요청은 시안을 만든 뒤 `scripts/render_compare.py`로 비교 틀의 JSON만 바꾸고, 선택을 받은 뒤 최종 디자인을 만든다. | 데이터 폴더, data_home.py, 플러그인 `docs/`, `assets/compare.html` |
| 플러그인 `docs/` | 실행 중에 읽는 규칙 문서. 스킬은 절 제목으로 필요한 절만 읽는다. `environment.md`는 필요한 도구, 증상과 해결, Codex 권한 설정을, `first-setup.md`는 처음 준비의 확인 문구와 절차를 담는다. | 없음 |
| `plugins/design-router/skills/using-design-skills/assets/compare.html` | 시안 비교 페이지 틀. `render_compare.py`가 데이터 블록만 바꾸어 시안 폴더에 쓴다. 외부 자원을 읽지 않는다. | 없음 |
| `tests/` | 자동 테스트. 표준 라이브러리 `unittest`로 스크립트를 하위 프로세스로 실행해 출력, 종료 코드, 쓴 파일을 확인한다. 플러그인 폴더 밖에 있어 설치되지 않는다. | 플러그인 스크립트, uv, git CLI |
| `.github/workflows/test.yml` | main에 push하거나 PR을 열면 Ubuntu와 macOS에서 자동 테스트, `CLAUDE.md`와 `AGENTS.md`의 일치, `__pycache__` 유무를 확인한다. 작성자 데이터 폴더의 sync는 실행하지 않는다. | `tests/` |

선언 파일(meta.yaml)과 생성 파일(index.yaml, routes.yaml)은 `package.json`과 lock 파일처럼 분리되어 있다. 사람과 managing-design-skills 스킬은 선언 파일만 고치고, 생성 파일은 sync 실행으로만 바뀐다.

데이터 폴더의 위치, 모드, 구성은 `plugins/design-router/docs/contracts.md`의 "데이터 폴더"에, 두 목록의 우선순위와 필요 시 내려받기 규칙은 `plugins/design-router/docs/business-rules.md`에 있다.

## sync 실행 흐름

1. 데이터 폴더를 정하고(`--home`, `DESIGN_ROUTER_HOME`, `~/.design-router` 순서, 링크를 따라감) 그 폴더의 `meta.yaml`을 읽는다. 형식이 틀리면 내려받거나 쓰기 전에 종료 코드 1로 끝낸다.
2. source마다 적용할 커밋을 정하고 검사한다. clone 경로나 git 메타데이터가 안전하지 않으면 해당 source를 사용하지 않는다. 작업 트리를 바꾸는 Git 호출은 clone 경로로 작업 트리를 고정한다.
   1. `--offline`이 아니면 clone이 없을 때 `git clone --depth 1 --no-checkout --branch <branch>`, 있을 때 `git fetch --depth 1 origin <branch>`로 새 커밋을 git 객체로만 받고, clone을 `index.yaml`에 기록된 커밋에 맞춘다. clone의 origin이 `url`과 다르면 바꾼 뒤 받는다. `--source`가 있으면 지정한 source만 받는다.
   2. 적용할 커밋이 기록된 커밋과 다르면 `skill_scan.py`로 검사한다. 정지 신호가 있으면 아무것도 적용하지 않고 끝낸다. `--keep-going`이면 그 source만 이전 상태로 두고 계속한다(돌아갈 상태가 없는 경우는 `plugins/design-router/docs/contracts.md`의 "CLI: sync.py").
   3. 모든 source의 확인이 끝나면 커밋 id로 `git reset --hard`를 실행해 작업 트리에 푼다. 저장소의 `.gitattributes`는 적용하지 않는다. `--check`이면 이 단계 전에 결과를 내고 끝낸다.
3. source마다 다음을 순서대로 수행한다.
   1. clone의 `HEAD` 커밋을 기록한다.
   2. `include` glob 결과에서 `exclude` glob 결과를 빼고 정렬해 SKILL.md 목록을 만든다.
   3. SKILL.md마다 frontmatter, 본문 명령표, `agents/openai.yaml`, 가장 가까운 플러그인 매니페스트의 `keywords`, `meta.yaml`의 경로별 `search_aliases`, 스킬 디렉토리 아래 텍스트 파일, 미리보기 파일(`demo/` 아래, 없으면 스킬 디렉토리 바로 아래)을 읽어 스킬 항목 하나를 만든다.
   4. source의 스킬 항목을 모두 만든 뒤, 각 설명이 가리키는 같은 source의 스킬을 `see_also`로 채운다.
   5. 같은 스킬 항목에서 routes 항목 하나를 파생한다.
4. 데이터 폴더의 clone 중 meta.yaml에 없는 디렉토리를 찾아 경고한다. 점으로 시작하는 폴더는 건너뛰고, 사용자 모드에서는 배포 사본에 있는 source의 clone도 경고하지 않는다.
5. 데이터 폴더 잠금을 얻고 두 생성 파일, 기존 내용의 사본, 복구 기록을 준비한다. `index.yaml`(version 2)과 `routes.yaml`(version 1)을 차례로 쓴 뒤 복구 기록을 완료 상태로 바꾼다. 기록 중 오류가 나면 기존 쌍을 복구한다. 프로세스가 기록 도중 끝나면 다음 지원 reader가 잠금을 얻은 뒤 기존 쌍을 복구하고 반환한다. 동시에 읽는 지원 reader는 기록이 끝날 때까지 기다린다.
6. 지원 reader는 `data_folder_state.py`의 `read_generated()`를 사용한다. `registry.py`의 `load_registry()`는 검색과 준비에서 쓰며, `sync.py --report`와 `registry_status.py`도 생성 파일을 `read_generated()`로 읽는다. 생성 파일을 직접 읽는 외부 호출은 보장 범위에서 제외한다. `.distributed` 교체와 복구는 `data_folder_state.py`가 맡고, 전체 최신화 절차는 `distribution.py`가 잠금 규칙을 지켜 수행한다.

stdout에는 source별 스킬 수와 커밋, 마지막에 총 스킬 수를 출력한다. 경고는 stderr로 내보내며 종료 코드는 0을 유지한다. `meta.yaml`을 읽을 수 없거나 형식이 틀리거나, 받지 않는 source의 clone이 없거나, 새 커밋에 정지 신호가 있거나, git 명령이 실패하면 원인을 `error:` 한 줄로 알리고 종료 코드 1로 끝내며 두 생성 파일을 쓰지 않는다. `--keep-going`에서 기존 clone이 있는 source를 받지 못했거나 새 커밋이 검사에 걸렸으면 두 생성 파일을 쓴 뒤 종료 코드 4로 끝낸다. 모르는 옵션은 종료 코드 2다. 사용자 모드에서 sync는 사용자 목록만 다루고 배포 사본은 다시 만들지 않는다.

## 경계

- sync가 네트워크에 접근하는 경로는 git clone과 fetch뿐이다. `--offline`에서는 네트워크에 접근하지 않는다.
- data_home.py는 작성자 모드에서 네트워크에 접근하지 않는다. 그 밖에는 배포 저장소의 최신 커밋 확인과 받기, 등록 저장소의 일부 clone에 네트워크를 쓴다. 이 git 호출에는 시간 제한이 있다.
- sync는 clone 안의 파일을 읽기만 한다. 스킬의 스크립트나 코드를 실행하지 않는다.
- sync가 쓰는 파일은 데이터 폴더의 `index.yaml`, `routes.yaml`, 그 쌍의 복구 기록과 임시 사본, 그리고 clone 디렉토리(git 명령)뿐이다.
- using-design-skills는 작성자 모드에서 데이터 폴더를 읽기만 한다. 사용자 모드에서 데이터 폴더에 쓰는 것은 data_home.py를 거친 배포 사본 갱신, 필요 시 내려받기, 사용자가 켠 사용 기록뿐이다. 결과물은 스킬을 부른 대상 프로젝트에 만들고, 등록 스킬의 스크립트는 데이터 폴더 밖의 임시 복사본에서 실행한다.
- 스킬은 실행 중에 플러그인 폴더 안의 스크립트와 규칙 문서만 읽는다. 저장소의 `docs/`, `CLAUDE.md`, `repo/AGENTS.md`는 개발용이다.

## 외부 의존성

- git CLI
- `uv` (PEP 723 인라인 의존성 설치와 실행)
- Python 3.10 이상, PyYAML 6 이상
- 데이터 폴더 meta.yaml에 등록한 GitHub source 저장소
- 사용자 모드: 배포 저장소 `https://github.com/skitttles-berry/design-router.git`의 main 브랜치 (`DESIGN_ROUTER_DIST`로 바꿀 수 있음)
