# 규칙

## 생성 파일

- `repo/index.yaml`과 `repo/routes.yaml`은 `plugins/design-router/scripts/sync.py`만 기록한다. 손으로 고친 내용은 다음 sync에서 사라진다.
- sync는 두 생성 파일을 데이터 폴더 잠금과 복구 기록으로 함께 게시한다. 지원 reader는 `data_folder_state.py`의 `read_generated()`를 사용해 같은 잠금 아래 두 파일을 읽고, 기록 중 종료된 sync가 있으면 이전 쌍을 복원한 뒤 반환한다. 개별 파일을 직접 읽는 호출은 동시성 보장 범위에 포함하지 않는다.
- sync.py는 데이터 폴더의 `meta.yaml`을 읽기만 한다. meta.yaml을 쓰는 코드를 넣지 않는다.
- 추출 규칙을 바꾸면 같은 커밋에 `uv run plugins/design-router/scripts/sync.py --offline --home repo`로 다시 만든 두 생성 파일을 포함한다. 코드와 생성 파일이 어긋난 상태로 커밋하지 않는다.
- 기존 필드의 이름이나 의미를 바꾸거나 필수 필드를 더하면 `index.yaml` 또는 `routes.yaml`의 version 값을 올리고, `data_home.py`가 읽을 수 있는 version도 함께 고친다. 선택 필드를 더할 때는 version 값을 올리지 않는다.

## 결정성

- 입력(meta.yaml, clone 상태, 받아들인 커밋을 적은 기존 index.yaml)이 같으면 두 생성 파일의 바이트가 같아야 한다. 위반 여부는 두 번 연속 실행한 뒤 해시를 비교해 판단한다.
- 파일 시스템 순회(`glob`, `os.walk`) 결과는 반드시 정렬해서 쓴다. 집합이나 사전의 순서에 출력이 의존하면 안 된다.
- 시각, 난수, 실행 환경 경로를 생성 파일에 넣지 않는다.

## 출력 계약

- index.yaml의 `skills[]` 필드 순서는 `id, name, path, category, group, invocation, description, short_description, default_prompt, argument_hint, keywords, subcommands, mentions_keys, see_also, preview, demo_prompt`이다.
- routes.yaml의 `skills[]` 필드 순서는 `id, category, group, summary, invocation, priority, mentions_keys, subcommands`이다.
- 값이 없는 선택 필드는 빈 값으로 쓰지 않고 키를 생략한다. `invocation`과 routes의 `priority`는 항상 기록한다.

## 의존성과 실행 환경

- Python 3.10 이상, PEP 723 인라인 의존성 `pyyaml>=6`만 쓴다. 새 의존성을 추가하지 않는다.
- 실행은 `uv run plugins/design-router/scripts/sync.py`로 한다. 별도 가상환경이나 requirements 파일을 두지 않는다.
- 필요한 외부 도구는 git과 uv뿐이다.

## 플러그인 폴더

