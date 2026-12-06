# 아키텍처

## 구성 요소

| 구성 요소 | 역할 | 의존 방향 |
|---|---|---|
| `repo/meta.yaml` | 수집할 source 목록과 source별 수집, 분야, 우선순위 설정, 분야를 묶는 공통 그룹 대응표. 사람이나 managing-skills 스킬이 편집한다. | 없음 (입력) |
| `scripts/sync.py` | meta.yaml을 읽어 clone을 최신화하고 두 인덱스를 생성한다. | meta.yaml, clone, git CLI, PyYAML |
| `repo/<owner>/<repo>/` | source별 shallow clone (upstream 미러, git 미추적) | GitHub 원격 저장소 |
| `repo/index.yaml` | 스킬별 상세 메타데이터 (생성 파일) | sync.py가 기록 |
| `repo/routes.yaml` | 라우터가 먼저 읽는 축약 인덱스 (생성 파일) | sync.py가 기록 |
| `.agents/skills/managing-skills/` | source 추가, 제거, 최신화, 현황. 저장소를 분석해 meta.yaml 항목을 만들고, 확인을 한 번 받은 뒤 sync를 실행하고 커밋한다. 읽기 전용 보조 스크립트 2개를 포함한다. `.claude/skills/managing-skills`는 이 폴더를 가리키는 링크다. | meta.yaml, sync.py, clone, git CLI, GitHub |
| `.agents/skills/using-design-skills/` | 라우터. 사용자가 직접 부르면 디자인 요청에 맞는 등록 스킬을 고르고 clone 안의 SKILL.md를 따라 실행한다. 제작 요청은 시안 여러 개를 만들어 선택받은 뒤 최종 디자인을 만든다. 읽기 전용 검색 스크립트 `scripts/find_skills.py`가 routes.yaml로 후보를 좁히고 index.yaml에서 상세를 읽는다. `.claude/skills/using-design-skills`와 사용자 전역 스킬 폴더의 연결이 이 폴더를 가리킨다. | routes.yaml, index.yaml, meta.yaml, clone, docs/contracts.md, docs/business-rules.md |

선언 파일(meta.yaml)과 생성 파일(index.yaml, routes.yaml)은 `package.json`과 lock 파일처럼 분리되어 있다. 사람과 managing-skills 스킬은 선언 파일만 고치고, 생성 파일은 sync 실행으로만 바뀐다.

## sync 실행 흐름

1. `repo/meta.yaml`을 읽는다.
2. source마다 다음을 순서대로 수행한다.
   1. `--offline`이 아니면 clone이 없을 때 `git clone --depth 1 --branch <branch>`, 있을 때 `git fetch --depth 1 origin <branch>` 후 `git reset --hard FETCH_HEAD`를 실행한다.
   2. clone의 `HEAD` 커밋을 기록한다.
   3. `include` glob 결과에서 `exclude` glob 결과를 빼고 정렬해 SKILL.md 목록을 만든다.
   4. SKILL.md마다 frontmatter, 본문 명령표, `agents/openai.yaml`, 스킬 디렉토리 아래 텍스트 파일, 미리보기 파일(`demo/` 아래, 없으면 스킬 디렉토리 바로 아래)을 읽어 스킬 항목 하나를 만든다.
   5. 같은 스킬 항목에서 routes 항목 하나를 파생한다.
3. `repo/` 아래 clone 중 meta.yaml에 없는 디렉토리를 찾아 경고한다.
4. `repo/index.yaml`(version 2)과 `repo/routes.yaml`(version 1)을 쓴다.

stdout에는 source별 스킬 수와 커밋, 마지막에 총 스킬 수를 출력한다. 경고는 stderr로 내보내며 종료 코드는 0을 유지한다. git 명령이 실패하면 예외로 종료한다.

## 경계

- sync가 네트워크에 접근하는 경로는 git clone과 fetch뿐이다. `--offline`에서는 네트워크에 접근하지 않는다.
- sync는 clone 안의 파일을 읽기만 한다. 스킬의 스크립트나 코드를 실행하지 않는다.
- sync가 쓰는 파일은 `repo/index.yaml`, `repo/routes.yaml`, 그리고 clone 디렉토리(git 명령)뿐이다.
- using-design-skills는 design-router 폴더를 읽기만 한다. 결과물은 스킬을 부른 대상 프로젝트에 만들고, 등록 스킬의 스크립트는 design-router 폴더 밖의 임시 복사본에서 실행한다.

## 외부 의존성

- git CLI
- `uv` (PEP 723 인라인 의존성 설치와 실행)
- Python 3.10 이상, PyYAML 6 이상
- meta.yaml에 등록한 GitHub source 저장소
