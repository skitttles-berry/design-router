# 운영

## 준비

설치자의 설치 방법은 `README.md`의 "설치"에 있다. 아래는 작성자 환경이다.

1. git, `uv`가 설치되어 있어야 한다. Python과 PyYAML은 `uv`가 PEP 723 인라인 의존성으로 자동 설치한다.
2. 저장소를 받는다: `git clone https://github.com/skitttles-berry/design-router.git ~/mydev/design-router && cd ~/mydev/design-router`
3. 처음 한 번 `uv run plugins/design-router/scripts/sync.py --home repo`를 실행해 모든 source를 clone한다. clone은 git에서 추적하지 않으므로, 새로 받은 저장소에서는 이 단계를 건너뛰면 `--offline` 실행이 `git rev-parse` 단계에서 실패한다.
4. 작성자 데이터 폴더를 기본 위치에 연결한다: `ln -s ~/mydev/design-router/repo ~/.design-router`. 같은 이름이 이미 있으면 만들지 않고 무엇인지 먼저 확인한다. 연결하면 인자와 환경 변수 없이 실행한 스크립트가 `repo/`를 작성자 모드로 쓴다.
5. 로컬 저장소를 마켓플레이스로 등록하고 플러그인을 설치한다.
   ```bash
   claude plugin marketplace add ~/mydev/design-router
   claude plugin install design-router@design-router
   codex plugin marketplace add ~/mydev/design-router
   codex plugin add design-router@design-router
   ```

빌드와 린트 설정은 없다. 자동 테스트는 `tests/`에 있다(아래 "명령").

## 명령

```bash
uv run plugins/design-router/scripts/sync.py --home repo            # 모든 source를 clone 또는 fetch한 뒤 index.yaml, routes.yaml 재생성
uv run plugins/design-router/scripts/sync.py --offline --home repo  # fetch 없이 index.yaml, routes.yaml만 재생성 (meta.yaml 수정 확인용)
uv run plugins/design-router/scripts/data_home.py status --json     # 데이터 폴더 위치와 모드 확인
uv run --with 'pyyaml>=6' python -B -m unittest discover -s tests -t .   # 자동 테스트 전체 (저장소 최상위에서)
```

- 옵션 없는 실행은 clone이 없는 source를 clone하고, 있는 source는 fetch 후 `reset --hard FETCH_HEAD`로 upstream 상태에 맞춘다.
- `--offline`은 clone이 이미 있어야 한다. clone이 없는 source가 meta.yaml에 있으면 실패한다.
- `--home repo`를 빼면 `DESIGN_ROUTER_HOME`, `~/.design-router` 순서로 데이터 폴더를 정한다. 작성자 환경에서는 `~/.design-router`가 `repo/`를 가리킨다.
- `data_home.py`의 다른 하위 명령(`setup`, `refresh-dist`, `ensure`)은 사용자 모드용이다. 계약은 `plugins/design-router/docs/contracts.md`에 있다.

## source 관리

source 추가, 제거, 최신화는 `managing-design-skills` 스킬로 한다. 이름으로 부를 때만 동작한다. 절차 상세(분석 기준, 확인 항목, 검증, 되돌리기)는 `plugins/design-router/skills/managing-design-skills/SKILL.md`와 같은 폴더의 `references/`에 있다.

| 하려는 일 | 호출 |
|---|---|
| 주소로 추가 | `/design-router:managing-design-skills https://github.com/<owner>/<repo>` (여러 개 가능, `<owner>/<repo>`도 받음) |
| meta.yaml에 직접 적은 항목 마무리 | `repo/meta.yaml`에 `url`(또는 `id`)만 적고 `/design-router:managing-design-skills`를 입력 없이 실행 |
| 제거 | `/design-router:managing-design-skills remove <owner>/<repo>` |
| 전체 최신화 | `/design-router:managing-design-skills refresh` |
| 등록 현황 | `/design-router:managing-design-skills status` 또는 입력 없이 실행 |

