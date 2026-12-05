# 운영

## 준비

1. git, `uv`가 설치되어 있어야 한다. Python과 PyYAML은 `uv`가 PEP 723 인라인 의존성으로 자동 설치한다.
2. 저장소를 받는다: `git clone https://github.com/skitttles-berry/design-router.git && cd design-router`
3. 처음 한 번 `uv run scripts/sync.py`를 실행해 모든 source를 clone한다. clone은 git에서 추적하지 않으므로, 새로 받은 저장소에서는 이 단계를 건너뛰면 `--offline` 실행이 `git rev-parse` 단계에서 실패한다.

빌드, 린트, 테스트 설정은 없다.

## 명령

```bash
uv run scripts/sync.py            # 모든 source를 clone 또는 fetch한 뒤 index.yaml, routes.yaml 재생성
uv run scripts/sync.py --offline  # fetch 없이 index.yaml, routes.yaml만 재생성 (meta.yaml 수정 확인용)
```

- 옵션 없는 실행은 clone이 없는 source를 clone하고, 있는 source는 fetch 후 `reset --hard FETCH_HEAD`로 upstream 상태에 맞춘다.
- `--offline`은 clone이 이미 있어야 한다. clone이 없는 source가 meta.yaml에 있으면 실패한다.

## source 추가 절차

1. 저장소의 SKILL.md 위치와 배포용 사본 여부를 확인한다. 스킬 파일 없이 원격 레지스트리만 제공하는 저장소는 추가하지 않는다.
2. `repo/meta.yaml`에 `id`, `url`, `branch`, `include`를 적는다. 사본이 여러 벌이면 정규 사본 한 벌만 `include`로 고른다.
3. 분야를 정한다. 폴더 구조에 분야가 있으면 `category_from_path`(0부터 세는 segment 번호), 없으면 `category`를 적는다. 새 분야 이름이면 `category_groups`의 알맞은 그룹에도 넣는다.
4. 빼고 싶은 범주가 있으면 `exclude`에 glob을 적는다.
5. 옵션 없이 `uv run scripts/sync.py`를 실행해 새 source를 clone하고 인덱스를 만든다.
6. stdout의 새 source 스킬 수와 stderr 경고(include 결과 없음, 분야 없음, 그룹 없음, id 중복 등)를 확인한다.
7. 설정을 고치는 동안에는 `uv run scripts/sync.py --offline`으로 다시 확인한다.
8. `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`을 함께 커밋한다.

## source 제거 절차

1. `repo/meta.yaml`에서 항목을 지운다.
2. `uv run scripts/sync.py --offline`을 실행한다. 남은 clone마다 "meta.yaml 에 없는 clone" 경고가 나온다.
3. 필요하면 `repo/<owner>/<repo>/`를 직접 삭제한다.

## 환경 변수

sync는 환경 변수를 읽지 않는다. 인덱스의 `mentions_keys`는 스킬이 언급하는 키 이름일 뿐이며, 이 도구 실행에 필요한 키는 없다.

## 배포

배포 절차는 없다. 변경은 원격 `origin`(GitHub)에 push한다.
