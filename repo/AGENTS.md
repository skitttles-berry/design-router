# repo/

## 범위

| 경로 | 성격 | 누가 쓰는가 |
|---|---|---|
| `meta.yaml` | 선언 파일: 수집 source 목록과 source별 include, exclude, 분야, 우선순위, 공통 그룹 대응표 | 사람, managing-skills 스킬 |
| `index.yaml` | 생성 파일: 스킬별 상세 메타데이터 (version 2) | `scripts/sync.py`만 |
| `routes.yaml` | 생성 파일: 라우터가 먼저 읽는 축약 인덱스 (version 1) | `scripts/sync.py`만 |
| `<owner>/<repo>/` | upstream shallow clone, git 미추적 | git (sync가 clone, fetch, reset) |

범위가 아닌 것:
- clone 안의 파일 편집. sync가 `reset --hard FETCH_HEAD`로 덮어쓴다.
- `index.yaml`, `routes.yaml` 손 편집. 다음 sync에서 사라진다.
- 이 디렉토리 아래에 새 디렉토리 추가. `/repo/*/`가 gitignore되어 있어 새 디렉토리는 추적되지 않고, sync가 "meta.yaml 에 없는 clone" 경고를 낸다.

## 불변 조건

- meta.yaml의 `id`는 `<owner>/<repo>` 형식이고 clone 경로와 같다.
- 모든 source는 `category` 또는 `category_from_path`를 가진다. 없으면 해당 스킬이 분야 없이 인덱싱되고 경고가 나온다.
- 인덱싱되는 모든 분야는 `category_groups`의 그룹 하나에만 들어 있다. 빠진 분야의 스킬은 그룹 없이 인덱싱되어 라우터의 그룹 필터에서 빠진다.
- `index.yaml`과 `routes.yaml`의 스킬 수와 id 집합이 같다.
- 두 생성 파일은 같은 sync 실행의 결과로 함께 커밋한다.

## meta.yaml 편집 패턴

- source 추가, 제거, 최신화는 `managing-skills` 스킬로 한다. 스킬은 아래 패턴을 따라 항목을 만들고 확인을 한 번 받은 뒤 커밋한다.
- 사본이 여러 벌인 저장소는 정규 사본 한 벌만 `include`로 지정한다. 2026-12-05 기준으로 impeccable은 `plugin/skills`, ui-ux-pro-max는 `.claude/skills`, anthropics는 디자인 스킬을 경로로 하나씩 지정한다.
- 폴더 구조에 분야가 있으면 `category_from_path`를 쓴다 (MengTo 1, Owl-Listener 0). segment 번호는 저장소 루트 기준 스킬 디렉토리 경로에서 센다.
- 범주를 빼려면 `exclude` glob을 쓴다 (MengTo의 `agent-skills/<범주>/*/SKILL.md`).
- 새 분야가 생기면(새 source, upstream 폴더 추가) `category_groups`의 알맞은 그룹 목록에 넣는다. 맞는 그룹이 없을 때만 새 그룹을 만든다.
- `priority`는 기본 0이다. 비슷한 후보 사이의 우선순위를 정할 때만 적는다.
- 왜 그렇게 설정했는지는 source 위 주석으로 남긴다. sync는 주석을 무시한다.

## 확인 기준

meta.yaml을 고친 뒤 확인할 사항:
- `uv run scripts/sync.py --offline`을 실행한다. 손으로 새 source를 추가했다면 clone이 없으므로 옵션 없이 실행한다. managing-skills 스킬은 clone을 먼저 받아 두므로 `--offline`으로 검증한다.
- 고친 source의 스킬 수를 확인한다.
- include 결과 없음, exclude 결과 없음, 분야 없음, 그룹 없음 경고가 없는지 확인한다.
- 고치지 않은 source의 스킬 수가 그대로인지 확인한다.