- 스킬은 동작마다 분석 결과를 한 번 보여 주고 승인을 받은 뒤 등록이나 제거, 커밋까지 한다. push는 하지 않는다.
- Codex에서는 같은 스킬을 `$design-router:managing-design-skills`로 부른다.
- 스킬은 현재 폴더가 아니라 데이터 폴더를 대상으로 한다. 작성자 환경에서는 `~/.design-router` 링크를 따라 `repo/`를 쓴다.

손으로 등록할 때는 `plugins/design-router/docs/contracts.md`의 meta.yaml 편집 패턴과 `repo/AGENTS.md`의 확인 기준을 따르고, `repo/meta.yaml`, `repo/index.yaml`, `repo/routes.yaml`을 함께 커밋한다. 손으로 제거한 뒤 남은 `repo/<owner>/<repo>/`는 "meta.yaml 에 없는 clone" 경고가 나오므로 직접 지운다.

## 디자인 작업

디자인 작업은 라우터 스킬 `using-design-skills`로 한다. 디자인할 프로젝트 폴더에서 직접 부를 때만 동작한다. 절차 상세는 `plugins/design-router/skills/using-design-skills/SKILL.md`와 같은 폴더의 `references/`에 있다.

```
/design-router:using-design-skills <요청>     (Claude Code)
$design-router:using-design-skills <요청>     (Codex)
```

| 요청에 적을 수 있는 지시 | 예 |
|---|---|
| 시안 개수 | "시안 5개" |
| 시안 생략 | "시안 없이 바로" |
| 스킬 지정 | "impeccable로" |
| 시안 범위 | "시안도 전체 화면으로" |
| API 키 호출 허용 | "이번에는 이미지 생성 써도 돼" |
| 시안 정리 | "끝나면 시안 지워줘" |

- 라우터는 요청마다 등록 스킬 여러 개의 조합을 정해 연계한다. 규칙은 `plugins/design-router/docs/business-rules.md`의 "스킬 연계"에 있다.
- 제작 요청은 시안(기본 3개, 대표 부분만)을 대상 프로젝트의 `design-drafts/<작업 이름>/`에 만들고 선택을 받은 뒤 최종 디자인을 만든다. 시안은 보여 주기 전에, 최종 디자인은 만든 뒤에 점검 스킬로 검사하고 고친다. 검토, 점검, 조사, 작은 수정은 바로 실행한다. 검토와 점검은 점검 스킬 여럿의 결과를 합쳐 보고만 한다.
- 새 대화에서 기존 시안을 가리키는 요청("`design-drafts/<작업 이름>`의 a로 진행해줘")은 이어 하기 요청이다. 새 시안을 만들지 않고 시안 폴더의 `README.md`를 읽어 최종 디자인으로 이어 간다. 절차는 `plugins/design-router/skills/using-design-skills/references/resume.md`에 있다.
- 등록 스킬의 외부 동작(프로젝트 밖 쓰기, 프로그램 내려받기, 사용 통계 전송)은 실행 전 알림과 결과 보고의 "외부 동작" 줄로 알리고, 사용 통계는 끌 수 있으면 끈다. 규칙은 `plugins/design-router/docs/security.md`의 "등록 스킬의 실행 (using-design-skills)"에 있다.
- 시안이 둘 이상이면 시안을 나란히 보는 비교 페이지 `design-drafts/<작업 이름>/index.html`을 함께 만든다. 틀은 `plugins/design-router/skills/using-design-skills/assets/compare.html`이다.
- 커밋하지 않는다. 선택되지 않은 시안은 지우지 않는다. 요청에 시안 정리 지시가 있으면 최종 디자인을 만든 뒤 이번 실행의 시안 폴더를 지운다. 결과 보고의 "시안 정리" 줄에 남은 시안 폴더나 지운 폴더를 적는다.
- 요청 없이 부르거나 "어떤 스킬이 있어?", "추천만 해줘"처럼 묻는 요청(안내형)은 등록 스킬을 실행하지 않고 안내, 그룹 목록, 추천 조합을 보여 준다.
- 보조 스크립트가 실패하면 스킬이 `plugins/design-router/docs/environment.md`의 "증상과 해결"을 읽어 원인과 해결을 알린다.
- 데이터 폴더 안이나 데이터 폴더가 든 git 작업 트리(작성자 환경에서는 이 저장소) 안에서 경로 없이 부르면 결과물을 만들 폴더를 묻는다.
- 작성자 모드에서는 데이터 폴더를 읽기만 하고 내려받지 않는다.

