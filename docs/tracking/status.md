# 진행 현황

## 완료

- source 수집과 상세 인덱스 생성. MengTo 게임, codex, workflow 범주는 제외(2026-12-05 기준 69개).
- 라우팅 메타데이터 추출: 분야, 자동 호출 여부, openai.yaml 짧은 설명과 기본 프롬프트, argument-hint, 하위 명령, API 키 언급, 미리보기 경로.
- 라우팅용 축약 인덱스 `repo/routes.yaml` 생성.
- 경고: 이름 중복, 분야 없음, exclude 결과 없음 추가.
- source 관리 스킬 `managing-skills`: 주소로 추가, 제거, 전체 최신화, 현황 출력, meta.yaml에 직접 적어 둔 변경의 마무리. 동작마다 확인을 한 번 받고 커밋까지 한다.
- 공통 그룹: 저장소 고유 분야를 meta.yaml `category_groups`의 그룹으로 묶어 index.yaml과 routes.yaml에 `group` 필드로 기록.
- 라우터 스킬 `using-design-skills`: 직접 부르면 디자인 요청에 맞는 등록 스킬을 찾아 실행한다. 제작 요청은 서로 다른 방향의 시안을 만들어 선택받은 뒤 최종 디자인을 만든다. 읽기 전용 검색 스크립트 `find_skills.py` 포함. 플러그인으로 설치해 어느 프로젝트에서나 쓴다.
- 플러그인 배포: 두 스킬, `sync.py`, 실행 중에 읽는 규칙 문서를 `plugins/design-router/`로 옮기고, Claude Code와 Codex의 정의 파일과 저장소 최상위 마켓플레이스 두 개를 더했다. 두 스킬은 `/design-router:<스킬 이름>`(Codex `$design-router:<스킬 이름>`)으로 부르며, 사용자 전역 스킬 폴더의 링크가 필요 없다.
- 데이터 폴더: 모든 스크립트가 `--home`, `DESIGN_ROUTER_HOME`, `~/.design-router` 순서로 데이터 폴더를 정한다. `.distributed/`가 없으면 작성자 모드(작성자의 `repo/`), 있으면 사용자 모드다. 보조 스크립트 `data_home.py`가 사용자 모드의 처음 준비(목록 파일만 받음), 배포 사본 갱신(사용자 목록의 중복 항목 정리 포함), 필요 시 내려받기(기록된 커밋의 스킬 폴더만)를 맡는다.
- 두 목록 검색: `find_skills.py`가 배포 사본과 사용자 목록을 함께 읽고 항목에 `registry`를 붙인다. managing-skills의 현황 스크립트도 두 목록을 나눠 보여 준다.
- managing-skills는 이름으로 부를 때만 동작하고, 사용자 모드에서는 사용자 목록만 추가, 제거한다.

검증 상태: 자동 테스트는 없다. `uv run plugins/design-router/scripts/sync.py --offline --home repo`의 종료 코드 0, 직전 커밋과 비교한 수치, 두 번 실행 결과의 해시 일치를 수동으로 확인했다. 추출 함수별 단위 테스트는 저장소에 없다(빌드됨, 자동 테스트 없음). managing-skills 스킬은 프로젝트 복사본에서 실제 저장소로 추가 승인과 거절, 중복 추가, 제거, 직접 적은 항목의 승인과 거절, 현황, 최신화를 수동으로 시험했다(2026-12-05). using-design-skills 스킬은 `find_skills.py`의 하위 명령별 출력과 종료 코드, 예시 요청 8건의 스킬 찾기, 빈 임시 프로젝트에서 실제 제작 요청(시안 3개, 선택, 최종 디자인)과 이어지는 점검 요청을 수동으로 시험했다(2026-12-06). 플러그인 구조로 옮긴 뒤의 회귀 기준은 `repo/index.yaml`, `repo/routes.yaml`의 차이가 머리말 줄뿐이고 `repo/meta.yaml`의 차이가 실행 경로 주석 한 줄뿐인 것이다. 플러그인 통합 시험은 2026-12-07에 수동으로 했다. 격리한 설정 폴더에서 두 도구의 설치, 사용자 모드 데이터 폴더의 준비, 배포 사본 갱신, 필요 시 내려받기와 실패 처리, managing-skills의 사용자 목록 추가와 배포 사본 source 제거 거부, 별도 작업자의 실제 요청 처리를 확인했다.

## 남은 일 (우선순위순)

1. Owl-Listener `*/commands/*.md` 워크플로(2026-12-05 기준 34개)를 라우팅 단위로 수집. 여러 스킬을 순서대로 호출하는 복합 요청에 쓴다.
2. description 속 "For X use Y" 형식의 스킬 간 상호 참조(2026-12-05 기준 약 121개)를 `see_also` 같은 필드로 구조화.
3. 필요해지면 Owl-Listener `plugin.json`의 범주 설명과 keywords 수집.
4. 라우터를 실제로 쓰면서 공통 그룹 대응표가 후보를 알맞게 좁히는지 확인하고 조정.

## 막힌 점

없음.
