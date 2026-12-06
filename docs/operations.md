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

## 디자인 작업

디자인 작업은 라우터 스킬 `using-design-skills`로 한다. 디자인할 프로젝트 폴더에서 직접 부를 때만 동작한다. 절차 상세는 `.agents/skills/using-design-skills/SKILL.md`와 같은 폴더의 `references/`에 있다.

```
/using-design-skills <요청>
```

| 요청에 적을 수 있는 지시 | 예 |
|---|---|
| 시안 개수 | "시안 5개" |
| 시안 생략 | "시안 없이 바로" |
| 스킬 지정 | "impeccable로" |
| 시안 범위 | "시안도 전체 화면으로" |
| API 키 호출 허용 | "이번에는 이미지 생성 써도 돼" |

- 제작 요청은 시안(기본 3개, 대표 부분만)을 대상 프로젝트의 `design-drafts/<작업 이름>/`에 만들고 선택을 받은 뒤 최종 디자인을 만든다. 검토, 점검, 조사, 작은 수정은 바로 실행한다. 검토와 점검은 결과만 보고한다.
- 커밋하지 않는다. 선택되지 않은 시안은 지우지 않는다.
- design-router 폴더 안에서 경로 없이 부르면 결과물을 만들 폴더를 묻는다.

어느 프로젝트에서나 부르려면 design-router 폴더에서 다음을 한 번 실행한다. 같은 이름이 이미 있으면 먼저 확인한다.

```bash
ln -sn "$PWD/.agents/skills/using-design-skills" ~/.agents/skills/using-design-skills   # Codex
ln -sn "$PWD/.agents/skills/using-design-skills" ~/.claude/skills/using-design-skills   # Claude Code
```

후보 검색만 해 보려면 `uv run .agents/skills/using-design-skills/scripts/find_skills.py search --keyword <영어 키워드>`를 실행한다.

## 환경 변수

sync는 환경 변수를 읽지 않는다. 인덱스의 `mentions_keys`는 스킬이 언급하는 키 이름일 뿐이며, 이 도구 실행에 필요한 키는 없다.

## 배포

배포 절차는 없다. 변경은 원격 `origin`(GitHub)에 push한다.
