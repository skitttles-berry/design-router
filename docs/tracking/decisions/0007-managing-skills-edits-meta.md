# 0007 managing-skills 스킬이 meta.yaml을 편집한다

## 맥락

source를 추가하려면 저장소의 사본 구조, 디자인과 무관한 스킬, 분야와 그룹을 사람이 판단해 `repo/meta.yaml`을 고치고 sync를 실행해야 했다. 사용자는 GitHub 주소 하나로 등록이 끝나기를 원했다. 지금까지 `repo/meta.yaml`은 사람만 편집하는 파일이었다.

## 결정

프로젝트 스킬 `managing-skills`가 `repo/meta.yaml`을 텍스트로 편집한다(주석, 순서, 서식 보존). 스킬은 저장소를 분석한 결과를 한 번 보여 주고 승인을 받은 뒤 등록, 검증, 커밋까지 한다. push는 하지 않는다. `scripts/sync.py`는 여전히 meta.yaml을 읽기만 하며 동작을 바꾸지 않는다. 새 source만 인덱스에 넣기 위해, 스킬이 분석용으로 만든 clone을 그대로 두고 `--offline`으로 인덱스를 만든다. 스킬 본체는 `.agents/skills/managing-skills/`에 두고 `.claude/skills/managing-skills`에서 링크해 Claude Code와 Codex가 함께 쓴다.

## 대안

- **확인 없이 자동 등록**: 더 편하지만 사본 선택과 제외 판단을 등록 전에 고칠 기회가 없다. 채택하지 않았다.
- **sync.py에 source 하나만 받는 옵션 추가**: 스킬이 이미 clone을 만들므로 필요 없다. 채택하지 않았다.
- **사용자 전역 위치에 스킬 배치**: 어느 폴더에서나 호출할 수 있지만 스킬이 프로젝트 경로를 따로 알아야 한다. 채택하지 않았다.

## 결과

- source 추가, 제거, 최신화 절차의 상세는 스킬 한 곳에 있다. `docs/operations.md`에는 호출 방법만 남는다.
- 추가와 제거는 내려받은 clone이 index.yaml의 커밋과 어긋나 있으면 시작하지 않는다. 무관한 source의 변경이 같은 커밋에 섞이지 않게 하기 위해서다.
- 스킬의 규칙이 프로젝트 문서와 어긋나지 않도록, 스킬은 문서의 규칙을 옮겨 적지 않고 실행할 때 읽는다.
- skill-creator 검증기(`quick_validate.py`)가 `argument-hint` 키를 거부하므로 SKILL.md frontmatter에는 `name`과 `description`만 둔다. 호출 형식은 `docs/operations.md`의 표에 적는다.
