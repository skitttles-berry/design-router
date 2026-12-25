# 실행 환경

보조 스크립트(`scripts/data_home.py`, 각 스킬의 `scripts/` 아래 스크립트)는 `uv run <스크립트>`로 실행하며, 데이터 폴더를 다룰 때 git을 쓴다. 이 문서는 필요한 도구, 실행이 실패했을 때의 증상과 해결, Codex에서 필요한 권한 설정을 다룬다. 사람과 에이전트가 함께 읽는다.

## 도구 사전 점검

GitHub 마켓플레이스 설치 명령(`claude plugin marketplace add owner/repo`, `codex plugin marketplace add owner/repo`)은 시스템의 Git을 실행한다. Git이 없으면 플러그인을 받기 전에 실패하므로 Git을 먼저 설치하거나 README의 "Git 없이 설치하기" 경로로 로컬 플러그인을 설치한다. 이 문서의 자동 설치 절차는 플러그인을 설치한 뒤 첫 스킬을 부를 때만 실행할 수 있다.

두 진입 스킬은 첫 보조 스크립트를 실행하기 전에 이 절을 읽고 따른다. `uv run`을 실행하지 않은 상태에서 PATH에 있는 실행 파일을 확인하고 `git --version`, `uv --version`을 각각 실행한다. 두 명령이 모두 성공하면 설치 안내를 하지 않고 스킬 절차를 이어 간다. 실행 파일은 있지만 버전 확인이 실패하면 실패한 명령과 오류를 알리고, PATH나 권한 확인 등 공식 수동 해결 방법을 안내한 뒤 멈춘다. 이 경우 자동 설치를 시도하지 않고 보조 스크립트도 실행하지 않는다.

git 또는 uv 실행 파일이 없으면 운영체제와 이미 설치된 패키지 관리자만 확인한다. 설치 전에 빠진 도구마다 공식 출처, 실행할 정확한 명령, 관리자 권한과 네트워크 사용, PATH 또는 셸 설정 변경, 운영체제 확인 창이나 패키지 관리자 확인 여부를 사용자에게 알리고 승인을 요청한다. 승인하지 않으면 설치하지 않고 멈춘다. 승인 뒤에는 표시한 명령만 실행하며 빠진 도구만 설치한다. 승인된 명령이 실패하면 오류와 원인을 알리고 멈춘다. 다른 설치 방법을 쓰려면 새 출처와 명령, 효과를 표시하고 별도 승인을 받아야 한다. 설치 후 `git --version`, `uv --version`을 다시 실행해 둘 다 성공해야 보조 스크립트를 실행한다. 하나라도 실패하면 오류를 알리고 멈춘다. PATH에 반영되지 않았을 수 있으므로 터미널이나 세션을 다시 시작한 뒤 두 버전을 확인하라고 안내한다. 다시 확인해도 실패하면 수동 해결 방법만 안내한다.

