# 점검

데이터 폴더와 실행 환경의 상태를 확인해 알린다. 아무것도 고치지 않고 커밋하지 않는다. 고치는 일은 사용자가 결과를 보고 따로 요청한다.

## 절차

1. 데이터 폴더를 다루는 다른 스크립트보다 먼저 실행한다. `status`나 `registry_status.py`는 중단된 작업을 이전 상태로 되돌리므로, 먼저 실행하면 원인을 볼 수 없다. 데이터 폴더가 없거나 비어 있어도 처음 준비를 시작하지 않는다.
   ```bash
   uv run <skill>/../../scripts/data_home.py doctor --json; echo "exit=$?"
   ```
   사용자가 경로를 지정했으면 `--home <경로>`를, 네트워크를 쓰지 말라고 했으면 `--offline`을 더한다.
2. 종료 코드 0과 1은 모두 stdout의 JSON을 읽는다. 1은 `fail`이 하나 이상 있다는 뜻이다. JSON이 없으면 `SKILL.md`의 "실패 처리"를 따른다.
3. `checks[]`를 순서대로 보여 준다. 판단에는 `status`만 쓴다. `detail`은 사람이 읽는 설명이며 원문 그대로 전한다.
4. `warn`이나 `fail`이 있으면 `../../docs/environment.md`의 "증상과 해결"을 읽고, 항목마다 아래 "해결 안내"를 덧붙인다. Codex에서 실행 중이고 쓰기나 네트워크가 막혔으면 `../../docs/environment.md`의 "Codex 권한 설정"도 안내한다.

## 해결 안내

"증상과 해결"은 `../../docs/environment.md`의 절이다. `<home>`은 출력의 `home`이다.

| `name` | `warn`이나 `fail`일 때의 안내 |
|---|---|
| `git`, `uv` | `../../docs/environment.md`의 "도구 사전 점검"에 따라 설치한다. |
| `data_folder` | `warn`: 처음 준비가 필요하다. 이 스킬의 현황 등 다른 동작을 부르면 준비를 시작한다. `fail`: 데이터 폴더가 아닌 경로이거나 읽을 수 없다. `DESIGN_ROUTER_HOME`이나 지정한 경로가 맞는지, 폴더의 권한이 맞는지 확인한다. |
| `writable` | "증상과 해결"의 종료 코드 4 행에서 쓰기 권한 안내를 따른다. |
| `pending_index_write`, `dist_swap` | 앞선 실행이 도중에 종료되었다. 현황을 한 번 실행하면 이전 상태로 되돌리거나 남은 파일을 정리한다. 그 뒤 다시 점검해도 남아 있으면 `detail`의 원인을 해결해야 한다. |
| `lists` | `.distributed/`의 파일이면 최신화가 배포 목록을 다시 받는다. `<home>/index.yaml`이나 `<home>/routes.yaml`이면 커밋된 내용으로 되돌린다(`git -C <home> restore -- index.yaml routes.yaml`). `<home>/meta.yaml`이면 `detail`에 나온 부분을 고친다. |
| `format_version` | 파일의 version이 읽는 값보다 크면 플러그인을 업데이트한다("증상과 해결"의 종료 코드 5 행). 작으면 최신화로 다시 만든다. |
| `leftovers` | 중단된 실행이 남긴 임시 항목이다. `.tmp-local-publish`는 다음 최신화가 마무리한다. 그 밖의 항목은 실행 중인 다른 명령이 없을 때 사용자가 지울 수 있다. |
| `overrides` | 설정을 적용하지 않았으면 끈 스킬이 다시 후보에 들어가므로, `detail`의 이유대로 `<home>/overrides.yaml`을 고친다. 등록 목록에 없는 id이면 `enable <id>`나 `priority <id> clear`로 뺀다. |
| `repo` | 데이터 폴더에 커밋할 수 없어 추가, 제거, 최신화, 설정 동작이 끝까지 진행되지 않는다. 사용자 정보가 없으면 `git -C <home> config user.name "<이름>"`, `git -C <home> config user.email "<이메일>"`을 실행한다. 저장소가 아니면 `git -C <home> init`을 실행한 뒤 데이터 폴더의 파일을 커밋한다. |
| `commit_signing` | 서명 도구와 키를 쓸 수 있으면 할 일이 없다. 커밋이 실패하면 "증상과 해결"의 커밋 서명 행을 따른다. 서명은 사용자의 보안 설정이므로 대신 끄지 않는다. |
| `dist_url_credentials` | `<home>/.distributed/source.yaml`에서 URL의 userinfo, query, fragment를 지우고 해당 인증 정보도 교체한다. 환경 변수로 배포 주소를 바꾸어도 이 점검은 계속한다. |
| `dist_remote` | "증상과 해결"의 종료 코드 4 행과 시간 초과 행을 따른다. |

`skipped`는 해당하지 않거나 앞선 문제 때문에 확인하지 못한 항목이다. 문제로 세지 않는다.

## 보고

```
## 점검 결과

- 데이터 폴더: <home> (<사용자 모드 | 작성자 모드 | 준비되지 않음>)
- 결과: <문제 없음 | 확인할 항목 <n>개, 고쳐야 할 항목 <n>개>
- [<status>] <name>: <detail>
  해결: <warn이나 fail이면 안내>
- 바꾼 것: 없음
```

고쳐야 할 항목은 `fail`, 확인할 항목은 `warn`이다.
