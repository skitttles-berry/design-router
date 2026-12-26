"""플러그인 스크립트의 공용 YAML, frontmatter, SKILL.md 선택, 경로와 git 함수.

단독 실행용이 아니며 PEP 723 헤더가 없다. 부르는 스크립트가 sys.dont_write_bytecode를 켜고
이 폴더의 실제 경로를 sys.path 앞에 넣은 뒤 import하므로 플러그인 폴더에 __pycache__가 생기지 않는다.
"""

import os
import re
import reprlib
import signal
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

from meta_rules import SCP_GIT_URL_RE, URL_CREDENTIAL_RE, URL_PASSWORD_RE, id_key

DEFAULT_HOME = "~/.design-router"
INDEX_VERSION = 2
ROUTES_VERSION = 1
NO_GIT_HOOKS = ("-c", "core.hooksPath=/dev/null")
GIT_PATH_ENV = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE", "GIT_CEILING_DIRECTORIES",
    "GIT_DISCOVERY_ACROSS_FILESYSTEM", "GIT_NAMESPACE", "GIT_PREFIX", "GIT_REPLACE_REF_BASE",
}

def resolve_home(arg: str | None) -> Path:
    """--home, DESIGN_ROUTER_HOME, ~/.design-router 순서로 데이터 폴더를 정하고 링크를 따라간 경로를 돌려준다."""
    home = arg or os.environ.get("DESIGN_ROUTER_HOME") or DEFAULT_HOME
    return Path(home).expanduser().resolve()

def warn(message: str) -> None:
    """안내를 stderr에 쓴다. 앞머리(warn: 등)는 부르는 스크립트가 붙인다."""
    print(message, file=sys.stderr)

class CloneLoader(yaml.SafeLoader):
    """clone의 YAML을 읽는다. <<로 합치는 표기는 몇 줄만으로 값을 끝없이 늘려 검사를 멈추게 할 수 있으므로 버린다."""

    def flatten_mapping(self, node):
        node.value = [(k, v) for k, v in node.value if k.tag != "tag:yaml.org,2002:merge"]
        super().flatten_mapping(node)

_SHORT = reprlib.Repr()
_SHORT.maxlevel, _SHORT.maxlist, _SHORT.maxdict, _SHORT.maxstring = 2, 20, 20, 200

def as_line(value) -> str:
    """clone의 YAML에서 읽은 값을 글로 바꾼다. 별칭으로 겹친 목록은 몇백 바이트로도 수백 MB로 펼쳐지므로 앞부분만 적는다."""
    return _SHORT.repr(value) if isinstance(value, (list, dict)) else str(value)

def parse_yaml(text: str, loader=yaml.SafeLoader):
    """YAML 원문을 해석한다. 해석하지 못하면 언제나 yaml.YAMLError나 ValueError를 낸다."""
    try:
        return yaml.load(text, loader)
    except (AttributeError, LookupError, RecursionError) as e:
        # PyYAML이 자신의 오류로 바꾸지 않는 경우다(태그에 맞지 않는 값, 지나치게 깊은 구조).
        raise ValueError(f"해석할 수 없는 값이 있음 ({type(e).__name__})") from None

def read_yaml(path: Path):
    """YAML 파일을 읽는다. 읽기, 인코딩, 해석 오류를 올려 부르는 쪽이 안내를 정하게 한다."""
    return parse_yaml(path.read_text(encoding="utf-8"))

def is_file_in(path: Path, root: Path) -> bool:
    """path가 실제 경로가 root 안인 파일인지 본다. clone의 링크가 clone 밖 파일을 가리키면 거짓이다."""
    return path.is_file() and path.resolve().is_relative_to(root.resolve())


def is_safe_path(path: Path, root: Path) -> bool:
    """root 안의 경로인지 확인한다. 링크가 있거나 경로 안전성을 확인할 수 없으면 거짓이다."""
    try:
        root = root.resolve()
        resolved = path.resolve()
        relative = path.relative_to(root)
        if not resolved.is_relative_to(root) or any(part in (".", "..") for part in relative.parts):
            return False
        current = root
        for part in relative.parts:
            current /= part
            if current.is_symlink():
                return False
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def open_regular_nofollow(folder: Path, name: str, flags: int, mode: int = 0o666) -> int:
    """폴더의 일반 파일을 심볼릭 링크를 따르지 않고 연다."""
    if not name or name in (".", "..") or Path(name).name != name:
        raise ValueError(f"파일 이름이 폴더 밖을 가리킴: {name}")
    directory_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, flags | os.O_NOFOLLOW, mode, dir_fd=directory_fd)
    finally:
        os.close(directory_fd)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"일반 파일이 아님: {folder / name}")
        return fd
    except BaseException:
        os.close(fd)
        raise