| 환경과 도구 | 사용할 설치 방법 |
|---|---|
| macOS 또는 Linux, 이미 설치된 Homebrew | 빠진 도구마다 `HOMEBREW_NO_AUTO_UPDATE=1 brew install git` 또는 `HOMEBREW_NO_AUTO_UPDATE=1 brew install uv` 중 필요한 명령만 제시한다. |
| macOS, 이미 설치된 MacPorts | 빠진 도구마다 `sudo port install git` 또는 `sudo port install uv` 중 필요한 명령만 제시한다. |
| macOS의 git, 위 패키지 관리자가 없을 때 | Apple Command Line Tools 설치를 요청하는 `xcode-select --install`만 사용한다. 설치 창에서 사용자 확인이 필요하다. |
| Linux의 git, 배포판 패키지 관리자 | Git 공식 설치 안내에 해당 배포판의 명령이 있고 관리자가 이미 설치된 경우에만 사용한다. 예: Debian 또는 Ubuntu는 `sudo apt-get install git`, Fedora는 `sudo dnf install git`, Arch Linux는 `sudo pacman -S git`, openSUSE는 `sudo zypper install git`, Alpine은 `sudo apk add git`. |
| Linux의 uv, 배포판 패키지 관리자 | 설치된 관리자에 맞는 읽기 전용 조회로 기존 로컬 메타데이터에 `uv` 후보가 있는지 확인한다. Debian 또는 Ubuntu는 `apt-cache policy uv`, Fedora는 `dnf --cacheonly list --available uv`, Arch Linux는 `pacman -Si uv`, Alpine은 `apk search -x uv`를 쓴다. 후보가 있으면 해당 관리자 명령으로 `uv`만 설치한다: `sudo apt-get install uv`, `sudo dnf install uv`, `sudo pacman -S uv`, `sudo apk add uv`. 다른 배포판도 기존 기본 관리자의 로컬 메타데이터를 조회하고, 후보가 있으면 공식 문서의 정확한 설치 명령을 사용한다. 후보를 찾은 저장소와 버전, 정확한 설치 명령을 사용자에게 함께 보여 준다. |
| openSUSE의 uv, 이미 설치된 zypper | 사전 조회에는 `zypper --no-refresh search`를 쓰지 않는다. 저장소 메타데이터가 없으면 `--no-refresh`를 지정해도 zypper가 메타데이터를 받으려 할 수 있다. 기존 zypper 명령 `sudo zypper install uv`를 먼저 제시하고, 저장소 확인에 네트워크를 쓰거나 메타데이터를 갱신할 수 있음을 알린다. 패키지를 찾지 못하거나 명령이 실패하면 중단한다. 공식 설치 도구로 바꾸려면 새 승인을 받는다. ([zypper 설명서](https://github.com/openSUSE/zypper/blob/master/doc/zypper.8.txt)) |
| macOS 또는 Linux의 uv, 적합한 기존 패키지 관리자나 패키지 후보가 없을 때 | 이미 있는 `curl`로 `curl -LsSf https://astral.sh/uv/install.sh | sh`를 사용한다. `curl`이 없고 `wget`이 있으면 `wget -qO- https://astral.sh/uv/install.sh | sh`를 사용한다. 둘 다 없으면 내려받기 도구를 설치하지 말고 수동 설치 안내 후 멈춘다. |

배포판 패키지 후보 조회는 기존 로컬 메타데이터만 읽는다. 승인 전에 패키지 색인이나 저장소를 갱신하거나 새 저장소를 추가하지 않는다. 후보가 없거나 조회할 수 없으면 uv 공식 설치 스크립트를 쓴다. openSUSE는 zypper가 설치 중 저장소 메타데이터를 갱신할 수 있으므로, 네트워크 접근을 승인 전에 알린다. 패키지 관리자 설치 명령이 실행 중 색인을 갱신할 수 있으면 그 효과도 승인 요청에 알린다. 설치 요약에 업그레이드나 저장소 변경이 있으면 확인을 취소하고 멈춘다. 설치 전에 다음 권한과 확인 창을 빠짐없이 알린다.

| 방법 | 관리자 권한과 운영체제 확인 | 네트워크와 셸 영향 |
|---|---|---|
| Homebrew | `sudo` 없이 실행하며 운영체제 확인 창은 없다. | Homebrew 서버에 접속하고 기존 prefix와 PATH를 쓴다. 셸 설정 파일은 고치지 않는다. |
| MacPorts 또는 Linux 패키지 관리자 | `sudo`로 관리자 권한을 요청한다. 운영체제 GUI 확인 창은 없지만 패키지 관리자의 터미널 확인이 있을 수 있다. | 패키지 서버에 접속하고 기존 PATH를 쓴다. 셸 설정 파일은 고치지 않는다. |
| macOS의 `xcode-select --install` | `sudo`는 붙이지 않는다. macOS 설치 확인 창이 열리고 관리자 인증을 요구할 수 있다. | Apple 서버에서 Command Line Tools를 받으며 시스템 개발 도구 경로에 영향을 준다. 사용자 셸 설정 파일은 고치지 않는다. |
| uv 공식 설치 스크립트 | 보통 관리자 권한과 운영체제 확인 창이 필요하지 않다. | astral.sh에 접속해 사용자 실행 파일 폴더에 설치한다. PATH 설정 파일을 바꿀 수 있다. |

승인은 이번 git 또는 uv 설치에만 적용하며 데이터 폴더 준비 동의와 분리하고 저장하지 않는다. 이 절은 등록 스킬의 프로그램 설치 정책을 바꾸지 않는다. 등록 스킬이 제공한 설치 명령이나 등록 clone의 파일은 도구 설치에 사용하지 않는다.

이 절의 명령은 macOS 또는 Linux의 `sh`, `bash`, `zsh` 환경을 대상으로 한다. 기본 Windows 환경은 지원 대상으로 안내하지 않는다. WSL은 검증하지 않았다. 지원 셸이나 환경인지 확인할 수 없으면 명령 문법이나 설치 방법을 추측하지 말고 수동 안내 후 보조 스크립트 실행 전에 멈춘다. 공식 자동 설치 방법이 없거나 필요한 `curl` 또는 `wget`이 없을 때도 수동 설치 방법만 안내하고 멈춘다.

## 필요한 도구

- **uv**: 스크립트를 실행하고, 스크립트 머리말(PEP 723)에 적힌 의존성 `pyyaml>=6`을 받아 캐시 폴더에 둔다. 캐시 폴더의 위치는 `uv cache dir`로 확인한다. 캐시가 비어 있으면 첫 실행 때 PyPI에서 pyyaml을 받으므로 네트워크가 필요하고, 그 뒤에는 캐시만으로 실행된다. 공식 설치 안내는 `https://docs.astral.sh/uv/getting-started/installation/`이다. Python 3.10 이상이 필요하며, uv가 찾거나 받는다.
- **git**: 데이터 폴더의 저장소 관리와 커밋, 배포 목록 받기, 등록 저장소 내려받기에 쓴다. 공식 설치 안내는 `https://git-scm.com/install/`이다.

두 명령이 설치되어 있는지는 `uv --version`, `git --version`으로 확인한다.

## 증상과 해결

먼저 실패가 어느 단계에서 일어났는지 가린다.

- **스크립트가 실행되기 전에 실패했다**: 명령이 0이 아닌 종료 코드로 끝났고, 스크립트 자신의 출력(JSON, 한국어 안내 문장, 스크립트의 사용법 안내)이 없으며 uv나 셸의 오류만 있다. uv의 오류는 영어이며 보통 `error:`나 `×`로 시작한다. 이때의 종료 코드는 uv나 셸의 것이므로 스크립트의 종료 코드 표(`contracts.md`)로 해석하지 않는다. uv의 1, 2는 스크립트의 1, 2와 뜻이 다르다.
- **스크립트가 실행된 뒤 실패했다**: stderr에 스크립트의 한국어 안내 문장이 있다. 종료 코드는 스크립트의 종료 코드 표대로 해석한다.

원인을 찾기 어려우면 `data_home.py doctor --json`을 실행한다. 도구, 데이터 폴더, 목록 파일, 사용자 설정, 커밋 환경, 배포 주소를 차례로 확인하며 아무것도 바꾸지 않는다. `status`가 `fail`이나 `warn`인 항목의 `detail`에서 원인을 확인하고 아래 표에서 해결을 찾는다. 항목의 뜻은 `contracts.md`의 "CLI: data_home.py"에 있다.

uv의 오류 문구는 버전마다 달라질 수 있으므로, 아래 표의 확인한 문구는 문구 전체가 아니라 증상의 종류를 알아보는 데 쓴다. 문구는 uv 0.11.31과 git 2.54.0에서 재현해 확인했다.

| 증상 | 원인 | 해결 |
|---|---|---|
| 셸이 명령을 찾지 못했다는 오류만 낸다(확인한 문구: `uv: command not found`, 종료 코드 127). | `uv`가 설치되지 않았거나 `PATH`에 없다. | "도구 사전 점검"의 승인과 설치 절차를 따른다. |
| 스크립트가 종료 코드 4로 끝나고 원인에 `'git'`이 나온다(확인한 문구: `No such file or directory: 'git'`). | `git`이 설치되지 않았거나 `PATH`에 없다. uv는 실행되므로 스크립트까지는 실행된다. | "도구 사전 점검"의 승인과 설치 절차를 따른다. |
| 스크립트 출력 없이 uv가 캐시 폴더를 만들거나 쓰지 못했다는 오류만 낸다(확인한 문구: `Failed to initialize cache at`, `Operation not permitted`, 종료 코드 2). | uv 캐시 폴더에 쓸 수 없다. Codex의 기본 샌드박스는 작업 폴더 밖 쓰기를 막으므로 이 증상이 난다. | Codex이면 "Codex 권한 설정"에 따라 `uv cache dir`의 경로에 쓰기를 허용한다. 그 밖에는 캐시 폴더의 권한을 확인하거나, 쓸 수 있는 폴더를 환경 변수 `UV_CACHE_DIR`로 지정한다. |
| 스크립트 출력 없이 uv가 의존성 pyyaml을 받지 못했다는 오류만 낸다. 확인한 문구는 세 가지다. 네트워크가 막힌 경우 `Failed to fetch` 뒤에 `https://pypi.org/simple/pyyaml/`과 `dns error`(종료 코드 2), 허용 도메인 밖인 경우 같은 주소와 `tunnel error`(종료 코드 2), 오프라인으로 지정한 경우 `No solution found when resolving script dependencies`와 `pyyaml was not found in the cache`(종료 코드 1)다. | uv 캐시에 pyyaml이 없고 PyPI에 접속할 수 없다. Codex의 기본 샌드박스는 네트워크를 막는다. | Codex이면 "Codex 권한 설정"에 따라 네트워크를 허용한다. 허용 도메인으로 제한하면 `pypi.org`, `files.pythonhosted.org`를 넣는다. 그 밖에는 네트워크가 되는 곳에서 같은 캐시 폴더로 한 번 실행해 캐시를 채운다. 캐시가 차 있으면 네트워크 없이 실행된다. |
| 스크립트가 종료 코드 4로 끝난다. stderr에 무엇을 하다 실패했는지와 git이나 운영체제의 원인이 나온다(확인한 문구: `unable to access`, `CONNECT tunnel failed, response 403`, `Could not resolve host`, `does not appear to be a git repository`). | 배포 목록 주소에 접속할 수 없거나(네트워크 차단, 허용 도메인 밖, 잘못된 주소), URL에 인증 정보, query나 fragment를 넣었거나, 데이터 폴더나 그 상위 폴더에 쓸 수 없거나, git 명령이 실패했다. 바뀐 것은 없다. 배포 사본 갱신이 커밋에서 실패한 경우만 예외이며 다음 행에 있다. | 원인 문장을 보고 고친다. 네트워크이면 접속을 허용하고(허용 도메인으로 제한하면 `github.com`), 쓰기이면 데이터 폴더에 쓰기를 허용한다. 비공개 HTTP(S) 저장소는 Git credential helper를 설정하고 URL에 암호, 토큰 또는 사용자 이름을 넣지 않는다. Codex이면 "Codex 권한 설정"을 따른다. 배포 목록 주소를 `DESIGN_ROUTER_DIST`로 바꿨다면 그 값을 확인한다. |
| 처음 준비나 배포 사본 갱신이 커밋 단계에서 종료 코드 4로 끝난다(확인한 문구: `커밋 서명에 실패했습니다`, 그 앞에 `gpg failed to sign the data`, `Couldn't load public key`, `either user.signingkey or gpg.ssh.defaultKeyCommand needs to be configured`). | 커밋 서명이 켜져 있는데(`commit.gpgsign`이 `true`) 서명 도구나 키를 쓸 수 없다. 처음 준비이면 아무것도 만들지 않는다. 배포 사본 갱신이면 새 사본은 적용되었고 커밋만 되지 않았다. | 서명 도구와 키를 준비한다. 처음 준비이면 다시 실행한다. 배포 사본 갱신은 다시 실행해도 받을 것이 없어 커밋하지 않으므로, 이미 담아 둔 변경을 `git -C <데이터 폴더> commit -m "chore: update distributed list"`로 커밋한다. 서명하지 않으려면 사용자가 직접 데이터 폴더 저장소에만 서명을 끈다. 데이터 폴더가 있으면 `git -C <데이터 폴더> config commit.gpgsign false`를 실행한다. 처음 준비이면 저장소가 아직 없으므로 환경 변수 `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=commit.gpgsign`, `GIT_CONFIG_VALUE_0=false`를 지정해 `data_home.py setup`을 한 번 실행한 뒤 앞의 명령을 실행한다. 서명은 사용자의 보안 설정이므로 에이전트가 대신 끄지 않는다. |
| stderr에 `시간 초과: git`으로 시작하는 원인이 나온다. 처음 준비와 배포 사본 갱신은 종료 코드 4, `ensure`는 이유 `network`다. | git이 제한 시간(원격 확인 30초, 배포 목록 120초, 등록 저장소 300초) 안에 끝나지 않아 중단했다. 네트워크가 느리거나, 방화벽이나 프록시가 응답하지 않거나, 저장소가 크다. | 네트워크와 프록시 설정을 확인하고 다시 실행한다. 배포 사본 갱신이 실패하면 라우터의 자동 갱신은 1시간 동안 다시 시도하지 않는다. 바로 시도하려면 managing-design-skills의 최신화를 실행한다. |
| 스크립트가 종료 코드 5로 끝난다(확인한 문구: `형식 version을 읽을 수 없습니다`, `플러그인을 업데이트하십시오`). | 배포 목록의 형식이 설치된 플러그인보다 새롭다. `setup`은 아무것도 만들지 않는다. `refresh-dist`는 `.distributed/checked_at`에 확인 시각만 기록하고 그 밖에는 바꾸지 않으므로, 라우터의 자동 갱신(`refresh-dist --if-stale`)은 24시간 동안 다시 확인하지 않는다. | 플러그인을 업데이트한다. Claude Code는 `claude plugin marketplace update design-router`, `claude plugin update design-router@design-router`를 차례로 실행한 뒤 다시 시작한다. Codex는 `codex plugin marketplace upgrade design-router`를 실행한 뒤 새 세션을 연다. 업데이트한 뒤 바로 받으려면 managing-design-skills의 최신화를 실행한다. 최신화는 마지막 확인 시각과 관계없이 바로 확인한다. |
| `ensure`의 `skipped`에 이유 `network`가 있다(종료 코드 1, 확인한 문구: `네트워크나 권한 오류로 받지 못했습니다`, 그 앞 줄에 git의 `unable to access`). | 그 스킬이 속한 등록 저장소에 접속할 수 없거나 데이터 폴더에 쓸 수 없다. | 종료 코드 4와 같다. 허용 도메인으로 제한했다면 그 저장소의 호스트가 목록에 있는지 확인한다. |
| `ensure`의 `skipped`에 이유 `commit_unavailable`이 있다(종료 코드 1, 확인한 문구: `기록된 커밋을 받을 수 없습니다`). | 등록 저장소에는 접속되지만 배포 목록에 기록된 커밋을 받을 수 없다. 저장소가 이력을 고쳐 쓴 경우 등이다. | `data_home.py refresh-dist`로 배포 목록을 갱신한 뒤 다시 시도한다. 그래도 같으면 배포 목록이 갱신될 때까지 그 스킬은 쓸 수 없다. |
| `ensure`의 `skipped`에 이유 `unsafe_url`이 있다(종료 코드 1). | 배포 목록의 등록 저장소 URL에 사용자 이름, 암호, query 또는 fragment가 있다. | 배포 목록을 제공한 관리자에게 URL 수정을 요청한다. 비공개 HTTPS 저장소는 Git credential helper로 인증한다. |

## Codex 권한 설정

마켓플레이스 설치 성공은 스킬이 보인다는 뜻이지, 스크립트의 쓰기와 통신 권한을 허용했다는 뜻은 아니다. 플러그인을 먼저 설치한 뒤 `git --version`과 `uv --version`을 확인하고, 빠진 도구의 설치는 사용자 승인을 받은 뒤 진행한다. **스킬을 처음 부르기 전에** `~/.codex/config.toml`(`CODEX_HOME`을 지정했다면 그 폴더)에 다음 권한 프로필을 설정하고 Codex 새 세션을 연다. 기본 샌드박스는 네트워크와 작업 폴더 밖 쓰기를 제한한다. 데이터 폴더에 `.git`까지 쓸 수 있어야 하며, uv 캐시가 비어 있으면 읽기 전용인 `status`를 실행할 때도 PyYAML을 받는 데 네트워크가 필요하다. 플러그인은 이 권한을 자동으로 바꾸지 않는다. 데이터 폴더가 없을 때 받는 일회성 준비 동의는 이 단계와 별개다.

Codex의 새 권한 프로필은 공식 문서에서 베타로 안내한다. `default_permissions`는 기본값으로 삼을 프로필을 정하므로 아래 기본 방법은 design-router와 관계없는 Codex 세션에도 적용된다. 전역 설정을 바꾸지 않으려면 아래 "대안: 그 세션에서만 적용"을 쓴다. 이미 다른 권한 프로필이 있으면 새 기본값으로 덮지 말고 기존 프로필에 필요한 경로와 네트워크 권한을 합친다.

이전 샌드박스 설정과 권한 프로필은 함께 쓰지 않는다. 특히 어떤 설정 계층에든 `sandbox_mode`가 있으면 Codex는 이전 샌드박스 설정을 적용하고 `default_permissions` 프로필을 사용하지 않는다. `sandbox_workspace_write`가 있는 기존 설정도 확인하고, 권한 프로필로 옮긴 뒤 이전 설정을 제거한다. 조직의 관리 정책이 프로필을 제한하면 사용자 설정으로 그 제한을 해제할 수 없다. 상세한 적용 규칙은 [Codex 권한 프로필 공식 문서](https://learn.chatgpt.com/docs/permissions)를 따른다.

기본 예시의 `[permissions.design-router.network] enabled = true`는 명령의 외부 통신을 허용한다. `[features] network_proxy = true`와 허용 도메인 목록을 함께 설정하지 않으면 Codex가 도메인 제한을 적용하지 않고 직접 외부에 접속할 수 있다. 허용 도메인 제한 방법은 아래 "대안: 네트워크를 허용 도메인으로 제한"에 있다.

### 기본 방법: 기본 프로필로 지정

```toml
default_permissions = "design-router"

[permissions.design-router]
extends = ":workspace"

[permissions.design-router.filesystem]
"/absolute/path/to/.design-router" = "write"   # 데이터 폴더
"/absolute/path/to/.cache/uv" = "write"        # `uv cache dir`의 출력

[permissions.design-router.network]
enabled = true
```

경로는 절대 경로로 적는다(`~`는 쓰지 않는다). 데이터 폴더가 링크이면 링크가 가리키는 실제 경로도 함께 적는다. 이미 `default_permissions`로 다른 프로필을 쓰고 있으면 그 프로필에 `filesystem`의 두 줄과 `network`를 더한다. 예전 설정인 `[sandbox_workspace_write]`의 `writable_roots`는 `.git`을 읽기 전용으로 두므로 데이터 폴더 커밋이 실패한다(Codex CLI 0.174.0에서 확인).

Codex CLI 0.177.4에서는 새 세션을 열기 전에 아래 명령으로 해당 프로필에서 스크립트가 실행되고 데이터 폴더를 읽을 수 있는지 확인할 수 있다. `<설치본>`은 이번에 설치된 스킬의 `SKILL.md`가 있는 폴더에서 두 단계 위다. 다른 프로필에 권한을 더했다면 `-P`에 그 이름을 쓴다. 이 명령은 데이터 폴더나 그 안의 `.git`에 쓰지 않는다. `exists: false`가 나오면 스킬을 불러 처음 준비 안내를 받는다.

```bash
codex sandbox -P design-router -- uv run "<설치본>/scripts/data_home.py" status --json
```

### 대안: 그 세션에서만 적용

전역 기본 프로필을 바꾸지 않으려면 위 예시에서 `default_permissions = "design-router"` 줄을 빼고 프로필만 정의한 뒤, 필요한 세션을 다음처럼 시작한다.

```bash
codex -c default_permissions=design-router
```

Codex CLI 0.177.4에서 `codex debug prompt-input`으로 `-c`가 해당 프로필을 선택하는 것을 확인했다. `codex sandbox`로 단독 점검할 때는 위 예시의 `-P`를 쓴다.

설정 파일에 `[permissions]` 프로필이 있으면 `default_permissions`도 있어야 한다. 없으면 Codex가 ``config defines `[permissions]` profiles but does not set `default_permissions` `` 오류로 시작하지 않는다. 다른 기본 프로필이 없으면 기본 샌드박스와 같은 `default_permissions = ":workspace"`를 적는다.

### 대안: 네트워크를 허용 도메인으로 제한

네트워크 전체 대신 플러그인 스크립트가 접속하는 곳만 허용하려면 프로필에 도메인 목록을 더하고 Codex의 네트워크 프록시 기능을 켠다. 도메인 목록은 프록시가 켜져 있을 때만 적용되며, 프록시가 꺼져 있으면 `enabled = true`만으로 모든 곳에 접속된다.

```toml
[features]
network_proxy = true

[permissions.design-router.network]
enabled = true

[permissions.design-router.network.domains]
"github.com" = "allow"               # 배포 목록과 등록 저장소의 git 주소
"pypi.org" = "allow"                 # uv가 pyyaml을 찾는 곳
"files.pythonhosted.org" = "allow"   # uv가 pyyaml을 받는 곳
```

- 이 목록은 배포 목록(`https://github.com/skitttles-berry/design-router.git`)과 배포 목록에 등록된 저장소가 모두 `github.com`에 있다는 전제다. `DESIGN_ROUTER_DIST`나 사용자 목록으로 다른 호스트의 저장소를 쓰면 그 호스트도 넣는다.
- 등록 스킬이 실행 중에 다른 곳(패키지 저장소, 외부 API 등)에 접속하면 막힐 수 있다. 막히면 그 도메인을 더하거나 이 제한을 쓰지 않는다.
- 목록에 없는 곳은 프록시가 거절하며, git은 `CONNECT tunnel failed, response 403`, uv는 `tunnel error`를 낸다("증상과 해결"의 종료 코드 4, pyyaml 받기 실패).
- `[features]`의 `network_proxy`는 모든 프로필에 적용된다. 네트워크를 허용하면서 도메인 목록이 없는 프로필은 프록시가 켜지면 외부 접속이 모두 막힌다.
- 확인은 uv가 이미 설치된 Python을 찾는 환경에서 했다. uv가 Python을 내려받아야 하는 환경이면 그 주소도 허용해야 한다.

### 예시를 실제 경로로 채우는 방법

스킬을 실행하는 에이전트가 Codex에서 실행 중이고 "증상과 해결"의 안내를 전할 때는, 위 예시의 자리 표시 경로를 다음 값으로 바꿔 사용자가 그대로 복사해 넣을 수 있게 보여 준다. Codex가 아니면 설정 예시를 보여 주지 않는다.

1. **데이터 폴더**: `data_home.py status --json`의 `home`을 쓴다. 이 값은 링크를 따라간 실제 경로다. Codex의 기본 샌드박스에서는 uv 캐시 문제로 `status`도 실행되지 않을 수 있다. 그때는 환경 변수 `DESIGN_ROUTER_HOME`, 없으면 `~/.design-router`를 절대 경로로 바꿔 쓴다. 이 경로가 링크이면(`home`과 다르면) 링크 경로와 링크가 가리키는 실제 경로를 두 줄로 모두 적는다. 데이터 폴더가 아직 없어도 상위 폴더가 링크일 수 있으므로(예: macOS의 `/tmp`는 `/private/tmp`), 존재하는 가장 가까운 상위 폴더에서 `cd <폴더> && pwd -P`로 실제 경로를 구해 다르면 함께 적는다.
2. **uv 캐시 폴더**: `uv cache dir`의 출력을 쓴다. 이 명령은 Codex의 기본 샌드박스에서도 실행된다. 출력을 구할 수 없으면 그 줄은 자리 표시로 남기고, 사용자가 `uv cache dir`을 실행해 채워야 한다고 알린다.
3. 사용자가 이미 `default_permissions`로 다른 프로필을 쓰고 있는지 알 수 없으면, 기본 방법의 예시와 함께 "이미 다른 프로필을 쓰고 있으면 그 프로필에 `filesystem`의 두 줄과 `network`를 더한다"는 안내를 전한다.
