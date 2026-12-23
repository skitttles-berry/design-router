# 설정

스킬 끄기와 켜기, 우선순위 지정과 해제, 사용 기록 켜기와 끄기를 다룬다. 사용자 모드의 설정 파일 `<home>/overrides.yaml`만 고치며, 사용 기록 켜기는 필요하면 `<home>/.gitignore`에 한 줄을 더한다. 등록 목록과 생성 파일은 바꾸지 않는다. 한 요청에 여러 동작이 있으면 확인 한 번, 커밋 하나로 처리한다.

아래에서 `S`는 `<skill>/scripts`를 가리킨다.

## 1. 시작 조건

`SKILL.md`의 "시작 조건" 1번을 확인한다. 작성자 모드이면 사용자 모드 전용 동작이라고 알리고 끝낸다. 아무것도 바꾸지 않는다. 사용자 모드이면 2번을 확인한 뒤, `../../docs/contracts.md`의 "overrides.yaml (사용자 설정)"과 `../../docs/business-rules.md`의 "사용자 설정"을 읽는다.

## 2. 대상 확인

```bash
uv run $S/registry_status.py --home <home> --json
git -C <home> diff HEAD -- overrides.yaml .gitignore
git -C <home> status --porcelain -- overrides.yaml .gitignore
```

- `problems`에 `overrides.yaml 을 적용하지 않음`이 있으면 중단한다. 적힌 이유와 파일 경로, 고칠 부분을 알리고 파일은 고치지 않는다. 형식이 틀린 파일에 항목을 더해도 적용되지 않기 때문이다.
- `diff`에 나온 변경이나 추적하지 않는 설정 파일(`??`)은 사용자가 손으로 고친 것이다. 이번에 담을 파일이면 확인 단계에서 "이번 커밋에 함께 들어가는 변경"으로 보여 준다.

| 동작 | 대상의 조건 |
|---|---|
| 끄기, 우선순위 지정 | 등록 목록에 있어야 한다. source id는 위 출력의 `distributed_sources[]`, `sources[]`에서 대소문자를 무시하고 찾는다. skill id는 아래 명령으로 확인한다. 없으면 그 id를 거부하고 등록되지 않았다고 알린다. 파일에는 등록 목록의 표기를 적는다. |
| 켜기, 우선순위 해제 | 설정 파일에 있는 id여야 한다. 등록 목록에 없어도 뺀다. |
| 우선순위 지정 | 값이 정수여야 한다. 아니면 정수를 묻는다. |

```bash
uv run <skill>/../using-design-skills/scripts/find_skills.py show <skill id> --include-disabled --home <home> --json   # 종료 코드 0: skills[0].id가 등록 목록의 표기, 1: 등록되지 않음
```

- 켜려는 스킬이 설정에 없고 그 source가 꺼져 있으면, source를 끈 동안에는 일부 스킬만 켤 수 없으므로 `enable <owner>/<repo>`로 source를 켜라고 알린다.
- 켜려는 source의 스킬이 따로 꺼져 있으면 그 스킬은 계속 꺼져 있다고 알린다.
- 이미 원하는 상태여서 두 파일 모두 바뀔 것이 없으면 "변경 없음"으로 보고하고 끝낸다.

사용 기록을 켤 때는 `.gitignore`에 기록 파일을 추적하지 않게 하는 줄이 있는지 확인한다. 종료 코드가 0이 아니면 `/usage.jsonl` 줄을 더할 변경에 넣는다.

```bash
rg -q -x -F '/usage.jsonl' <home>/.gitignore; echo "exit=$?"
```

## 3. 확인 (한 번)

바뀔 내용을 보여 주고 한 번 확인받는다. 해당 없는 줄은 생략한다.

```
## 스킬 설정 변경

- 끄기: <id> (<source 전체, 스킬 <n>개 | 스킬 하나>)
- 켜기: <id>
- 우선순위: <id> <지금 설정값 | 설정 없음> -> <정수 | 해제(등록 목록의 값)>
- 사용 기록: <켜기 | 끄기>
- 고칠 파일: <home>/overrides.yaml <(새로 만듦)>, <home>/.gitignore (`/usage.jsonl` 추가)
- 이번 커밋에 함께 들어가는 변경: <커밋하지 않은 기존 변경>
- 거부한 id: <id와 이유>

이대로 바꾸고 커밋할까요? (예 / 아니오)
```

