# 0043 clone을 다루는 Git hook을 실행하지 않는다

## 맥락

Git의 checkout과 clone은 저장소의 `core.hooksPath` 설정이나 `.git/hooks`에 있는 실행 파일을 부를 수 있다. 플러그인은 source clone의 코드를 실행하지 않고 텍스트로만 검사하고 적용한다고 규정한다. 로컬 Git 설정이나 hook 파일이 있으면 이 계약이 깨질 수 있다.

## 결정

- source clone을 읽거나 바꾸는 Git 호출에는 `core.hooksPath=/dev/null`을 명시한다. clone, fetch, checkout, reset과 관련 호출을 포함한다.
- 사용자 전역 Git 설정이나 clone의 로컬 설정에 등록된 hook도 실행하지 않는다.
- 사용자 데이터 폴더에서 `refresh-dist`가 수행하는 의도된 목록 커밋은 기존 Git hook 동작을 유지한다.

## 대안

- **clone 안의 hook 파일만 지움**: 사용자의 파일을 바꾸고 전역 `core.hooksPath`는 막지 못하므로 선택하지 않았다.
- **hook 실행을 허용하고 문서화함**: source clone을 텍스트로만 다룬다는 보안 계약을 지키지 못하므로 선택하지 않았다.

## 결과

- clone 내용을 검사하거나 적용하는 명령이 외부 hook 스크립트를 실행하지 않는다.
- `refresh-dist`의 명시적 커밋에는 사용자의 Git hook 설정이 적용된다.
