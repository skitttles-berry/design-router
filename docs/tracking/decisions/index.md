# 결정 기록

| 번호 | 제목 |
|---|---|
| 0001 | [분야는 저장소 고유 명칭을 그대로 쓴다](0001-repo-native-categories.md) |
| 0002 | [API 키 언급은 참고 정보로만 기록한다](0002-mentions-keys-reference-only.md) |
| 0003 | [요약은 기존 문구에서 결정적으로 추출한다](0003-deterministic-summary.md) |
| 0004 | [라우팅용 축약 인덱스를 별도 파일로 둔다](0004-separate-routes-index.md) |
| 0005 | [저장소 고유 분야 위에 공통 그룹을 별도 필드로 둔다](0005-category-groups.md) |
| 0006 | [문서에 등록 목록 전체의 수치를 적지 않는다](0006-no-volatile-counts-in-docs.md) |
| 0007 | [managing-skills 스킬이 meta.yaml을 편집한다](0007-managing-skills-edits-meta.md) |
| 0008 | [using-design-skills 라우터가 등록 스킬을 신뢰하고 실행한다](0008-design-skill-router.md) |
| 0009 | [두 스킬을 플러그인 하나로 배포하고 데이터는 별도 폴더에 둔다](0009-plugin-distribution.md) |
| 0010 | [무료로 쓸 수 없는 스킬은 등록하지 않는다](0010-free-use-only.md) |
| 0011 | [실행 환경 안내를 플러그인 문서에 두고 스킬은 필요한 절만 읽는다](0011-environment-guide-and-section-reading.md) |
| 0012 | [스크립트는 공용 모듈을 함께 쓰고 자동 테스트로 동작을 지킨다](0012-common-module-and-tests.md) |
| 0013 | [라우터는 안내형 요청에 답하고 시안 비교와 정리를 돕는다](0013-guidance-requests-and-draft-cleanup.md) |
| 0014 | [등록 관리 스킬의 이름을 managing-design-skills로 바꾼다](0014-rename-managing-design-skills.md) |
| 0015 | [라우터는 요청마다 등록 스킬 여러 개를 연계한다](0015-skill-chaining.md) |
| 0016 | [합쳐진 등록 목록은 공용 모듈 하나가 읽는다](0016-merged-registry-module.md) |
| 0017 | [최신화 판정 자료는 sync가 만든다](0017-sync-refresh-report.md) |
| 0018 | [ensure는 SKILL.md가 직접 가리키는 폴더 밖 파일을 함께 받는다](0018-ensure-follows-references.md) |
| 0019 | [순수 함수는 바이트코드 쓰기를 끈 하위 프로세스에서 import해 시험한다](0019-pure-function-tests.md) |
| 0020 | [data_home.py의 임시 폴더 교체 절차는 하나로 모으지 않는다](0020-no-shared-staging-helper.md) |
| 0021 | [시안 고르기는 새 대화에서 이어 할 수 있다](0021-resume-draft-selection.md) |
| 0022 | [스킬의 추천 관계를 인덱스에 모으고, 선택 필드 추가는 형식 번호를 올리지 않는다](0022-see-also-and-version-rule.md) |
| 0023 | [등록 스킬의 외부 동작을 알리고 사용 통계는 끌 수 있으면 끈다](0023-disclose-external-behavior.md) |
| 0024 | [새 기기 설치 시험에서 어긋난 동작을 규칙으로 막는다](0024-fresh-install-test-fixes.md) |
| 0025 | [README에는 처음 쓰는 사람에게 필요한 내용만 두고 대표 이미지를 더한다](0025-readme-for-first-time-users.md) |
| 0026 | [README를 한국어로만 쓴다](0026-korean-only-readme.md) |
| 0027 | [필수 도구를 확인하고 빠진 도구만 승인받아 설치한다](0027-approved-tool-install.md) |
| 0028 | [design-router의 사용 흐름과 승인 경계를 명확히 한다](0028-design-router-ux.md) |
| 0029 | [생성 인덱스 쌍을 잠금과 복구 기록으로 게시한다](0029-generated-index-transaction.md) |
| 0030 | [공용 모듈을 여러 개 두고 스크립트끼리는 import하지 않는다](0030-shared-modules.md) |
| 0031 | [meta.yaml을 쓰기 전에 검증하고, id가 잘못된 source는 목록에서 뺀다](0031-meta-validation.md) |
| 0032 | [사용자 설정은 목록을 읽을 때 적용하고 사용자 모드에서만 읽는다](0032-user-overrides.md) |
| 0033 | [최신화할 source를 지정할 수 있게 하고, 실패한 source를 건너뛰는 동작은 옵션으로 둔다](0033-partial-refresh.md) |
| 0034 | [사용 기록은 사용자가 켰을 때만 등록 목록의 값으로 남긴다](0034-usage-log.md) |
| 0035 | [규칙 문서의 절을 읽기 전용 스크립트로 뽑는다](0035-read-sections.md) |
| 0036 | [배포 사본 교체는 잠금 안에서 하고 점검 명령은 복구하지 않는다](0036-doctor-and-dist-swap.md) |
| 0037 | [플러그인 매니페스트의 키워드를 상세 인덱스에 담는다](0037-manifest-keywords.md) |
| 0038 | [라우터의 절차 문서를 읽는 시점별로 나누고, 상한은 시작할 때 읽는 분량에 둔다](0038-read-by-stage.md) |
| 0039 | [새로 받은 커밋은 악성 신호를 검사한 뒤에만 적용한다](0039-scan-before-apply.md) |
| 0040 | [데이터 폴더 상태와 등록 목록, 배포 갱신을 역할별 공용 모듈에 둔다](0040-data-folder-modules.md) |
| 0041 | [처음 준비와 배포 목록 갱신은 필요한 파일만 받는다](0041-partial-clone-distribution-list.md) |
| 0042 | [clone의 외부 쓰기 경로를 차단한다](0042-reject-clone-metadata-symlinks.md) |
| 0043 | [clone을 다루는 Git hook을 실행하지 않는다](0043-disable-clone-git-hooks.md) |
| 0044 | [refresh-dist 커밋을 데이터 폴더 저장소에 고정한다](0044-pin-refresh-commit-root.md) |
| 0045 | [Git 메타데이터의 심볼릭 링크를 모두 거부한다](0045-recursive-clone-metadata-symlink-check.md) |
| 0046 | [추적되는 Git URL에 인증 정보를 넣지 않는다](0046-reject-credentials-in-tracked-urls.md) |
| 0047 | [스킬별 검색어를 상세 인덱스에 보탠다](0047-skill-specific-search-aliases.md) |
