# scripts/

## 범위

이 디렉토리에는 플러그인 공용 스크립트 세 개(`sync.py`, `data_home.py`, `read_sections.py`)와 공용 모듈 열 개(`common.py`, `data_folder_state.py`, `registry.py`, `distribution.py`, `meta_rules.py`, `overrides.py`, `meta_edit.py`, `partial_clone.py`, `doctor.py`, `skill_scan.py`)가 있다. 공용 모듈은 단독으로 실행하지 않는 파일이며 PEP 723 헤더가 없다. 호출 형식, 출력, 종료 코드의 계약은 `../docs/contracts.md`에 있다.

`common.py`가 하는 일:
- 데이터 폴더 결정 `resolve_home()` (`--home`, `DESIGN_ROUTER_HOME`, `~/.design-router` 순서, 링크를 따라감)
- YAML 해석 `parse_yaml()` (해석하지 못하면 언제나 `yaml.YAMLError`나 `ValueError`), YAML 파일 읽기 `read_yaml()` (읽기 오류와 해석 오류를 올림), `load_yaml()` (딕셔너리가 아니거나 읽을 수 없으면 `None`)
- stderr 안내 `warn()`. 앞머리는 부르는 스크립트가 붙인다. sync.py는 `warn:`을 붙이고 data_home.py는 붙이지 않는다.
- source와 스킬 id의 비교용 표기 `id_key()` (`meta_rules.py`의 함수를 그대로 내보낸다)
- 미등록 clone 판정 `is_unknown_clone()`. 폴더 순회는 부르는 스크립트가 한다. 읽을 수 없는 폴더를 만났을 때 sync.py는 알리지 않고 건너뛰고 registry_status.py는 `problems`에 적기 때문이다.
- clone의 YAML을 읽는 `CloneLoader`와, 읽은 값을 글로 바꾸는 `as_line()`. 별칭으로 부풀린 값이 펼쳐지지 않게 한다.
- SKILL.md frontmatter 읽기 `parse_frontmatter()` (BOM으로 시작하는 파일과 깨진 frontmatter의 fallback 포함)
- frontmatter `name`을 스킬 이름으로 쓸 수 있는지 보는 `is_usable_name()`. 안내는 부르는 스크립트가 낸다.
- include, exclude로 SKILL.md를 고르는 `select_skill_files()`와 그 경고 문구 (sync.py와 inspect_clone.py가 함께 쓴다)
- 파일의 실제 경로가 clone 안인지 보는 `is_file_in()`. sync.py가 clone의 파일을 읽기 전에 쓴다.
- 데이터 폴더 경로와 clone의 git 메타데이터가 링크나 common dir을 통해 외부로 나가는지 확인하는 `is_safe_path()`, `is_safe_git_dir()`, `is_safe_clone_path()`.
- Git 진단 문구의 URL 값을 가리는 `redact_url_credentials()`, 단독 URL 표기를 가리는 `redact_url()`, YAML 오류 값 노출을 막는 `yaml_error_summary()`, 원문 바이트를 보존하는 `git_bytes()`, 하위 명령 판별 `git_operation()`, clone Git hook을 끄는 `NO_GIT_HOOKS`, 저장소 경로 환경 변수를 제거하는 `GIT_PATH_ENV`와 `git_environment()`.
- 저장소 주소 비교 `same_address()` (끝의 `/`와 `.git`만 빼고 비교)
- git 실행 `git()`, `git_ok()`. 시간 제한(`timeout`)을 주면 초과할 때 git과 그 자식 프로세스를 모두 끝내고 `GitTimeout`(`git_ok()`는 거짓)으로 알린다. 기본은 제한 없음이다.
- 검사한 커밋을 작업 트리에 푸는 `unpack()`과, 저장소의 속성 파일을 무시하게 하는 `ignore_attributes()`

`data_folder_state.py`가 하는 일: 데이터 폴더 잠금과 모드 판정, `.distributed/` 교체와 복구, 생성 파일 쌍의 게시와 복구, 점검용 `pending_index_write()`와 `pending_dist_swap()`을 맡는다. 생성 파일을 지원하는 reader는 `read_generated()`를 거친다. 목록 파일 내용은 이 모듈에 넣지 않는다.

