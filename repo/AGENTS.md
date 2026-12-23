# repo/

## 범위

이 폴더는 작성자의 데이터 폴더다. `.distributed/`가 없으므로 작성자 모드이며, 여기의 세 목록 파일이 설치자가 받는 배포 목록의 원본이다. 작성자 환경에서는 `~/.design-router`가 이 폴더를 가리키는 링크다. 데이터 폴더의 일반 구성과 형식은 `plugins/design-router/docs/contracts.md`에 있다.

| 경로 | 성격 | 누가 쓰는가 |
|---|---|---|
| `meta.yaml` | 선언 파일: 수집 source 목록과 source별 include, exclude, 분야, 우선순위, 공통 그룹 대응표 | 사람, managing-design-skills 스킬 |
| `index.yaml` | 생성 파일: 스킬별 상세 메타데이터 (version 2) | `plugins/design-router/scripts/sync.py`만 |
| `routes.yaml` | 생성 파일: 라우터가 먼저 읽는 축약 인덱스 (version 1) | `plugins/design-router/scripts/sync.py`만 |
| `<owner>/<repo>/` | upstream shallow clone, git 미추적 | git (sync가 clone, fetch, reset) |

범위가 아닌 것:
- clone 안의 파일 편집. sync가 `reset --hard`로 덮어쓴다. 새 커밋을 받으려고 `git pull`을 직접 실행하지 않는다. 악성 검사를 거치지 않은 내용이 라우팅 대상이 된다.
- `index.yaml`, `routes.yaml` 손 편집. 다음 sync에서 사라진다.
- 이 디렉토리 아래에 새 디렉토리 추가. `/repo/*/`가 gitignore되어 있어 새 디렉토리는 추적되지 않고, sync가 "meta.yaml 에 없는 clone" 경고를 낸다.
- `.distributed/` 만들기. 만들면 이 폴더가 사용자 모드로 바뀐다.
- 일부 clone. 라우터의 필요 시 내려받기는 작성자 모드에서 일어나지 않는다. 스킬 폴더만 펼친 clone이 생기면 sync가 그 source의 스킬 수를 줄여 기록한다.

## 불변 조건

- meta.yaml의 `id`는 `<owner>/<repo>` 형식이고 clone 경로와 같다.
- 모든 source는 `category` 또는 `category_from_path`를 가진다. 없으면 해당 스킬이 분야 없이 인덱싱되고 경고가 나온다.
- 인덱싱되는 모든 분야는 `category_groups`의 그룹 하나에만 들어 있다. 빠진 분야의 스킬은 그룹 없이 인덱싱되어 라우터의 그룹 필터에서 빠진다.
- `index.yaml`과 `routes.yaml`의 스킬 수와 id 집합이 같다.
- 두 생성 파일은 같은 sync 실행의 결과로 함께 커밋한다.
- 세 파일의 위치, 이름, 형식을 바꾸지 않는다. 설치자는 배포 저장소 main 브랜치의 `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`을 받는다. 기존 필드의 이름이나 의미를 바꾸거나 필수 필드를 더하면 version 값을 올리고, 선택 필드를 더할 때는 올리지 않는다.

## meta.yaml 편집 패턴

`plugins/design-router/docs/contracts.md`의 "meta.yaml 편집 패턴"을 따른다. managing-design-skills 스킬도 실행 중에 같은 문서를 읽는다.

## 확인 기준

meta.yaml을 고친 뒤 확인할 사항:
- `uv run plugins/design-router/scripts/sync.py --offline --home repo`를 실행한다. 손으로 새 source를 추가할 때는 `docs/operations.md`의 "source 관리"대로 clone을 `--no-checkout`으로 받아 검사한 뒤 `--offline --accept <id>@<검사한 커밋>`으로 실행한다.
- 고친 source의 스킬 수를 확인한다.
- include 결과 없음, exclude 결과 없음, 분야 없음, 그룹 없음 경고가 없는지 확인한다.
- 고치지 않은 source의 스킬 수가 그대로인지 확인한다.
