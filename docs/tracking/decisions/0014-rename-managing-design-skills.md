# 0014 등록 관리 스킬의 이름을 managing-design-skills로 바꾼다

## 맥락

등록 관리 스킬의 이름 `managing-skills`는 무엇을 관리하는지 드러내지 않았다. 사용자의 컴퓨터에는 다른 플러그인의 스킬도 함께 설치되므로, 이름만 보고 디자인 스킬 저장소를 관리하는 스킬인지 알기 어려웠다. 0011에서는 두 스킬의 이름을 그대로 두기로 했으나, 사용자가 이번에 등록 관리 스킬만 이름을 바꾸기로 했다.

## 결정

- 스킬 이름과 폴더를 `managing-design-skills`로 바꾼다. 호출은 Claude Code에서 `/design-router:managing-design-skills`, Codex에서 `$design-router:managing-design-skills`다.
- 이름으로 부를 때만 동작한다는 규칙, 동작, 확인 횟수는 그대로다.
- 라우터 스킬 `using-design-skills`의 이름은 그대로 둔다.
- 결정 기록은 작성 시점의 기록이므로 옛 이름을 고치지 않는다.

## 대안

- **이름을 그대로 둠**: 0011의 결정이었으나 사용자가 바꾸기로 했다.

## 결과

- 옛 이름 `/design-router:managing-skills`로는 더 이상 부를 수 없다. 설치자는 플러그인을 업데이트한 뒤 새 이름으로 부른다.
- 이미 준비된 사용자 모드 데이터 폴더의 `meta.yaml` 머리말 주석에는 옛 이름이 남는다. 주석이라 동작에는 영향이 없다.
