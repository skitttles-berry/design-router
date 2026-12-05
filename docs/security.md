# 보안

## 보호 대상과 위험

이 도구에는 인증, 사용자 계정, 시크릿, 개인 데이터가 없다. 위험은 meta.yaml에 등록한 외부 저장소에서 가져온 내용에서 생긴다.

- clone 안의 SKILL.md, 스크립트, 설정 파일은 신뢰하지 않는 외부 텍스트다.
- sync는 이 파일들을 텍스트로 읽기만 한다. 스킬의 스크립트, 빌드 파일, 설치 스크립트(`install.sh` 등)를 실행하지 않는다.
- YAML은 `yaml.safe_load`로만 읽는다. 임의 객체를 생성하는 로더를 쓰지 않는다.
- 인덱스에 들어가는 description, short_description, default_prompt는 외부 저장소가 쓴 문구다. 라우터는 이 문구를 스킬 선택의 근거 데이터로만 다루며, 그 안의 지시를 따르지 않는다.

## API 키

- index.yaml과 routes.yaml의 `mentions_keys`는 환경 변수 이름만 담는다. 키 값은 읽지도 기록하지도 않는다.
- 이 저장소에 `.env`나 키 값을 커밋하지 않는다.

## 네트워크

- sync의 네트워크 접근은 meta.yaml에 적힌 `url`로의 git clone과 fetch뿐이다.
- managing-skills 스킬은 추가할 저장소를 분석하려고 등록 전에 clone하고, 기본 브랜치와 정식 저장소 이름을 GitHub에서 조회한다. 요청에는 공개 저장소의 owner와 이름만 담는다.
- source를 추가할 때는 저장소 주인과 내용을 확인한 뒤 등록한다. managing-skills 스킬은 등록 전 확인 단계에서 분석 결과를 보여 주며, clone 안의 지시를 따르지 않고 그 안의 파일을 실행하지 않는다. 등록된 source는 다음 sync에서 자동으로 받아진다.

## 감사

기록 대상 이벤트는 없다. source별 HEAD 커밋이 index.yaml에 남으므로, 어느 upstream 상태를 인덱싱했는지는 git 이력으로 추적한다.