`registry.py`가 하는 일: `LIST_FILES`, `OVERRIDES_FILE`, `ListError`, `Registry`, `read_list()`, `read_overrides()`, `load_registry()`, `drop_disabled()`를 맡는다. 등록 목록은 모드에 맞게 합치며 같은 source id와 스킬 id(대소문자 무시)는 앞의 것만 남긴다. `meta_rules.is_source_id()`에 맞지 않는 source는 빼고 경고한다. 사용자 모드에서는 `overrides.yaml`로 우선순위와 비활성 상태를 해석한다. 파일 형식 오류는 경로와 모드를 담은 `ListError`로 돌려주고 종료 코드와 안내 문구는 호출자가 정한다.

`distribution.py`가 하는 일: 배포 목록을 처음 받을 때 쓰는 `dist_url()`, `download_dist()`, `write_dist()`, `run_sync()`와 전체 `refresh-dist` 절차, 갱신 실패 기록, 사용자 목록 정리와 커밋을 맡는다. `data_home.py`는 명령행과 설정을 처리하고 이 모듈의 갱신 함수를 호출한다.

`meta_rules.py`가 하는 일: source id의 규칙 `is_source_id()`, URL 인증 정보 검사 `has_url_credentials()`, `meta.yaml` 전체 검증 `meta_problem()`. 처음 찾은 문제의 문구를 돌려주며 파일을 읽거나 쓰지 않는다. 종료는 부르는 스크립트가 정한다. 다른 공용 모듈을 import하지 않는다.

`overrides.py`가 하는 일: `overrides.yaml` 원문의 해석과 형식 확인 `parse_overrides()`, 적힌 id를 등록 목록에 맞추어 source, 스킬, 없는 id로 나누는 `resolve_overrides()`. 파일을 읽거나 쓰지 않는다.

`meta_edit.py`가 하는 일: 사용자 목록 `meta.yaml` 원문의 줄 단위 편집 `edit_meta_text()`. 파일을 읽거나 쓰지 않는다.

`partial_clone.py`가 하는 일: `data_home.py`의 `ensure`가 쓰는 배포 source의 일부 clone 준비 `prepare_requested_sources()`. SKILL.md가 직접 가리키는 스킬 폴더 밖 파일도 함께 받는다. 기존 clone의 origin이 등록된 주소와 다르면 맞춘 뒤 받는다.

`doctor.py`가 하는 일: `data_home.py doctor`가 쓰는 점검 `run_checks()`와 커밋 서명 설정 확인 `signing_on()`. 데이터 폴더를 바꾸지 않는다.

`skill_scan.py`가 하는 일: clone의 커밋 하나를 git 객체로 읽어 악성 신호를 찾는 `scan_commit()`. 규칙, 단계(`STOP`, `REVIEW`), 출력 형식을 모두 여기에 둔다. `sync.py`와 `scan_clone.py`가 쓴다. Git 하위 프로세스도 `common.git_environment()`을 거친다. clone을 바꾸지 않고 네트워크를 쓰지 않는다. 적용할지는 부르는 쪽이 정한다.

`sync.py`가 하는 일:
- 데이터 폴더 결정 (`--home`, `DESIGN_ROUTER_HOME`, `~/.design-router` 순서, 링크를 따라감)
- 데이터 폴더 meta.yaml 읽기
- clone 최신화 (git CLI). 새 커밋을 받아 검사한 뒤 적용한다(`prepare()`). `--check`이면 검사까지만 한다. `--source`이면 지정한 source만 받고, `--keep-going`이면 기존 clone의 fetch 실패와 검사에 걸린 source를 건너뛴다. 주소가 바뀐 source는 origin을 바꾼 뒤 받는다.
- SKILL.md frontmatter, 명령표, `agents/openai.yaml`, 플러그인 매니페스트의 `keywords`와 meta.yaml의 `search_aliases`, 텍스트 파일 내 API 키 이름, 미리보기 파일(`demo/` 아래, 없으면 스킬 디렉토리 바로 아래) 경로 추출
- 설명이 가리키는 같은 source의 다른 스킬(추천 관계 `see_also`) 추출. 상세 인덱스에만 기록한다.
- 데이터 폴더의 `index.yaml`, `routes.yaml` 기록
- stderr 경고
- 최신화 보고(`--report`): 비교 기준과의 source별 변화, 경고 기준선과 새 경고, 다시 인덱싱한 결정성 확인

