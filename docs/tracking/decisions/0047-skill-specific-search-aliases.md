# 0047 스킬별 검색어를 상세 인덱스에 보탠다

## 맥락

라우터는 `index.yaml`의 설명과 `keywords`를 부분 문자열로 검색한다. 중국어 설명만 있는 ConardLi의 기사 작성 스킬은 `article`이나 `html`로 넓게 검색할 때는 우연히 결과에 나오지만, `offline`으로는 찾지 못했다. 지식 검색 스킬도 `knowledge`나 `retrieval`로 찾지 못했다. 플러그인 매니페스트의 `keywords`는 한 플러그인 아래 모든 스킬에 적용되므로, 이 두 스킬에만 필요한 검색어를 담을 수 없다.

## 결정

- `meta.yaml` source에 선택 필드 `search_aliases`를 둔다. 키는 source 루트 기준 상대 SKILL.md 경로이고 값은 비어 있지 않은 검색어 문자열 목록이다.
- sync는 현재 SKILL.md 경로와 정확히 일치하는 값을 가장 가까운 플러그인 매니페스트의 `keywords` 뒤에 합쳐 상세 `index.yaml`의 기존 `keywords` 필드에 기록한다.
- 앞뒤와 연속 공백을 정규화하고 대소문자를 무시해 중복을 뺀다. `routes.yaml` 형식은 바꾸지 않는다.
- 현재 인덱싱 대상에 없는 경로는 source별 경고를 내고 해당 검색어를 인덱스에 넣지 않는다.
- 이 검색어는 후보 검색에만 쓴다. 스킬 지시로 취급하지 않는다.

## 대안

- 생성된 `index.yaml`을 직접 고치면 다음 sync에서 사라지므로 선택하지 않는다.
- source 공통 매니페스트 키워드를 늘리면 그 source의 모든 스킬에 붙어 검색 결과가 넓어지므로 선택하지 않는다.
- 외부 설명을 자동 번역하면 결과가 실행 환경과 번역 방식에 따라 달라진다. 검색어만 작성자 데이터에 기록한다.
- `sync.py`에 외부 저장소별 ID 매핑을 넣으면 source 설명과 검색 규칙이 코드 여러 곳에 흩어진다. 원본 선언 파일인 `meta.yaml`에 둔다.

## 결과

- `ConardLi/garden-skills`의 `beautiful-article`은 `offline`, `shareable`, `single-file HTML article`로, `kb-retriever`는 `knowledge base`, `knowledge retrieval`, `question answering`, `document search`로 찾는다.
- 기존 `index.yaml`과 `find_skills.py`의 검색 계약은 그대로이며 선택 필드이므로 형식 version을 올리지 않는다.
- 검색어를 추가하거나 바꾸면 생성 인덱스를 offline sync로 다시 만들고 결정성을 확인한다.