def is_safe_git_dir(clone: Path) -> bool:
    """git 작업이 clone 바깥 메타데이터를 쓰지 않도록 링크 경로와 common dir을 거부한다."""
    git_dir = clone / ".git"
    try:
        if git_dir.is_symlink():
            return False
        if not git_dir.exists():
            return True
        if not git_dir.is_dir() or (git_dir / "commondir").exists():
            return False
        return not any(path.is_symlink() for path in git_dir.rglob("*"))
    except (OSError, RuntimeError):
        return False


def is_safe_clone_path(path: Path, root: Path) -> bool:
    """clone 경로와 git 메타데이터가 root 안의 실제 경로인지 확인한다."""
    return is_safe_path(path, root) and is_safe_git_dir(path)


def redact_url_credentials(text: str) -> str:
    """Git 진단 문구에 들어간 URL의 userinfo, query, fragment 값을 가린다."""
    text = URL_CREDENTIAL_RE.sub(r"\1<redacted>@", text)
    text = URL_PASSWORD_RE.sub("<redacted>@", text)
    text = SCP_GIT_URL_RE.sub(r"<redacted>@\2:", text)
    for marker in re.finditer(r"[?#]", text):
        prefix = text[:marker.start()]
        url_context = ("://" in prefix
                       or re.search(r"(?i)(?:^|[\s'\"(])//[^/\s?#]+/", prefix) is not None
                       or re.search(r"(?i)\b[a-z0-9.-]+\.[a-z]{2,}[:/]", prefix) is not None
                       or re.search(r"(?:^|[\s'\"(])[^/\s@]+@[^/\s:]+:", prefix) is not None
                       or re.search(r"(?:^|[\s'\"(])[^/\s:?#]+(?:/[^/\s:?#]+)+", prefix) is not None)
        if url_context:
            return f"{prefix}{marker.group()}<redacted>"
    return text


def redact_url(url: str) -> str:
    """URL 값이 단독 입력으로 확정된 경우 userinfo, query, fragment를 가린다."""
    safe = redact_url_credentials(url)
    marker = re.search(r"[?#]", safe)
    return f"{safe[:marker.start()]}{marker.group()}<redacted>" if marker else safe


def yaml_error_summary(error: Exception) -> str:
    """YAML 오류 원문에서 값이 노출되지 않도록 오류 종류와 행만 돌려준다."""
    line = getattr(getattr(error, "problem_mark", None), "line", None)
    return f"{type(error).__name__} ({line + 1}행)" if isinstance(line, int) else type(error).__name__


def load_yaml(path: Path, loader=yaml.SafeLoader) -> dict | None:
    """YAML 파일을 읽어 딕셔너리를 돌려준다. 없거나 읽을 수 없으면 None이다."""
    try:
        data = parse_yaml(path.read_text(encoding="utf-8"), loader)
    except (OSError, ValueError, yaml.YAMLError):
        return None
    return data if isinstance(data, dict) else None

def is_unknown_clone(folder: Path, known: set[str]) -> bool:
    """<owner>/<repo> 폴더가 known(id_key로 맞춘 source id)에 없는 clone인지 본다.

    .git, .distributed 같은 점 폴더는 clone이 아니다.
    """
    owner, name = folder.parent.name, folder.name
    return not owner.startswith(".") and not name.startswith(".") and id_key(f"{owner}/{name}") not in known

def parse_frontmatter(text: str) -> dict:
    """SKILL.md 앞머리의 frontmatter를 읽는다. BOM으로 시작하는 파일도 읽으며, 없으면 빈 딕셔너리다."""
    text = text.removeprefix("\ufeff")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        data = parse_yaml(text[3:end], CloneLoader)
    except (ValueError, yaml.YAMLError):
        # 따옴표 없는 콜론 등으로 YAML이 깨졌거나 PyYAML이 바꾸지 못하는 값(없는 날짜 등)이 있는 frontmatter:
        # key: value 한 줄씩 읽는다.
        data = {}
        for line in text[3:end].splitlines():
            key, sep, value = line.partition(":")
            if sep and not line.startswith((" ", "\t")):
                data[key.strip()] = value.strip().strip("'\"")
    return data if isinstance(data, dict) else {}