`data_home.py`가 하는 일:
- 데이터 폴더 결정과 모드 판정 (`status`)
- 사용자 모드 데이터 폴더 준비 (`setup`)
- 배포 사본 갱신과 사용자 목록 정리 (`refresh-dist`). 원격 단계의 실패 시각을 남겨 `--if-stale`이 되풀이하지 않게 한다.
- 필요 시 내려받기 (`ensure`). clone 준비는 `partial_clone.py`에 맡긴다.
- 사용 기록 한 줄 더하기 (`record-usage`)
- 데이터 폴더와 실행 환경의 점검 (`doctor`). 점검은 `doctor.py`에 맡긴다.
- 데이터 폴더 저장소 커밋 (준비, 배포 사본 갱신)

`read_sections.py`가 하는 일: 규칙 문서의 절을 제목으로 찾아 원문을 출력한다. 의존성이 없고 공용 모듈을 import하지 않으며 데이터 폴더에 접근하지 않는다.

이 디렉토리의 범위가 아닌 것:
- 데이터 폴더 `meta.yaml`의 source 편집: 사람이나 managing-design-skills 스킬이 한다. `distribution.py`가 쓰는 사용자 목록 `meta.yaml`은 준비 때의 빈 목록과 배포 사본 갱신 때의 중복 항목 정리, `category_groups` 맞춤뿐이다.
- clone 안의 파일 수정이나 스킬 코드 실행
- 라우팅 판단 (using-design-skills 스킬의 몫)
- 요약 생성용 외부 API 호출

## 불변 조건