후보 검색만 해 보려면 `uv run plugins/design-router/skills/using-design-skills/scripts/find_skills.py search --keyword <영어 키워드> --home repo`를 실행한다.

## 플러그인 개발

설치한 플러그인은 각 도구의 캐시에 복사된 사본이므로, 저장소의 플러그인 폴더를 고쳐도 설치본은 바로 바뀌지 않는다.

1. **설치 전 시험**: Claude Code는 플러그인 폴더를 직접 불러와 이번 세션에만 쓴다.
   ```bash
   claude --plugin-dir ~/mydev/design-router/plugins/design-router
   ```
   Codex에는 플러그인 폴더를 직접 불러오는 실행 옵션이 없다. 고친 내용을 로컬 마켓플레이스에서 다시 설치한 뒤 새 세션에서 시험한다(아래 2번).
2. **설치본 반영**: 고친 내용을 커밋한 뒤 각 도구의 명령으로 설치본을 바꾼다.
   ```bash
   claude plugin marketplace update design-router
   claude plugin update design-router@design-router   # 적용하려면 Claude Code를 다시 시작
   codex plugin add design-router@design-router       # 로컬 마켓플레이스의 설치본 다시 복사
   ```
   `codex plugin marketplace upgrade design-router`는 Git 마켓플레이스만 새로 받으므로, GitHub에서 설치한 경우에 쓴다.
3. **사용자 모드 시험**: 기본 데이터 폴더(`~/.design-router`, 작성자 환경에서는 `repo/`)를 쓰지 않는다. 임시 데이터 폴더와 로컬 배포 원본을 지정한다.
   ```bash
   export DESIGN_ROUTER_HOME="$(mktemp -d)/home"
   export DESIGN_ROUTER_DIST=~/mydev/design-router   # 배포 목록은 이 저장소 main의 repo/ 세 파일
   uv run plugins/design-router/scripts/data_home.py setup --json
   ```
   배포 목록은 커밋된 main 브랜치에서 받으므로, 작업 중인 변경을 시험하려면 임시 복사본에 커밋한 뒤 그 경로를 `DESIGN_ROUTER_DIST`로 지정한다. 시험이 끝나면 임시 폴더를 지운다.
4. 형식 검사: `claude plugin validate plugins/design-router`와 저장소 최상위 마켓플레이스 검사가 통과해야 한다.

## 환경 변수

| 변수 | 쓰는 곳 | 뜻 |
|---|---|---|
| `DESIGN_ROUTER_HOME` | 모든 스크립트 | 데이터 폴더. `--home` 인자가 우선한다. 없으면 `~/.design-router` |
| `DESIGN_ROUTER_DIST` | `data_home.py` | 배포 목록 git 주소(로컬 경로 포함). 없으면 데이터 폴더 `.distributed/source.yaml`의 `url`, 그다음 `https://github.com/skitttles-berry/design-router.git` |

인덱스의 `mentions_keys`는 스킬이 언급하는 키 이름일 뿐이며, 이 도구 실행에 필요한 키는 없다.

## 배포

변경은 원격 `origin`(GitHub)에 push한다. main에 push하면 설치자의 배포 사본은 다음 갱신(라우터는 24시간마다, managing-design-skills 최신화는 매번)에 바뀌고, 플러그인 코드는 설치자가 업데이트 명령을 실행할 때 바뀐다. 기존 필드의 이름이나 의미를 바꾸거나 필수 필드를 더하면 version 값을 올린다. 옛 플러그인은 version이 올라간 배포 목록을 받지 않고 플러그인 업데이트를 안내한다. 선택 필드를 더할 때는 version 값을 올리지 않는다.