def is_usable_name(name: str) -> bool:
    """frontmatter의 name을 스킬 이름(skill id의 마지막 부분)으로 쓸 수 있는지 본다.

    /, \\, 제어 문자가 있거나, 앞뒤에 공백이 있거나, 빈 문자열, ".", ".."이면 거짓이다. 부르는 쪽은 거짓이면
    스킬 폴더 이름을 쓴다. name이 없거나 빈 값인 SKILL.md는 원래 폴더 이름을 쓰므로, 안내를 내는 쪽은 그 경우를
    먼저 가른 뒤 str로 바꾼 값을 넘긴다.
    """
    return (name not in ("", ".", "..") and name == name.strip()
            and not any(c in "/\\" or unicodedata.category(c) == "Cc" for c in name))

def select_skill_files(root: Path, includes, excludes) -> tuple[list[Path], list[str]]:
    """include glob 합집합에서 exclude glob 합집합을 뺀 SKILL.md를 정렬해 고른다. 경고 문구 목록도 돌려준다.

    폴더, 다른 이름의 파일, 깨진 링크, 실제 경로가 root 밖인 파일은 어느 glob에도 걸리지 않은 것으로 본다.
    """
    def skill_files(pattern: str) -> set[Path]:
        try:
            return {p for p in root.glob(pattern) if p.name == "SKILL.md" and is_file_in(p, root)}
        except (IndexError, ValueError, NotImplementedError):  # pathlib이 받지 않는 glob(".", "**foo" 등). 예외는 버전마다 다르다.
            return set()

    included = {p for pattern in includes for p in skill_files(pattern)}
    excluded = set()
    problems = []
    for pattern in excludes:
        hits = skill_files(pattern)
        if not hits:
            problems.append(f"exclude {pattern} 에 맞는 파일 없음")
        excluded |= hits
    files = sorted(included - excluded)
    if not files:
        problems.append("include 에 맞는 SKILL.md 없음")
    return files, problems

def same_address(a: str, b: str) -> bool:
    """두 저장소 주소가 같은지 본다. 끝의 /와 .git만 빼고 비교하며, 대소문자나 프로토콜의 차이는 다른 주소로 본다."""
    def trimmed(url: str) -> str:
        return url.rstrip("/").removesuffix(".git").rstrip("/")
    return trimmed(a) == trimmed(b)

REMOTE_CHECK_TIMEOUT = 30  # 초. 원격 확인(ls-remote)
LIST_FETCH_TIMEOUT = 120  # 초. 배포 목록 받기
CLONE_FETCH_TIMEOUT = 300  # 초. clone 받기
GIT_STOP_GRACE = 2  # 초. git이 잠금 파일을 정리하도록 SIGTERM 뒤 SIGKILL까지 기다리는 시간

class GitTimeout(subprocess.CalledProcessError):
    """git이 제한 시간 안에 끝나지 않아 중단했다. str()과 git_error()는 "시간 초과: ..." 한 줄이다.

    CalledProcessError이므로 git 실패를 처리하는 기존 except 절에 그대로 걸린다. 시간 초과만 다르게 다루려면 이
    예외를 먼저 잡는다.
    """

    def __init__(self, cmd: list[str], seconds: float):
        super().__init__(-signal.SIGTERM, cmd)
        self.seconds = seconds
        self.operation = git_operation(cmd)

    def __str__(self) -> str:
        # 주소에는 인증 값이 들어 있을 수 있으므로 하위 명령 이름만 적는다.
        return f"시간 초과: git {self.operation} 가 {self.seconds}초 안에 끝나지 않아 중단함"