- sync.py는 데이터 폴더의 `meta.yaml`을 쓰기 모드로 열지 않는다.
- `index.yaml`, `routes.yaml`의 모든 지원 읽기는 `read_generated()`를 거친다. sync writer, 지원 reader, 배포 사본 교체, 모드 판정은 데이터 폴더의 같은 디렉터리 잠금을 쓴다. pending 복구 기록은 이전 generation 복원 후 지우고, committed 기록은 새 generation을 유지한 뒤 정리한다. 파일 경로와 YAML 내용 계약은 바꾸지 않는다.
- `.distributed/`의 이름은 `swap_dist()`와 그 복구만 바꾼다. 복구는 `.distributed/`가 없을 때만 하며, 되돌리지 못한 이전 사본은 지우지 않는다. 임시 폴더의 이름(`.tmp-dist-*/old`, `new`)은 이전 버전이 남긴 폴더도 되돌리는 약속이므로 바꾸지 않는다.
- `.distributed/`의 파일을 경로로 읽거나 쓸 때는 `locked_home()` 안에서 모드를 다시 확인하고 한다. `home_mode()`가 돌아온 뒤에는 다른 프로세스가 사본을 바꿀 수 있다.
- 잠금 안에서 플러그인 스크립트를 하위 프로세스로 실행하지 않고, 네트워크를 쓰지 않는다. 자식 sync.py는 같은 잠금을 기다리므로 끝나지 않는다. 한 프로세스 안에서 겹친 잠금은 바깥 잠금을 그대로 쓴다.
- 점검 명령은 `locked_home(home, recover=False)` 안에서 `recover=False`인 읽기와 `pending_*` 함수만 쓴다. 이 잠금 안에서 복구하거나 기록하는 함수를 부르면 `RuntimeError`가 난다. 생성 파일을 복구하는 읽기 경로를 쓰지 않는 것은 이 명령뿐이다. 데이터 폴더의 파일 이름, 내용, 수정 시각을 바꾸지 않아야 하므로 쓸 수 있는지는 권한으로만 보고, `.git/index`를 고칠 수 있는 `git status`를 부르지 않는다.
- 같은 입력이면 `index.yaml`, `routes.yaml` 출력 바이트가 같다. `glob`, `os.walk` 결과는 정렬한 뒤 쓴다. 생성 파일 머리말에 실행 경로를 적지 않는다.
- 스킬 항목의 키 순서는 `skill_entry()`의 딕셔너리 리터럴 순서가 곧 출력 순서다. routes 항목은 `route()`의 리터럴 순서다. 순서를 바꾸면 계약이 바뀐다.
- 값이 `None`이거나 빈 리스트인 선택 필드는 기록 직전에 걸러 키를 생략한다.
- 불리언 의미의 frontmatter 값은 `str(v).lower()`로 비교한다. 깨진 frontmatter의 fallback 파서가 모든 값을 문자열로 돌려주기 때문이다.
- source id는 clone 경로로 쓰인다. 등록 목록이나 `meta.yaml`에서 읽은 id로 경로를 만들기 전에 `meta_problem()`이나 `load_registry()`를 거쳐, 규칙에 맞지 않는 id가 데이터 폴더 밖의 경로가 되지 않게 한다.
- sync.py는 `index.yaml`에 기록된 커밋과 다른 커밋을 `scan_commit()`으로 검사하기 전에 작업 트리에 풀거나 인덱싱하지 않는다. 정지 신호가 있으면 `--accept-stops`로 지정한 커밋이 아닌 한 거부한다. `--report --against`로 준 인덱스에 기록된 커밋도 받아들인 커밋으로 본다. 커밋에 없는 파일은 인덱싱에 쓰지 않는다. 스킬 폴더에서 읽을 파일을 더하면 `committed_files()`가 만든 함수로 먼저 확인한다. 커밋을 푸는 곳은 `unpack_source()` 하나이고, 인덱싱하는 `index_pass()`는 `prepare()` 뒤에만 부른다(`--report`의 경고 기준선은 결과를 기록하지 않으므로 예외다).
- 커밋을 작업 트리에 풀다가 실패하면 이미 푼 source까지 기록된 커밋으로 되돌린다(`apply_plan()`).
- 커밋을 작업 트리에 푸는 코드는 `ignore_attributes()`를 먼저 부르고, 이름이 아니라 커밋 id를 쓴다. 검사한 내용과 풀린 내용이 같아야 한다.
- `skill_scan.py`가 커밋을 끝까지 읽지 못하면 `ScanError`를 낸다. 부르는 쪽은 그 커밋을 쓰지 않는다. 발췌는 `shown()`을 거쳐 보이지 않는 문자를 번호로 바꾼 뒤 출력한다.
- 데이터 문제는 `warn:` stderr로 알리고 계속 진행한다. `meta.yaml`을 읽을 수 없거나, 형식이 틀리거나, clone이 없거나, git 명령이 실패하면 `SyncError`로 `main()`까지 올려 `error:` 한 줄과 종료 코드 1로 끝내고 생성 파일을 쓰지 않는다. git 실패를 삼키고 이전 clone으로 계속하지 않는다. 예외는 `--keep-going`에서 내려받는 source의 fetch 실패와, 새 커밋이 검사에 걸린 경우 둘이다. 이때는 경고를 내고 이전 상태로 계속한 뒤 종료 코드 4로 끝낸다. 돌아갈 상태가 없는 source의 처리는 `../docs/contracts.md`의 "CLI: sync.py"에 있다. clone, config, reset, rev-parse, status의 실패는 이 옵션이 있어도 종료 코드 1이다.
- sync.py가 clone에서 실행하는 git은 `--git-dir=.git`을 준다. `.git`이 손상된 clone에서 상위 폴더의 저장소를 찾아 origin을 바꾸거나 `reset --hard`하지 않게 하려는 것이다.
- sync.py는 배포 사본의 `meta.yaml`을 읽을 때만 `locked_home()`을 쓰고 git을 실행하는 동안에는 잠금을 잡지 않는다. 배포 사본은 설치자가 고칠 수 없으므로 그 파일을 읽을 수 없거나 id가 문자열이 아니어도 끝까지 실행한다.
- clone 순회에서 점으로 시작하는 폴더(`.git`, `.distributed`)는 건너뛴다. 사용자 모드에서 배포 사본에 있는 source id의 clone은 미등록 clone으로 경고하지 않는다.
- `overrides.yaml`은 사용자 모드에서만 연다. 작성자 모드에서는 존재 여부를 결과에 반영하지 않는다. sync.py는 이 파일을 읽지 않으며, 설정이 `index.yaml`, `routes.yaml`의 출력에 영향을 주지 않는다. 형식 오류는 종료 코드를 바꾸지 않고, 경고는 프로세스마다 한 번만 낸다.
- 플러그인 폴더에 상태를 쓰지 않는다. 설치와 업데이트 때 새로 복사되기 때문이다. 모든 상태는 데이터 폴더에 둔다.
- 스크립트는 공용 모듈만 import하고 스크립트끼리는 import하지 않는다. 공용 모듈은 이 폴더에 두며 다른 공용 모듈을 import할 수 있다. 스크립트는 import 전에 `sys.dont_write_bytecode = True`를 켜고 공용 모듈이 있는 폴더의 실제 경로(`os.path.realpath(__file__)`에서 계산)를 `sys.path` 앞에 넣어 플러그인 폴더에 `__pycache__`를 남기지 않는다. 스킬 폴더의 스크립트는 자신의 실제 위치에서 세 단계 위의 `scripts/`를 쓰므로 스킬 폴더가 링크여도 동작한다. `data_home.py`는 같은 폴더의 sync.py를 `--offline --home`과 함께 하위 프로세스로 실행한다.
- `data_home.py`와 `distribution.py`의 쓰기는 임시 폴더에서 마친 뒤 이름을 바꿔 반영한다. `setup`은 데이터 폴더와 같은 상위 폴더(쓸 수 없으면 시스템 임시 폴더)에, 배포 사본 교체, 사용자 목록 정리, 일부 clone은 데이터 폴더 안 `.tmp`로 시작하는 폴더에 만든다. 실패하면 임시 폴더를 지우고 기존 상태를 그대로 둔다. 배포 사본 교체는 `data_folder_state.swap_dist()`로만 한다.
- 사용자 목록 정리는 `meta.yaml`을 먼저 바꾸고 두 인덱스를 `data_folder_state.write_generated_pair()`로 게시한다. 게시하는 동안 `.tmp-local-publish`에 새 `meta.yaml`의 내용을 두고, 끝나면 지운다. 이 파일이 남아 있고 내용이 지금의 `meta.yaml`과 같으면 도중에 종료된 정리이므로 다음 `refresh-dist`가 sync로 마친다. 다르면 사용자가 고친 것이므로 표시만 지운다.
- `record-usage`에는 요청 문장, 프로젝트 경로, 파일 이름을 받는 인자를 두지 않는다. 스킬 id와 그룹은 등록 목록에 있는 값만 적어 다른 문장이 기록에 들어가지 않게 한다. 작성자 모드에서는 설정과 관계없이 쓰지 않는다.
- 커밋 서명 설정을 끄는 옵션이나 설정을 git에 넘기지 않는다. 서명 실패는 원인과 해결 안내만 더한다.
- 배포 목록 세 파일은 한 커밋에서 받는다. 형식 version이 맞지 않으면 종료 코드 5로 끝낸다. `setup`은 아무것도 만들지 않고, `refresh-dist`는 `.distributed/checked_at`만 기록한다.
- `ensure`는 인덱스에 기록된 커밋만 받는다. 작성자 모드에서는 내려받지 않는다.
- 잠금, 모드 판정, 배포 사본 교체를 바꿀 때는 `tests/test_dist_swap.py`에서 교체와 읽기를 겹친 실제 프로세스, 단계마다 중단한 교체의 복구, 복구하지 않는 점검을 확인한다. 구현은 `data_folder_state.py`에 둔다.
- 생성 파일 기록을 바꿀 때는 `tests/test_sync_errors.py`에서 쓰기 실패 복구, 프로세스 강제 종료 뒤 지원 reader 복구, 기록 도중 reader 대기를 확인한다. raw 파일 직접 읽기는 이 보장 범위에 포함하지 않는다.
- 원격에 접근하는 git 호출의 시간 제한은 `distribution.py`와 `partial_clone.py`가 쓰는 호출에만 둔다. 일부 clone에서는 `cat-file`, `sparse-checkout`, `checkout`도 없는 객체를 받으므로 이 호출에도 둔다. `GitTimeout`은 `CalledProcessError`이므로 먼저 잡는다. sync.py의 git 호출에는 두지 않는다. 제한이 있는 git은 새 세션에서 실행되므로 Ctrl-C는 `git()`이 받아 git까지 끝낸다.
- 데이터 폴더 커밋은 데이터 폴더 저장소 안에서, 바꾼 파일만 경로를 지정해 한다. push하지 않는다.
- 종료 코드와 `skipped` 이유는 `../docs/contracts.md`의 표와 같아야 한다. 네트워크, 권한 오류의 stderr에는 스크립트의 실제 위치에서 계산한 실행 환경 문서(`../docs/environment.md`)의 절대 경로 안내를 넣는다. 실행 중인 도구는 판별하지 않는다.