- 사용 기록을 켤 때는 기록하는 항목(시각, 요청 종류, 그룹, 스킬 id, 시안 수와 고른 번호)과 기록하지 않는 항목(요청 문장, 프로젝트 경로, 파일 이름), 저장 위치(`<home>/usage.jsonl`, 커밋하지 않음)를 함께 적는다.
- 사용 기록을 끌 때는 이미 쌓인 `usage.jsonl`을 지우지 않는다고 적는다.
- 거절하면 아무것도 바꾸지 않고 끝낸다.

## 4. 파일 수정

고칠 파일이 이미 있으면 데이터 폴더 밖 임시 파일에 복사하고 경로를 기억해 둔다. 없던 파일이면 이번에 새로 만든다는 사실을 기억해 둔다.

```bash
backup=$(mktemp "${TMPDIR:-/tmp}/managing-design-skills-overrides.XXXXXX") && cp <home>/overrides.yaml "$backup" && echo "$backup"
```

필요한 줄만 텍스트로 고친다. 기존 주석, 항목 순서, 들여쓰기, 서식을 보존하고, YAML을 읽어 통째로 다시 출력하지 않는다.

- **파일이 없다**: `version: 1`을 첫 줄에 적고 이번에 쓰는 키만 넣어 만든다.
- **키가 없다**: 파일 끝에 키를 더한다. 마지막 줄에 줄바꿈이 없으면 먼저 넣는다.
- **끄기**: `disable` 목록의 끝에 기존 항목과 같은 들여쓰기로 한 줄을 더한다. 흐름 목록(`[a, b]`)이면 `]` 앞에 더한다.
- **켜기**: `disable`에서 대소문자만 다른 것을 포함해 같은 id의 줄을 모두 지운다.
- **우선순위 지정**: `priority`에 같은 id(대소문자 무시)가 있으면 값만 바꾼다. 여러 번 있으면 마지막 것을 바꾼다. 없으면 끝에 `<id>: <정수>`를 더한다.
- **우선순위 해제**: 같은 id(대소문자 무시)의 줄을 모두 지운다.
- **사용 기록**: `usage_log`의 값을 `true`나 `false`로 바꾼다. 켤 때 필요하면 `.gitignore` 끝에 `/usage.jsonl` 줄을 더한다.

항목을 지울 때 다른 줄에 있는 주석은 남긴다. 마지막 항목을 지웠으면 키는 값 없이 남겨도 된다. 값이 없는 키는 적지 않은 것과 같다.

## 5. 검증

```bash
uv run $S/registry_status.py --home <home> --json
```

`problems`에 `overrides.yaml 을 적용하지 않음`이 없고, `overrides`의 `disabled_sources`, `disabled_skills`, `priority`, `usage_log`가 확인받은 내용과 같아야 한다. 다르면 커밋하지 않고 고친 파일을 임시 파일로 되돌린다. 새로 만든 파일은 지운다. 이유를 알리고 끝낸다.

## 6. 커밋과 보고

`../../docs/contracts.md`의 "데이터 폴더 커밋"을 읽고 따른다. 제목은 `chore(repo): 스킬 설정 변경`(사용자의 언어로 쓴 같은 형식의 제목), 본문은 바뀐 id를 한 줄에 하나씩 적는다. 사용 기록 동작은 `usage_log: true` 또는 `usage_log: false` 한 줄을 적는다. 담는 파일은 `overrides.yaml`이고, `.gitignore`는 이번에 고쳤을 때만 담는다.

```bash
git -C <home> add -- overrides.yaml                                             # 추적하지 않는 파일일 때만. 경로를 지정한 commit은 추적하는 파일만 담는다
git -C <home> commit -m "<제목>" -m "<본문>" -- overrides.yaml [.gitignore]
git -C <home> show --stat --format='%H %s' HEAD                                 # 들어간 파일 확인
```

- 커밋에 실패하면 고친 파일은 그대로 둔다. 설정은 이미 적용된 상태다. `SKILL.md`의 "실패 처리"에 따라 원인을 알리고, 원인을 해결한 뒤 실행할 위 커밋 명령을 실제 값으로 채워 보여 준다.
- `SKILL.md`의 "결과 보고" 형식으로 보고한다. 대상과 변경에는 source가 아니라 바뀐 id와 설정을 적고, 다음 디자인 요청부터 적용된다고 알린다.
- 이번 실행에서 `mktemp`로 만든 파일은 커밋, 거절, 실패, 변경 없음 어느 경우에도 `rm -f <경로...>`로 지운다.
