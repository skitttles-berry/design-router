# 0042 clone의 외부 쓰기 경로를 차단한다

## 맥락

clone 폴더가 데이터 폴더 안에 있어도 `.git`이나 `.git`의 쓰기 경로가 바깥을 가리키면 fetch, reset, 설정 갱신, `.git/info/attributes` 기록이 외부 git 저장소나 파일을 바꿀 수 있다. `.git/commondir`, `core.worktree`, 부모의 `GIT_DIR`과 `GIT_INDEX_FILE`도 Git의 쓰기 대상을 바꾼다. `.git/index` 심볼릭 링크에는 `ignore_attributes()`의 시각 갱신이 적용된다.

## 결정

- sync와 ensure는 데이터 폴더 안의 clone 경로와 그 상위 경로에 심볼릭 링크가 있으면 사용하지 않는다.
- 기존 clone의 `.git`이 심볼릭 링크이거나 디렉터리가 아니거나, git 메타데이터의 쓰기 경로가 링크를 포함하면 사용하지 않는다. `.git/commondir`도 거부한다. `.git`의 바로 아래, `info/attributes`, `refs`와 `logs` 아래, `objects`의 바로 아래를 확인한다.
- 공용 Git 실행기는 저장소 경로를 바꾸는 부모 `GIT_*` 환경 변수와 `GIT_CONFIG_COUNT` 설정 주입을 제거한다.
- `common.py`의 `is_safe_clone_path()`를 sync, ensure와 `scan_clone.py --unpack`이 사용하고 `ignore_attributes()`도 쓰기 전에 git 메타데이터를 다시 확인한다. 작업 트리를 바꾸는 Git 호출은 clone 경로를 `--work-tree`로 고정한다. clone hook 실행은 ADR 0043에서 다룬다.
- ensure는 `unsafe_path`로 건너뛰고 sync와 `scan_clone.py --unpack`은 오류 코드 1로 끝낸다. 사용자 목록 정리의 임시 링크는 원본의 같은 clone이 위 검사를 통과할 때만 사용한다.

## 대안

- **clone 폴더 경로만 확인함**: 내부 `.git` 링크를 통해 외부 메타데이터를 쓰는 일을 막지 못하므로 선택하지 않았다.
- **모든 `.git` 내용을 재귀 순회함**: 객체 수가 많은 저장소에서 매 sync마다 비용이 커지므로, git이 쓰는 메타데이터, 참조와 로그 경로를 확인한다.

## 결과

- 저장소 밖 경로로 이어지는 clone 링크나 git 메타데이터 설정을 통해 외부 파일을 수정하지 않는다.
- 안전하지 않은 clone은 사용자가 경로를 정리할 때까지 sync, ensure와 `scan_clone.py --unpack`에서 사용할 수 없다.