## 구현 패턴

- 의존성은 PEP 723 헤더의 `pyyaml>=6` 하나다. 표준 라이브러리로 되는 일에 패키지를 추가하지 않는다. YAML은 `yaml.safe_load`나 `yaml.SafeLoader`를 상속한 loader로만 읽는다.
- 추출 규칙 하나당 작은 함수 하나를 둔다 (`skill_name`, `openai_meta`, `invocation`, `category`, `keywords`, `skill_keywords`, `subcommands`, `mentions_keys`, `see_also`, `demo_file`, `summarize`, `truncate`). `skill_entry()`가 조합하고 `index()`가 source마다 모으며 `route()`가 파생한다. `see_also`는 source의 스킬 이름을 모두 알아야 하므로 `skill_entry()`의 리터럴에는 자리만 두고 `index()`가 채운 뒤 빈 선택 필드를 거른다.
- 분야에서 그룹으로 가는 대응은 `group_map()`이 meta.yaml을 한 번 읽어 만들고 `index()`에 넘긴다. 그룹 없는 분야 경고는 `index_sources()`가 분야마다 한 번만 낸다.
- sync.py는 실행 중에 바뀌는 전역 값을 두지 않는다. 데이터 폴더 경로는 `main()`이 정해 인자로 넘긴다.
- 상수(`SUMMARY_MAX`, `KEY_RE`, `KEY_EXTS`, `distribution.py`의 `DEFAULT_DIST`, `STALE_AFTER`, `RETRY_AFTER`, `common.py`의 `INDEX_VERSION`, `ROUTES_VERSION`, `REMOTE_CHECK_TIMEOUT`, `LIST_FETCH_TIMEOUT`, `CLONE_FETCH_TIMEOUT`, `registry.py`의 `LIST_FILES`)는 모듈 상단에 둔다.
- `data_home.py`의 하위 명령은 `cmd_<이름>` 함수 하나씩이며, 실패는 `distribution.Fail` 예외로 `main()`까지 올린다. 네트워크, 권한, git 오류(종료 코드 4)의 예외는 `distribution.fail()` 하나로 만든다.
- 주석은 코드로 드러나지 않는 이유만 한 줄로, 한국어 문어체로 쓴다.
- sync.py의 YAML 쓰기는 `render()` 하나로 통일한다 (`sort_keys=False`, `allow_unicode=True`, `width=1000`). `data_home.py`는 배포 목록 세 파일을 받은 바이트 그대로 쓰고, 사용자 목록 `meta.yaml`은 `dump_meta()` 하나로 쓴다.

