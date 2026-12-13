# 진행 현황

## 완료

- source 수집과 상세 인덱스 생성. MengTo 게임, codex, workflow 범주는 제외(2026-12-05 기준 69개).
- 라우팅 메타데이터 추출: 분야, 자동 호출 여부, openai.yaml 짧은 설명과 기본 프롬프트, argument-hint, 하위 명령, API 키 언급, 미리보기 경로.
- 라우팅용 축약 인덱스 `repo/routes.yaml` 생성.
- 경고: 이름 중복, 분야 없음, exclude 결과 없음 추가.
- source 관리 스킬 `managing-design-skills`: 주소로 추가, 제거, 전체 최신화, 현황 출력, meta.yaml에 직접 적어 둔 변경의 마무리. 동작마다 확인을 한 번 받고 커밋까지 한다.
- 공통 그룹: 저장소 고유 분야를 meta.yaml `category_groups`의 그룹으로 묶어 index.yaml과 routes.yaml에 `group` 필드로 기록.
- 라우터 스킬 `using-design-skills`: 직접 부르면 디자인 요청에 맞는 등록 스킬을 찾아 실행한다. 제작 요청은 서로 다른 방향의 시안을 만들어 선택받은 뒤 최종 디자인을 만든다. 읽기 전용 검색 스크립트 `find_skills.py` 포함. 플러그인으로 설치해 어느 프로젝트에서나 쓴다.
- 플러그인 배포: 두 스킬, `sync.py`, 실행 중에 읽는 규칙 문서를 `plugins/design-router/`로 옮기고, Claude Code와 Codex의 정의 파일과 저장소 최상위 마켓플레이스 두 개를 더했다. 두 스킬은 `/design-router:<스킬 이름>`(Codex `$design-router:<스킬 이름>`)으로 부르며, 사용자 전역 스킬 폴더의 링크가 필요 없다.
- 데이터 폴더: 모든 스크립트가 `--home`, `DESIGN_ROUTER_HOME`, `~/.design-router` 순서로 데이터 폴더를 정한다. `.distributed/`가 없으면 작성자 모드(작성자의 `repo/`), 있으면 사용자 모드다. 보조 스크립트 `data_home.py`가 사용자 모드의 처음 준비(목록 파일만 받음), 배포 사본 갱신(사용자 목록의 중복 항목 정리 포함), 필요 시 내려받기(기록된 커밋의 스킬 폴더만)를 맡는다.
- 두 목록 검색: `find_skills.py`가 배포 사본과 사용자 목록을 함께 읽고 항목에 `registry`를 붙인다. managing-design-skills의 현황 스크립트도 두 목록을 나눠 보여 준다.
- managing-design-skills는 이름으로 부를 때만 동작하고, 사용자 모드에서는 사용자 목록만 추가, 제거한다.
- 무료 사용 기준: managing-design-skills가 추가와 최신화에서 API 키, 유료, 계정이 필요하거나 한 도구에서만 키 없이 동작하는 스킬을 판정해 `exclude`에 이유 주석과 함께 넣는다. 모든 스킬이 걸린 저장소는 등록하지 않는다(0010).
- 사용 편의 개선(0011, 0012, 0013): 실행 환경 문서 `environment.md`(필요한 도구, 증상과 해결, Codex 권한 설정과 좁은 대안)와 처음 준비 문서 `first-setup.md`를 두고, 스크립트의 실패 안내가 실행 환경 문서를 가리킨다. 두 스킬은 규칙 문서의 필요한 절만 읽고, 규칙은 플러그인 `docs/` 한 곳에만 적는다. 라우터는 안내형 요청(안내, 둘러보기, 추천), 시안 비교 페이지, 시안 정리 지시, 결과 보고의 시안 정리 줄을 지원한다. 검색은 그룹 밖 후보를 함께 보여 준다. sync는 실패 원인을 한 줄로 알리고 모르는 옵션을 거부한다. 형식 version이 다를 때도 배포 목록 확인 시각을 기록한다. 소개 문구에 영어를 함께 적고 Codex 표시 정보를 더했다.
- 등록 관리 스킬 이름 변경(0014): `managing-skills`를 `managing-design-skills`로 바꿨다.
- 라우터의 스킬 연계(0015): 요청마다 등록 스킬 여러 개의 조합을 정해 쓴다. 만들기는 함께, 다듬기는 차례로 하고, 시안 제시 전과 최종 뒤에 점검 스킬로 고친다. 시안은 공통 스킬과 시안별 스타일 스킬을 쓰고 차이를 지킨다. 검토는 점검 스킬 여럿의 결과를 합치고, 추천은 조합을 보여 준다.
- 아키텍처 검토 반영(0016~0020): 합쳐진 등록 목록 읽기를 `common.py`의 `load_registry()` 하나로 모았다. sync의 `--report`가 최신화 판정 자료(새 경고, source별 변화, 결정성)를 JSON으로 낸다. `ensure`는 SKILL.md가 직접 가리키는 폴더 밖 파일도 받는다. 순수 함수는 `run_module`로 직접 시험한다. 임시 폴더 교체 절차는 모으지 않기로 했다.
- 사용 편의 추가(0021~0023): 새 대화에서 시안 고르기를 이어 하는 절차와 시안 폴더의 기록, 스킬 설명이 가리키는 스킬을 모은 `see_also`(index.yaml의 선택 필드, 형식 번호는 그대로)와 `find_skills.py show`의 출력, 등록 스킬의 외부 동작 알림과 사용 통계 끄기를 더했다.
- 레퍼런스 조사 스킬 등록: `oniani1/design-ref-skill`, `animalzinc/claude-plugins`, `Saad-ISAA/saad-claude-skills`, `filipwojda/regards-skill`을 등록했다. 계정이 필요한 스킬(`miraclus-3d`, `regards-interactions`)은 제외했다. `regards-art-direction`은 regards.design 계정이 없으면 묶음 자료로 방향을 정하는 대체 절차로만 동작한다.
- 새 기기 설치 시험 반영(0024): GitHub에서 새로 설치해 모든 기능을 시험했고, 어긋난 동작을 규칙으로 막았다. 시안 제시에 시안 단계의 외부 동작을 적고, 디자인과 무관한 요청의 기준을 정하고, 문서에 없는 통계 끄기를 금지했다. 안내형 요청의 답은 `references/guidance.md`로 옮겼다.
- 스크립트 리팩토링: 공용 모듈 `common.py`로 중복 코드를 모으고 `sync.py`의 전역 상태를 없앴다. 작성자 목록으로 만든 두 생성 파일과 다섯 스크립트의 출력이 리팩토링 전과 같다.

