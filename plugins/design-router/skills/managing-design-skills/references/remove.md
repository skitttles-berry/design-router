# 제거

등록된 source를 라우팅 대상에서 빼고 clone 폴더를 지운다. 사용자 확인 한 번을 거친 뒤 인덱스를 다시 만들고, source를 언급한 문서를 고치고(데이터 폴더가 든 git 작업 트리가 있을 때만), 커밋한다.

아래에서 `S`는 `<skill>/scripts`를 가리킨다.

## 1. 시작 조건

`SKILL.md`의 "시작 조건" 1~5를 확인한다. 최신화 도중 사용자가 "source 제거"를 고른 경우는 `references/refresh.md`의 "3. 결과별 처리"에 있는 "source 제거" 항목을 따른다.

## 2. 대상 지정

대상은 id, GitHub 주소, 저장소 이름 중 하나로 받는다. 대소문자를 무시하고 비교한다.

- 주소는 `uv run $S/registry_status.py --parse-url "<주소>"`로 id를 구한다.
- `uv run $S/registry_status.py --home <home> --json`의 `sources[]`에서 찾는다. 저장소 이름만 받았으면 id의 `/` 뒤 부분과 비교한다.
- 사용자 모드에서 대상이 `distributed_sources[]`에 있으면 거부한다. 배포 목록의 source이며 배포 목록은 작성자가 관리하므로 이 스킬로 제거할 수 없고 `disable <id>`로 끌 수 있다고 알리고 끝낸다. 아무것도 바꾸지 않는다. 같은 id가 사용자 목록에도 있으면 그 항목은 배포 사본에 가려 쓰이지 않으며, 다음 배포 사본 갱신(최신화)에서 사용자 목록에서 빠진다고 함께 알린다.
- 저장소 이름이 여러 source에 걸리면(예: `skills`) 후보 id를 보여 주고 어느 것인지 묻는다.
- 등록되지 않은 대상이면 등록된 source 목록을 보여 주고 끝낸다. 아무것도 바꾸지 않는다.
- `<home>/meta.yaml`에서 이미 지워진 대상(`pending_remove[]`)이면 아래 "직접 지운 항목"으로 처리한다.

## 3. 확인 자료 수집

- **빠지는 스킬 수**: `sources[]`의 `skills`.
- **이 source만 쓰던 분야**: `<home>/index.yaml`에서 이 source의 스킬 분야 중 다른 source에는 없는 것. `category_groups`에는 그대로 남기며 지우지 않는다.
  ```bash
  uv run --quiet --with 'pyyaml>=6' python - '<owner>/<repo>' <<'EOF'
  import sys, yaml
  idx = yaml.safe_load(open("<home>/index.yaml", encoding="utf-8"))
  mine, others = set(), set()
  for src in idx["sources"]:
      cats = {s.get("category") for s in src["skills"]} - {None}
      (mine if src["id"].lower() == sys.argv[1].lower() else others).update(cats)
  print(sorted(mine - others))
  EOF
  ```
- **문서 언급 위치**: 데이터 폴더가 더 큰 git 작업 트리 안에 들어 있을 때만 찾는다(작성자 모드의 저장소 `repo/` 등). 먼저 작업 트리 최상위와 그 안에서 데이터 폴더의 위치를 구한다.
  ```bash
  git -C <home> rev-parse --show-toplevel   # <top>
  git -C <home> rev-parse --show-prefix     # <prefix>, 예: repo/
  ```
  `<prefix>`가 비어 있으면 데이터 폴더 자체가 저장소 최상위다(사용자 모드). 고칠 문서가 없으므로 이 항목은 "없음"이다. 비어 있지 않으면 그 작업 트리가 추적하는 문서 가운데 데이터 폴더 밖의 것을 id와 owner 이름으로 찾는다. 결정 기록은 작성 시점의 기록이므로 제외한다. 이 검색은 고칠 곳을 찾는 일이므로 "실행 중에는 프로젝트 문서를 읽지 않는다"의 예외다.
  ```bash
  git -C <top> ls-files -z -- '*.md' ':(exclude)<prefix>' ':(exclude)docs/tracking/decisions/**' | (cd <top> && xargs -0 rg -n -i --color=never -e '<owner>/<repo>' -e '<owner>')
  ```
  문서에는 등록 목록 전체의 수치를 적지 않으므로 수치는 찾지 않는다. owner 이름이 다른 낱말과 겹치면 결과를 읽고 이 source를 가리키는 줄만 고른다. 저장소 이름이 고유하면(예: `impeccable`) 저장소 이름으로도 한 번 더 찾는다.

## 4. 확인 (한 번)

````
## <owner>/<repo> 제거 제안

- 제거할 source: <owner>/<repo>
- 라우팅 대상에서 빠지는 스킬: <N>개
- 지울 폴더: <home>/<owner>/<repo>/ <(비게 되면 <home>/<owner>/도 지움)>
- 이 source만 쓰던 분야: <목록 | 없음> (category_groups에는 그대로 남김)
- 문서 언급 위치와 수정안 (작업 트리가 없으면 없음):
  - <파일:줄> <현재 문구> -> <고칠 문구 | 줄 삭제>
- 이번 커밋에 함께 들어가는 변경: <meta.yaml의 기존 미커밋 편집 요약 | 없음>
- <home>/meta.yaml에서 지울 원문:
```yaml
<항목과 바로 위 주석 줄>
```