def _stop_group(process: subprocess.Popen) -> None:
    """git과 그 자식(git-remote-https, ssh 등)을 모두 끝낸다. 자식이 남으면 물려받은 출력을 계속 잡고 있다."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(GIT_STOP_GRACE)
    except (OSError, subprocess.TimeoutExpired):
        pass
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass

def git_environment() -> dict[str, str]:
    """부모 환경에서 저장소 경로나 설정을 바꾸는 GIT 변수를 제거한다."""
    env = os.environ.copy()
    for key in tuple(env):
        if (key in GIT_PATH_ENV or key in ("GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS")
                or key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))):
            env.pop(key)
    return env

def git_operation(cmd: list[str]) -> str:
    """Git 인자에서 전역 옵션을 건너뛰고 하위 명령 이름을 돌려준다."""
    operation = 1
    while operation < len(cmd) and cmd[operation].startswith("-"):
        operation += 2 if cmd[operation] in ("-c", "-C", "--git-dir", "--work-tree") else 1
    return cmd[operation] if operation < len(cmd) else "git"

def _run_git(args: tuple[str, ...], cwd: Path | None, timeout: float | None, text: bool) -> subprocess.CompletedProcess:
    cmd = ["git", *args]
    env = git_environment()
    if timeout is None:
        return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=text)
    # 새 세션으로 실행해야 자식까지 한 그룹으로 끝낼 수 있다. 터미널의 Ctrl-C는 직접 받지 못하므로 여기서 끝낸다.
    with subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=text,
                          start_new_session=True) as process:
        try:
            out, err = process.communicate(timeout=timeout)
        except BaseException as e:
            if process.returncode is None:
                _stop_group(process)
            if isinstance(e, subprocess.TimeoutExpired):
                raise GitTimeout(cmd, timeout) from None
            raise
    return subprocess.CompletedProcess(cmd, process.returncode, out, err)

def git(*args: str, cwd: Path | None = None, timeout: float | None = None) -> str:
    """git을 실행해 앞뒤 공백을 뺀 stdout을 돌려준다. 실패하면 CalledProcessError, git이나 cwd가 없으면 OSError다.

    timeout(초)을 주면 그 안에 끝나지 않은 git과 자식 프로세스를 모두 끝내고 GitTimeout을 낸다. 이때 git은 터미널과
    분리된 세션에서 실행되므로 암호를 묻지 못하고 바로 실패한다. 주지 않으면 끝날 때까지 기다린다.
    """
    done = _run_git(args, cwd, timeout, text=True)
    done.check_returncode()
    return done.stdout.strip()


def git_bytes(*args: str, cwd: Path | None = None, timeout: float | None = None) -> bytes:
    """git의 stdout을 바이트로 돌려준다. 파일 원문과 시간 제한을 보존할 때 쓴다."""
    done = _run_git(args, cwd, timeout, text=False)
    done.check_returncode()
    return done.stdout

def ignore_attributes(clone: Path) -> None:
    """clone을 풀 때 저장소의 .gitattributes가 파일 내용을 바꾸지 못하게 한다.

    줄바꿈, 인코딩, filter(LFS 포함) 변환을 끄지 않으면 검사한 내용과 작업 트리의 내용이 달라질 수 있다.
    .git/info/attributes는 저장소 안의 어떤 속성 파일보다 우선한다.
    """
    if not is_safe_git_dir(clone):
        raise OSError(f"clone git 메타데이터가 안전하지 않음 ({clone / '.git'})")
    info = clone / ".git" / "info"
    info.mkdir(exist_ok=True)
    (info / "attributes").write_text("* -text !eol !filter !ident !working-tree-encoding\n", encoding="utf-8")
    # git은 파일의 시각과 크기가 index의 기록과 같으면 다시 쓰지 않으므로, 앞서 .gitattributes를 적용해 풀어 둔 내용이 남는다.
    # index의 시각을 과거로 돌려 모든 파일의 내용을 비교하게 한다.
    index = clone / ".git" / "index"
    if index.exists():
        os.utime(index, (1, 1))

def unpack(clone: Path, commit: str) -> None:
    """clone의 HEAD와 추적 파일을 commit의 내용 그대로 맞춘다. 로컬 변경은 버린다."""
    ignore_attributes(clone)
    # .git이 손상된 clone에서 git이 상위 폴더의 저장소를 바꾸지 않게 한다. fsmonitor가 켜져 있으면 git이 파일의 내용을 비교하지 않는다.
    git(*NO_GIT_HOOKS, f"--work-tree={clone.resolve()}", "--git-dir=.git", "-c", "core.fsmonitor=false",
        "reset", "--hard", commit, cwd=clone)

def git_error(e: subprocess.CalledProcessError) -> str:
    """git 오류 출력에서 fatal:, error: 줄을 모으고 URL 인증 정보를 가린다."""
    lines = redact_url_credentials(e.stderr or "").strip().splitlines()
    fatal = [line for line in lines if line.startswith(("fatal:", "error:"))]
    message = " ".join(fatal or lines[-1:]) or str(e)
    return redact_url_credentials(message)

def git_ok(*args: str, cwd: Path | None = None, timeout: float | None = None) -> bool:
    """git이 종료 코드 0으로 끝났는지 본다. timeout을 넘기면 git()과 같이 모두 끝내고 거짓이다."""
    try:
        return _run_git(args, cwd, timeout, text=False).returncode == 0
    except GitTimeout:
        return False
