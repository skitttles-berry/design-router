# 진행 현황

## 완료

- source 수집과 상세 인덱스 생성. MengTo 게임, codex, workflow 범주는 제외(2026-12-05 기준 69개).
- 라우팅 메타데이터 추출: 분야, 자동 호출 여부, openai.yaml 짧은 설명과 기본 프롬프트, argument-hint, 하위 명령, API 키 언급, 미리보기 경로.
- 라우팅용 축약 인덱스 `repo/routes.yaml` 생성.
- 경고: 이름 중복, 분야 없음, exclude 결과 없음 추가.
- source 관리 스킬 `managing-skills`: 주소로 추가, 제거, 전체 최신화, 현황 출력, meta.yaml에 직접 적어 둔 변경의 마무리. 동작마다 확인을 한 번 받고 커밋까지 한다.
- 공통 그룹: 저장소 고유 분야를 meta.yaml `category_groups`의 그룹으로 묶어 index.yaml과 routes.yaml에 `group` 필드로 기록.

검증 상태: 자동 테스트는 없다. `uv run scripts/sync.py --offline`의 종료 코드 0, 직전 커밋과 비교한 수치, 두 번 실행 결과의 해시 일치를 수동으로 확인했다. 추출 함수별 단위 테스트는 저장소에 없다(빌드됨, 자동 테스트 없음). managing-skills 스킬은 프로젝트 복사본에서 실제 저장소로 추가 승인과 거절, 중복 추가, 제거, 직접 적은 항목의 승인과 거절, 현황, 최신화를 수동으로 시험했다(2026-12-05).

## 남은 일 (우선순위순)

1. orchestration(라우터) 스킬 구현. 위치와 형식은 미정이며, routes.yaml로 후보를 좁히고 index.yaml에서 상세를 읽는 구조를 전제로 한다.
2. Owl-Listener `*/commands/*.md` 워크플로(2026-12-05 기준 34개)를 라우팅 단위로 수집. 여러 스킬을 순서대로 호출하는 복합 요청에 쓴다.
3. description 속 "For X use Y" 형식의 스킬 간 상호 참조(2026-12-05 기준 약 121개)를 `see_also` 같은 필드로 구조화.
4. 필요해지면 Owl-Listener `plugin.json`의 범주 설명과 keywords 수집.
5. 라우터를 만든 뒤 공통 그룹 대응표가 후보를 알맞게 좁히는지 확인하고 조정.

## 막힌 점

없음.