## 테스트 기준

저장소 최상위의 `tests/`에 자동 테스트가 있다. 저장소 최상위에서 `uv run --with 'pyyaml>=6' python -B -m unittest discover -s tests -t .`로 전체를 실행하며, 스크립트를 바꾼 뒤에는 반드시 전체가 통과해야 한다. 테스트는 스크립트를 하위 프로세스로 실행하고, 네트워크와 기본 데이터 폴더, 작성자 데이터 폴더를 쓰지 않는다. 아래 사항 가운데 경계 사례와 data_home.py의 흐름은 테스트가 확인하며, 작성자 데이터 폴더의 수치 비교는 손으로 확인한다. 아래에서 `<플러그인>`은 이 디렉토리의 상위 폴더, 작성자 데이터 폴더는 배포 저장소의 `repo/`다.

sync.py를 바꾼 뒤 확인할 사항:
- 작성자 데이터 폴더에서 `uv run <플러그인>/scripts/sync.py --offline --home <작성자 데이터 폴더>`의 종료 코드가 0이고, 연속 2회 실행 결과의 해시가 같다.
- source clone 경로나 git 메타데이터가 안전하지 않으면 sync와 ensure는 clone을 사용하지 않는다. `.git/commondir`를 거부하고 작업 트리를 바꾸는 Git 호출은 clone 경로를 명시한다. 임시 사용자 목록 정리에서 만든 링크는 지정된 원본 폴더 안의 같은 안전한 clone으로 연결된 경우에만 허용한다.
- 수치를 직전 커밋의 생성 파일과 비교한다: 총 스킬 수, manual 수, impeccable 하위 명령 수(2026-12-05 기준 index 24, routes 23), `see_also`가 있는 스킬 수와 가리킴 수(2026-12-13 기준 122개, 165건).
- `sources: []`인 meta.yaml로 실행하면 종료 코드 0과 source 없는 인덱스 두 개가 나온다.
- 부분 최신화를 바꿀 때는 `tests/test_sync_report.py`에서 지정하지 않은 source의 clone과 인덱스가 그대로인지, `--keep-going`의 종료 코드와 `failed_sources`, 두 옵션이 없을 때 첫 실패에서 끝나는지를 확인한다.
- 커밋을 받거나 적용하는 코드를 바꿀 때는 `tests/test_sync_scan.py`에서 정지 신호가 있는 커밋이 어떤 옵션 조합으로도 적용되거나 인덱싱되지 않는지, 거부한 뒤 clone과 생성 파일이 그대로인지 확인한다.
- 추출 함수를 바꿀 때 확인할 경계 사례:
  - 키워드: 매니페스트는 가까운 폴더 우선, 같은 폴더에서는 `.claude-plugin` 우선, 유효하지 않은 매니페스트 건너뛰기, clone 밖(링크 포함)은 읽지 않음. `search_aliases`는 source 상대 경로가 정확히 일치하는 스킬에만 적용하고, 맞는 경로가 없으면 source별 경고, 정규화와 대소문자 무시 중복 제거, 없으면 키 생략, `argument_hint` 다음 위치, routes.yaml에 없음을 확인한다.
  - 문자열 `"false"`인 `disable-model-invocation`은 `auto`
  - openai.yaml이 없거나 딕셔너리가 아님
  - 명령표 행의 칸 부족
  - 200자 경계 (200자는 그대로, 201자 이상은 199자에 `…`)
  - `test`, `tests` 디렉토리와 중첩 SKILL.md 디렉토리 건너뛰기
  - `category_from_path` 범위 밖이면 분야 없음
  - 추천 관계: 세 경우(백틱, 동사 뒤, 하이픈이 든 독립 토큰), 대소문자 무시, `the`, 토큰 끝의 마침표, 처음 나온 순서와 중복 제거, 자기 자신 제외, 같은 source의 같은 `name`은 먼저 나온 스킬, 다른 source와 등록되지 않은 스킬과 하위 명령의 이름은 무시, 없으면 키 생략, `mentions_keys` 다음 위치, routes.yaml에 없음, 새 경고 없음