- 플러그인 폴더 `plugins/design-router/`는 폴더 밖의 파일을 참조하지 않는다. 설치하면 이 폴더만 각 도구의 캐시로 복사된다. 스킬은 스크립트와 규칙 문서를 SKILL.md 위치 기준의 상대 경로(`../../scripts/`, `../../docs/`)로 찾는다.
- 플러그인 폴더에 상태를 쓰지 않는다. 등록 목록, 인덱스, clone은 데이터 폴더에 둔다.
- 여러 스크립트가 함께 쓰는 코드는 목적별 공용 모듈에 둔다. 스크립트는 공용 모듈만 import하고 스크립트끼리는 import하지 않는다. 공용 모듈은 `plugins/design-router/scripts/`에 두는, 단독으로 실행하지 않는 파일(`common.py`, `data_folder_state.py`, `registry.py`, `distribution.py`, `meta_rules.py`, `overrides.py`, `meta_edit.py`, `partial_clone.py`, `doctor.py`, `skill_scan.py`)이며 PEP 723 헤더가 없다. 일반 YAML, frontmatter, 경로와 git 규칙은 `common.py`, 데이터 폴더 잠금과 기록 복구는 `data_folder_state.py`, 등록 목록과 사용자 설정은 `registry.py`, 배포 사본 갱신 절차는 `distribution.py`, source id와 Git URL 및 meta.yaml 검증은 `meta_rules.py`가 맡는다. import 전에 `sys.dont_write_bytecode = True`를 켜서 플러그인 폴더에 `__pycache__`를 남기지 않는다. 실행 방법은 그대로 `uv run <스크립트 경로>`다.
- 스킬은 규칙 문서 전체가 아니라 필요한 절만 절 제목으로 가리켜 읽는다. 표기는 `plugins/design-router/docs/contracts.md`의 "문서 참조 표기"에 있다. 플러그인 `docs/`의 절 제목을 바꾸거나 절을 옮기면, 그 절을 가리키는 스킬과 문서를 같은 커밋에서 고친다. 자동 테스트 `tests/test_doc_references.py`가 가리킨 절이 실제로 있는지 확인한다.
- 라우터가 시작할 때 읽는 분량은 38,000자를 넘지 않는다. 재는 대상은 `docs/tracking/decisions/0038-read-by-stage.md`에 있고 같은 테스트가 확인한다. 해당할 때만 쓰거나 나중 단계에서 쓰는 절차는 `using-design-skills`의 `references/`에 두고, 그 단계를 시작하는 곳에서 가리킨다.
- 스킬이 실행 중에 읽는 규칙은 플러그인 `docs/`에만 둔다. 저장소의 `docs/`는 같은 내용을 적지 않고 그 위치를 가리킨다. 스킬 본문은 프로젝트 문서(`CLAUDE.md`, 저장소의 `docs/`, `repo/AGENTS.md`)를 실행 중에 읽지 않는다.
- 두 정의 파일(`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`)의 이름, 설명, 저장소 주소는 같게 둔다(Codex 정의 파일은 저장소 주소를 `interface.websiteURL`에 적는다). `version`은 적지 않는다.

## 경고와 종료 코드

- 경고 목록과 종료 코드의 계약은 `plugins/design-router/docs/contracts.md`에 있다. managing-design-skills가 실행 중에 이 계약을 읽고 따른다.
- 디버깅용 `print`를 남기지 않는다. sync.py의 stdout 출력은 source별 집계와 총계, 또는 `--report`와 `--check`의 JSON뿐이다.

## 검증 기준

변경 후 다음을 모두 확인한다.

1. 자동 테스트가 통과한다: 저장소 최상위에서 `uv run --with 'pyyaml>=6' python -B -m unittest discover -s tests -t .`. 테스트는 `tests/`에 있고 표준 라이브러리 `unittest`만 쓰며, 네트워크와 기본 데이터 폴더, 작성자 데이터 폴더를 쓰지 않는다. 스크립트는 하위 프로세스로 실행하며, 순수 함수를 직접 시험할 때는 `tests/helpers.py`의 `run_module`로 바이트코드 쓰기를 끈 하위 프로세스에서 import한다. 스크립트를 바꾸면 그 동작의 테스트를 같은 커밋에 더한다.
   - 생성 파일 기록은 오류 복구, 프로세스 종료 뒤 reader 복구, 기록 중 reader 대기를 시험한다.
2. `uv run plugins/design-router/scripts/sync.py --offline --home repo`의 종료 코드가 0이다.
3. 같은 명령을 한 번 더 실행했을 때 두 생성 파일의 해시가 같다.
4. routes.yaml의 스킬 수가 index.yaml과 같다.
5. 변경과 무관한 source의 스킬 수가 바뀌지 않았다.

검증에 fetch(옵션 없는 실행)를 쓰지 않는다. upstream이 바뀌어 수치 비교가 무의미해진다.

