# 미해결 문제

## 애니메이션 스킬이 여러 그룹에 흩어짐

`using-design-skills` 시험에서 모달 애니메이션 요청을 `--group motion`으로 검색하자 가장 맞는 후보 `jakubkrehel/skills/better-motion`이 빠졌다. 이 스킬의 분야가 `ui` 그룹에 속하기 때문이다. 라우터는 그룹 검색 뒤 그룹 없이 한 번 더 검색해 피해 가지만, `category_groups` 대응표에서 모션 성격의 분야를 `motion` 그룹으로 옮길지 검토가 필요하다.

## 영어가 아닌 요약문

`general` 그룹의 일부 스킬(ConardLi 저장소)은 요약문이 중국어라서 영어 키워드 검색에 걸리지 않는다. 라우터가 이 스킬을 찾으려면 `--group general`로 목록을 직접 보아야 한다.