승인하시면 제거와 검증을 거쳐 커밋합니다. 거절하시면 아무것도 바꾸지 않습니다.
````

수정 요청(문서 수정안, 분야 처리 등)이 오면 다시 계산해 제안 전체를 다시 보여 준다. 거절하면 아무것도 바꾸지 않고 끝낸다.

## 5. 실행과 검증

1. `<home>/meta.yaml`에서 항목과 그 바로 위에 붙은 주석 줄(빈 줄 없이 이어진 `#` 줄)을 지운다. 항목 사이의 빈 줄이 두 개로 겹치지 않게 하나를 함께 지운다. 지울 빈 줄은 항목(주석 포함)의 바로 앞의 빈 줄 하나(앞에 빈 줄이 없는 `sources:` 바로 아래 첫 항목이면 바로 뒤의 빈 줄 하나)다. 마지막 항목을 지워 남은 항목이 없으면 `sources:` 줄을 `sources: []`로 바꾼다.
2. `SKILL.md`의 "검증 명령"을 실행한다. 이때 stderr의 `warn: meta.yaml 에 없는 clone <owner>/<repo>`가 이 source에 한 번 나오면 정상이다.
3. 다음을 모두 확인한다.
   - 종료 코드가 0이다.
   - `git diff --numstat`의 추가 줄 수(첫 번째 열)가 두 생성 파일 모두 0이다. 마지막 항목을 지운 경우에는 빈 목록 줄(`sources: []`, `skills: []` 등)이 더해지므로, `git diff`에서 더해진 줄이 그런 빈 목록 줄뿐인지 확인한다.
   - 다시 실행했을 때 두 생성 파일의 해시가 같다.
4. 검증에 통과하면 clone 폴더를 지운다(`SKILL.md`의 "쓰기 범위" 명령). 이어 `uv run <skill>/../../scripts/sync.py --home <home> --offline`을 다시 실행해 종료 코드가 0이고, 2번의 `meta.yaml 에 없는 clone` 경고가 사라졌고, 두 생성 파일의 해시가 3번에서 기록한 값과 같은지 확인한다.
5. 3번에서 문서 언급을 찾았으면 고친다. 대상은 3번의 검색 결과에 나온 파일뿐이다. 이 source를 예로 든 문장은 예를 빼거나 남은 source의 예로 바꾸고, 사실과 달라진 문장만 고친다. 작업 트리 최상위의 `CLAUDE.md`와 `AGENTS.md`가 같은 내용이면 한쪽을 고칠 때 다른 쪽도 같게 맞추고 `diff <top>/CLAUDE.md <top>/AGENTS.md`로 같은지 확인한다. 문체는 고치는 문서의 기존 문체를 따른다.
6. 커밋한다. 경로에는 바뀐 생성 파일, `meta.yaml`, 고친 문서(`<top>` 기준 절대 경로)를 지정한다. 제목은 `chore(repo): <repo> source 제거`(사용자 모드에서는 사용자의 언어로 쓴 같은 형식의 제목), 본문은 `<owner>/<repo>`다.

검증에 실패하면 `cp <기억한 경로> <home>/meta.yaml`로 되돌리고 `uv run <skill>/../../scripts/sync.py --home <home> --offline`으로 인덱스를 다시 만든다. clone은 지우지 않는다. 커밋하지 않고 실패한 항목과 출력 원문을 보고한다.

## 직접 지운 항목

사람이 `<home>/meta.yaml`에서 항목을 미리 지워 둔 경우(미처리 제거)도 같은 확인과 절차를 따른다. 5번의 1번 단계만 건너뛴다. 확인 제안의 "지울 원문" 대신, 마지막 커밋에 있던 원문을 보여 준다.

```bash
git -C <home> show HEAD:./meta.yaml
```

- **여러 개**: 미처리 제거가 여럿이면 한 번의 확인에 모두 나열하고, 인덱스 생성 한 번, 커밋 하나로 처리한다. 제목은 `chore(repo): source <N>개 제거`, 본문은 제거한 id를 한 줄에 하나씩 적는다. 하나뿐이면 일반 제목 형식을 쓴다.
- **일부나 전부 거절**: 거절된 항목의 원문(바로 위 주석 줄 포함)을 `git -C <home> show HEAD:./meta.yaml`에서 가져와 원래 자리에 되돌려 넣는다. 원래 자리는 마지막 커밋에서 그 항목 바로 앞에 있던 source의 뒤다. 앞 source가 없으면 `sources:` 바로 아래다. 원문을 가져올 수 없으면(마지막 커밋에도 없음) 그대로 두고 미처리 제거가 남아 있다고 보고한다. 거절되지 않은 항목은 계속 처리한다.
- **검증 실패**: 같은 방법으로 모든 대상 항목을 되돌려 넣고 `uv run <skill>/../../scripts/sync.py --home <home> --offline`으로 인덱스를 다시 만든다. clone은 지우지 않는다. 커밋하지 않는다.

## 보고

`SKILL.md`의 "결과 보고" 형식을 쓴다. 빠진 스킬 수, 지운 폴더, 고친 문서 위치, 이 source만 쓰던 분야가 `category_groups`에 남았다는 사실, 커밋 해시, push하지 않았다는 사실을 적는다.