검증 상태: 자동 테스트가 `tests/`에 있다(`uv run --with 'pyyaml>=6' python -B -m unittest discover -s tests -t .`). 추출 규칙의 경계 사례, sync 실행과 경고, 데이터 폴더 준비와 갱신, 필요 시 내려받기, 검색, 등록 현황, 문서의 절 참조, 정의 파일을 확인한다. 작성자 목록의 수치 비교는 `uv run plugins/design-router/scripts/sync.py --offline --home repo`의 종료 코드 0, 직전 커밋과 비교한 수치, 두 번 실행 결과의 해시 일치로 손으로 확인한다. managing-design-skills 스킬은 프로젝트 복사본에서 실제 저장소로 추가 승인과 거절, 중복 추가, 제거, 직접 적은 항목의 승인과 거절, 현황, 최신화를 수동으로 시험했다(2026-12-05). using-design-skills 스킬은 `find_skills.py`의 하위 명령별 출력과 종료 코드, 예시 요청 8건의 스킬 찾기, 빈 임시 프로젝트에서 실제 제작 요청(시안 3개, 선택, 최종 디자인)과 이어지는 점검 요청을 수동으로 시험했다(2026-12-06). 플러그인 구조로 옮긴 뒤의 회귀 기준은 `repo/index.yaml`, `repo/routes.yaml`의 차이가 머리말 줄뿐이고 `repo/meta.yaml`의 차이가 실행 경로 주석 한 줄뿐인 것이다. 플러그인 통합 시험은 2026-12-07에 수동으로 했다. 격리한 설정 폴더에서 두 도구의 설치, 사용자 모드 데이터 폴더의 준비, 배포 사본 갱신, 필요 시 내려받기와 실패 처리, managing-design-skills의 무료 사용 판정(제외, 등록 거부, 배포 사본 source 제거 거부), 별도 작업자의 실제 요청 처리를 확인했다.

## 남은 일 (우선순위순)

1. Owl-Listener `*/commands/*.md` 워크플로(2026-12-05 기준 34개)를 라우팅 단위로 수집. 여러 스킬을 순서대로 호출하는 복합 요청에 쓴다.
2. 필요해지면 Owl-Listener `plugin.json`의 범주 설명과 keywords 수집.
3. 라우터를 실제로 쓰면서 공통 그룹 대응표가 후보를 알맞게 좁히는지 확인하고 조정.

## 막힌 점

없음.
