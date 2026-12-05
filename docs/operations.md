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

## source 관리

source 추가, 제거, 최신화는 `managing-skills` 스킬로 한다. 절차 상세(분석 기준, 확인 항목, 검증, 되돌리기)는 `.agents/skills/managing-skills/SKILL.md`와 같은 폴더의 `references/`에 있다.

| 하려는 일 | 호출 |
|---|---|
| 주소로 추가 | `/managing-skills https://github.com/<owner>/<repo>` (여러 개 가능, `<owner>/<repo>`도 받음) |
| meta.yaml에 직접 적은 항목 마무리 | `repo/meta.yaml`에 `url`(또는 `id`)만 적고 `/managing-skills`를 입력 없이 실행 |
| 제거 | `/managing-skills remove <owner>/<repo>` |
| 전체 최신화 | `/managing-skills refresh` |
| 등록 현황 | `/managing-skills status` 또는 입력 없이 실행 |

- 스킬은 동작마다 분석 결과를 한 번 보여 주고 승인을 받은 뒤 등록이나 제거, 커밋까지 한다. push는 하지 않는다.
- Codex에서는 같은 스킬을 `.agents/skills/`에서 찾는다.

손으로 등록할 때는 `repo/AGENTS.md`의 meta.yaml 편집 패턴과 확인 기준을 따르고, `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`을 함께 커밋한다. 손으로 제거한 뒤 남은 `repo/<owner>/<repo>/`는 "meta.yaml 에 없는 clone" 경고가 나오므로 직접 지운다.

## 환경 변수

sync는 환경 변수를 읽지 않는다. 인덱스의 `mentions_keys`는 스킬이 언급하는 키 이름일 뿐이며, 이 도구 실행에 필요한 키는 없다.

## 배포

배포 절차는 없다. 변경은 원격 `origin`(GitHub)에 push한다.