플러그인 구조와 문서를 바꾼 뒤에는 다음도 확인한다.
1. `claude plugin validate plugins/design-router`와 저장소 최상위 마켓플레이스 검사가 통과한다.
2. `diff CLAUDE.md AGENTS.md`의 출력이 없다.
3. 바꾼 문서에 em dash, en dash, 가운데점이 없다.
4. 결정 기록과 생성 파일, clone 밖에서 옛 경로(`.agents/skills`, `.claude/skills/managing-skills`, `.claude/skills/using-design-skills`, 이름을 바꾸기 전의 스킬 폴더 `skills/managing-skills`와 호출 이름 `:managing-skills`, 앞에 `design-router/`가 붙지 않은 `scripts/sync.py`)를 찾지 않는다. 등록 저장소 안의 경로(예: 어느 저장소의 `.claude/skills/` 폴더)를 가리키는 줄은 옛 경로가 아니다.
5. 플러그인 폴더와 저장소에 `__pycache__`가 없다.

`data_home.py`를 바꾼 뒤의 확인 사항은 `plugins/design-router/scripts/AGENTS.md`의 테스트 기준에 있다. 시험에는 기본 데이터 폴더를 쓰지 않고 `DESIGN_ROUTER_HOME`, `DESIGN_ROUTER_DIST`를 임시 경로로 지정한다.

## clone 미러

- `repo/<owner>/<repo>/`는 git에서 추적하지 않는다(`.gitignore`의 `/repo/*/`).
- clone 안의 파일을 고치지 않는다. sync가 `reset --hard`로 덮어쓴다. 새 커밋은 sync가 검사한 뒤에 적용하므로 clone 폴더에서 `git pull`을 직접 실행하지 않는다.
- meta.yaml에서 source를 빼도 clone은 자동 삭제되지 않는다. 필요하면 직접 지운다.
- `repo/`에 일부 clone(스킬 폴더만 펼친 clone)과 `.distributed/`를 만들지 않는다. 일부 clone은 sync가 스킬 수를 줄여 기록하게 하고, `.distributed/`는 `repo/`를 사용자 모드로 바꾼다.

## 커밋

- 이 절은 저장소 개발 커밋의 규칙이다. managing-design-skills가 데이터 폴더에 만드는 등록 커밋의 규칙은 `plugins/design-router/docs/contracts.md`의 "데이터 폴더 커밋"에 있다.
- 형식은 Conventional Commits `<type>(<scope>): <subject>`이다. type은 `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `sec` 등을 쓴다.
- 제목은 한국어 50자 이내의 명사형 종결로 쓴다.
- 커밋 하나에는 논리적 변경 하나만 담는다.
- author는 `git config`의 user.name과 user.email이다. `--author`를 쓰지 않고 `Co-Authored-By` 같은 트레일러를 붙이지 않는다.
- `.env`, 키 값, `__pycache__`, `.serena`를 커밋하지 않는다.
- 코드를 바꿀 때 영향을 받는 `README.md`, `CLAUDE.md`, `AGENTS.md`, `docs/`, 플러그인 `docs/` 문서를 같은 커밋에서 현행화한다. `CLAUDE.md`와 `AGENTS.md`는 내용이 같아야 한다.

## README

- `README.md`에는 처음 쓰는 사람에게 필요한 내용(소개, 빠른 시작, 설치, 사용 예시, 외부 동작과 신뢰 안내, 지원 환경, 등록된 저장소, 업데이트, 문제 해결, 제거, 개발 문서 한 줄)만 둔다. 데이터 폴더, 시안 절차 같은 세부 동작은 플러그인 `docs/`와 스킬 문서에 두고 README에 다시 적지 않는다(결정 기록 0025).
- README는 배지 글자까지 한국어로만 쓴다. 제품과 도구 이름, 명령, 경로는 그대로 둔다(결정 기록 0026).
- README 이미지는 `.github/assets/`에 두고 모두 합쳐 약 200KB 이하로 유지한다. 저장소 크기와 README 첫 화면의 전송량을 줄이기 위한 기준이다.

## 문서 문체

문서와 코드 주석은 한국어 문어체로 쓴다. em dash, en dash, 가운데점을 쓰지 않는다.

영어를 쓰는 곳은 다음뿐이다. 두 정의 파일과 마켓플레이스의 소개 문구(한국어 문장 뒤에 영어 문장), Codex 정의 파일의 표시 정보(`displayName`, `shortDescription`, `defaultPrompt`), 스킬 frontmatter `description`의 기존 영어 문구. 스크립트의 안내 문구는 한국어로 두고, 스킬이 사용자의 언어로 옮겨 전한다.
