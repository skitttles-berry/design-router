# 0016 합쳐진 등록 목록은 공용 모듈 하나가 읽는다

## 맥락

사용자 모드에서 배포 사본과 사용자 목록을 합치는 규칙(배포 사본 우선, 대소문자를 무시한 id 비교, 남은 source의 routes만 사용)이 `find_skills.py`와 `data_home.py`의 `ensure`에 따로 구현되어 있었다. sync의 미등록 clone 경고도 배포 사본 id를 따로 읽었고, 이곳만 대소문자를 구분해 비교했다. 아키텍처 검토에서 이 개념이 여러 module에 흩어져 이미 어긋나기 시작했다고 보았다.

## 결정

- 공용 모듈 `common.py`에 `load_registry()`를 두어 합쳐진 등록 목록(모드, meta, source, routes 항목)을 돌려준다. 목록 파일을 읽을 수 없으면 경로와 모드를 담은 `ListError`를 내고, 종료 코드와 안내 문구는 부르는 스크립트가 정한다.
- `find_skills.py`와 `data_home.py`의 `ensure`가 이 모듈을 쓴다. 두 스크립트의 출력은 바뀌지 않는다.
- sync의 미등록 clone 경고는 id를 대소문자를 무시하고 비교한다. sync는 인덱스가 아직 없을 때(처음 준비)도 실행되므로 합쳐진 등록 목록 대신 배포 사본의 meta만 읽는다.
- `registry_status.py`는 범위에서 뺀다. 문제를 만나도 멈추지 않고 모두 모아 보고하는 진단 도구라서 목록마다 따로 읽은 결과가 필요하다.

## 대안

- **`registry.py`를 따로 둠**: 스크립트는 `common.py`만 import한다는 0012의 규칙을 바꿔야 해서 고르지 않았다.
- **`registry_status.py`도 같은 모듈을 씀**: 위 이유로 고르지 않았다.

## 결과

- 두 목록의 우선순위를 바꿀 때 고칠 곳이 `common.py` 한 곳이다. 합치는 규칙의 테스트는 `tests/test_registry.py`가 함수를 직접 부른다.
- 같은 목록 안에 같은 source id가 두 번 있으면 앞의 것만 남긴다. 전에는 `find_skills.py`가 둘 다 보여 주었다.