skill_scan.py를 바꾼 뒤 확인할 사항:
- 규칙의 글자 목록은 정규식의 모든 갈래를 포함해야 한다. 빠진 갈래는 실행되지 않는다. `test_literals_cover_every_branch`는 표본에 든 갈래만 확인하므로 갈래마다 표본을 둔다.
- 규칙을 더하면 `tests/test_skill_scan.py`에 걸려야 하는 표본과 걸리지 않아야 하는 정상 표현을 함께 더한다. 표본은 실행하지 않는 문자열이고 주소는 `example.invalid`만 쓴다.
- 작성자 데이터 폴더의 clone을 `scan_clone.py`로 검사해 정지 신호가 늘지 않았는지 본다. 기준은 `../docs/engineering-notes.md`의 "커밋 검사와 적용"에 있다.

data_home.py를 바꾼 뒤 확인할 사항:
- 모든 시험은 임시 폴더에서 한다. `DESIGN_ROUTER_HOME`에 임시 데이터 폴더를, `DESIGN_ROUTER_DIST`에 배포 저장소의 임시 복사본(로컬 git 경로)을 지정한다. 기본 경로 `~/.design-router`와 작성자 데이터 폴더를 시험 대상으로 쓰지 않는다.
- `setup` 뒤 `.distributed/`의 세 파일이 배포 원본 커밋의 `repo/` 파일과 같고, clone이 없고, 커밋이 하나다. 준비 중 실패하면 데이터 폴더가 생기지 않는다.
- 배포 원본에 새 커밋이 생기면 `refresh-dist`가 사본을 바꾸고 커밋하며, 사용자 목록의 중복 항목을 뺀다. `--if-stale`은 24시간 안에서는 아무것도 하지 않고, 실패한 뒤 1시간 안에는 원격을 확인하지 않는다.
- `refresh-dist`를 되풀이하는 동안 실행한 다른 명령이 작성자 모드로 판정하지 않고, 사용자 목록 정리를 단계마다 중단해도 다음 sync나 `refresh-dist`가 맞춘다.
- `ensure`가 스킬 폴더만 기록된 커밋으로 받는다(받은 폴더 크기와 HEAD 확인). SKILL.md가 링크나 코드 표기로 가리키는 폴더 밖 파일은 함께 받고 `followed`에 적으며, 폴더와 저장소 밖 경로는 따르지 않는다. 받을 수 없는 커밋이면 `commit_unavailable`로 건너뛴다. 끈 스킬은 `disabled`로 건너뛴다.
- `ensure`가 안전하지 않은 clone 또는 git 메타데이터 경로를 `unsafe_path`로 건너뛰고, sync와 `scan_clone.py`가 검사와 풀기 모두에서 외부 Git 데이터에 접근하거나 파일을 수정하지 않는지 확인한다. `.git/commondir`은 거부하고 `core.worktree`, `GIT_DIR`, `GIT_INDEX_FILE`가 있어도 작업 대상이 clone에 고정되는지 시험한다. clone Git hook은 실행하지 않는다.
- `record-usage`, refresh 상태 파일, 중단된 사용자 목록 정리가 파일 심볼릭 링크를 따라 외부에 쓰지 않는지 확인한다. 복구 marker가 잘못된 YAML이면 원문 값을 오류 출력에 넣지 않고, sync 중 바뀐 marker를 완료한 프로세스가 지우지 않는지, marker가 사라진 뒤 목록이 바뀌면 다시 복구하도록 남기는지도 확인한다.
- `refresh-dist`가 데이터 폴더 자체의 저장소만 커밋하고, 저장소가 없을 때 상위 저장소의 index와 이력을 바꾸지 않는지 확인한다.
- `setup`과 `refresh-dist`가 목록 파일 세 개만 지연 수신하고, UTF-8이 아닌 목록 파일에는 traceback 없이 종료 코드 5를 내는지 확인한다.
- `doctor`를 정상, 기록 중단, 교체 중단, 손상, 빈 폴더, 없는 폴더에서 실행해도 데이터 폴더의 항목, 내용, 수정 시각이 같다.
- 형식 version이 다르면 종료 코드 5다. `setup`은 아무것도 만들지 않고, `refresh-dist`는 `.distributed/checked_at`만 기록하며 그 밖에는 바뀐 것이 없다.

공통:
- `registry_status.py`는 meta.yaml과 index.yaml에서 읽은 source id를 규칙으로 확인하고, index skill 목록과 항목 및 id 형식을 검사한다. 합계와 group은 `id_key()`로 중복 제거해 `registry.py`와 일치시킨다. id 기반 clone과 orphan 폴더 경로는 공용 안전 helper로 검사한 뒤에만 읽는다. 잘못된 항목이 source별 수에 포함되지 않는지, 심볼릭 링크, 외부 경로, 확인할 수 없는 권한에서 HEAD나 폴더 내용을 따라가지 않는지 회귀 테스트로 확인한다.
- 새 테스트는 `tests/test_<이름>.py`로 더하고 `tests/helpers.py`의 도우미를 쓴다. 테스트 프로세스에서 플러그인 스크립트를 import하지 않는다. 명령은 하위 프로세스로 실행하고, 순수 함수(`registry.load_registry`, `meta_edit.edit_meta_text` 등)는 `run_module`로 바이트코드 쓰기를 끈 하위 프로세스에서 import해 시험한다.
- 다른 코드에서 스크립트를 import해 확인했다면 이 디렉토리의 `__pycache__/`를 지운다.
