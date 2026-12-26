"""배포 목록의 초기 준비와 최신화, 사용자 목록 정리를 맡는다."""

import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from common import (
    INDEX_VERSION, GitTimeout, LIST_FETCH_TIMEOUT, NO_GIT_HOOKS, REMOTE_CHECK_TIMEOUT, ROUTES_VERSION, git, git_bytes,
    git_error, git_operation, is_safe_git_dir, load_yaml, open_regular_nofollow, parse_yaml, redact_url, warn,
)
from data_folder_state import (
    DIST_DIR, GENERATED_FILES, home_mode, locked_home, read_generated, swap_dist, write_generated_pair,
)
from doctor import signing_on
from meta_edit import edit_meta_text
from meta_rules import has_url_credentials, id_key, meta_problem
from registry import LIST_FILES

DEFAULT_DIST = "https://github.com/skitttles-berry/design-router.git"
DIST_REF = "main"
STALE_AFTER = timedelta(hours=24)
RETRY_AFTER = timedelta(hours=1)  # refresh-dist --if-stale이 실패한 뒤 원격을 다시 확인하기까지의 간격
REFRESH_FAILED = ".tmp-refresh-failed"
LOCAL_MARKER = ".tmp-local-publish"  # 사용자 목록 정리의 게시가 끝나지 않았다는 표시. 새 meta.yaml의 내용을 담는다.
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"
SYNC = Path(os.path.realpath(__file__)).parent / "sync.py"
ENV_DOC = Path(os.path.realpath(__file__)).parent.parent / "docs" / "environment.md"
ENV_HINT = f"실행 환경 문제이면 {ENV_DOC} 를 참고하십시오."
SIGN_HINT = f"커밋 서명에 실패했습니다. 해결 방법은 {ENV_DOC} 의 \"증상과 해결\"에서 커밋 서명 항목을 참고하십시오."
SIGN_ERROR = re.compile(r"gpg|\bsign|public key|commit object", re.IGNORECASE)
REFRESH_HINT = (
    "자동 갱신은 최대 24시간 뒤에 일어나므로, 플러그인을 업데이트한 뒤 새 목록을 바로 받으려면 "
    "managing-design-skills의 최신화를 실행하십시오."
)
class Fail(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
def fail(what: str, e: OSError | subprocess.CalledProcessError, hint: bool = True, repo: Path | None = None) -> Fail:
    """종료 코드 4의 Fail을 만든다. git 오류는 fatal, error 줄만 옮기고, hint가 참이면 실행 환경 문서 안내를 붙인다.

    repo를 주면 그 저장소의 커밋이 서명 실패로 끝났을 때 서명 안내도 붙인다. 서명 설정은 바꾸지 않는다.
    """
    detail = git_error(e) if isinstance(e, subprocess.CalledProcessError) else str(e)
    lines = [f"{what}: {detail}", *([ENV_HINT] if hint else [])]
    if (repo and isinstance(e, subprocess.CalledProcessError) and git_operation(e.cmd) == "commit"
            and SIGN_ERROR.search(e.stderr or "") and signing_on(repo)):
        lines.append(SIGN_HINT)
    return Fail(4, "\n".join(lines))
def now() -> str:
    return datetime.now(timezone.utc).strftime(TIME_FMT)
def parse_time(value) -> datetime | None:
    # safe_load는 따옴표 없는 시각을 datetime으로 읽으므로 두 형태를 모두 받는다.
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        return datetime.strptime(str(value).strip(), TIME_FMT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
def mode(home: Path) -> str | None:
    if not (home / "meta.yaml").is_file():
        return None
    return home_mode(home)
def require_mode(home: Path) -> str:
    m = mode(home)
    if m is None:
        what = "데이터 폴더가 아닙니다(meta.yaml 없음)" if home.exists() else "데이터 폴더가 없습니다"
        raise Fail(3, f"{what}: {home}")
    return m
def read_line(path: Path) -> str | None:
    try:
        fd = open_regular_nofollow(path.parent, path.name, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, "r", encoding="utf-8") as source:
            return source.read().strip() or None
    except (OSError, ValueError):
        return None
def read_checked_at(home: Path) -> str | None:
    return read_line(home / DIST_DIR / "checked_at")
def write_checked_at(home: Path) -> None:
    with locked_home(home):
        fd = open_regular_nofollow(home / DIST_DIR, "checked_at",
                                   os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NONBLOCK)
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            target.write(now() + "\n")
def read_failed_at(home: Path) -> str | None:
    """배포 사본 갱신이 마지막으로 실패한 시각이다. 기록이 없거나 시각으로 읽을 수 없으면 None이다."""
    value = read_line(home / REFRESH_FAILED)
    return value if parse_time(value) else None
def failed_recently(home: Path) -> bool:
    failed = parse_time(read_failed_at(home))
    # 시계가 틀렸던 때의 기록처럼 미래인 시각은 갱신을 계속 막게 되므로 쓰지 않는다.
    return failed is not None and timedelta(0) <= datetime.now(timezone.utc) - failed < RETRY_AFTER
def record_failure(home: Path) -> None:
    try:
        with locked_home(home):
            fd = open_regular_nofollow(home, REFRESH_FAILED,
                                       os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NONBLOCK)
            with os.fdopen(fd, "w", encoding="utf-8") as target:
                target.write(now() + "\n")
    except OSError:
        pass  # 기록하지 못해도 원래 오류와 종료 코드를 그대로 알린다.
def clear_failure(home: Path) -> None:
    try:
        (home / REFRESH_FAILED).unlink(missing_ok=True)
    except OSError:
        pass
def is_stale(home: Path, source: dict | None) -> bool:
    last = parse_time(read_checked_at(home)) or parse_time((source or {}).get("fetched_at"))
    return last is None or datetime.now(timezone.utc) - last > STALE_AFTER
def dist_url(dist: Path | None) -> str:
    """배포 목록의 주소를 정한다. dist는 배포 사본 폴더이며 아직 없으면 None이다."""
    url = os.environ.get("DESIGN_ROUTER_DIST")
    if not url and dist is not None:
        source = load_yaml(dist / "source.yaml") or {}
        url = source.get("url") if isinstance(source.get("url"), str) else None
    url = url or DEFAULT_DIST
    # 로컬 경로는 git을 다른 작업 폴더에서 실행해도 같은 곳을 가리키도록 절대 경로로 바꾼다.
    local = Path(url).expanduser()
    return str(local.resolve()) if local.exists() else url


def require_credential_free_url(url: str) -> None:
    if has_url_credentials(url):
        raise Fail(4, "배포 목록 URL에 인증 정보, query나 fragment를 넣지 마십시오. HTTP(S) 사용자 이름도 금지하며 비공개 HTTPS는 Git credential helper를 사용하십시오.")
def latest_commit(url: str) -> str:
    require_credential_free_url(url)
    try:
        out = git("ls-remote", "--", url, f"refs/heads/{DIST_REF}", timeout=REMOTE_CHECK_TIMEOUT)
    except subprocess.CalledProcessError as e:
        raise fail(f"배포 목록의 최신 커밋을 확인하지 못했습니다({redact_url(url)})", e)
    if not out:
        raise Fail(4, f"배포 목록에 {DIST_REF} 브랜치가 없습니다: {redact_url(url)}")
    return out.split()[0]
def download_dist(url: str, workdir: Path) -> tuple[str, dict[str, str]]:
    """목록 세 파일을 한 커밋에서 부분 clone으로 받고 형식을 검사한다."""
    require_credential_free_url(url)
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-fetch-", dir=workdir))
    repo = tmp / "repo"
    try:
        try:
            git(*NO_GIT_HOOKS, "clone", "-q", "--bare", "--depth", "1", "--filter=blob:none", "--single-branch",
                "--branch", DIST_REF, "--", url, str(repo), timeout=LIST_FETCH_TIMEOUT)
            commit = git("rev-parse", "HEAD", cwd=repo)
            texts = {name: show_list_file(repo, commit, name) for name in LIST_FILES}
        except subprocess.CalledProcessError as e:
            raise fail(f"배포 목록을 받지 못했습니다({redact_url(url)})", e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check_versions(commit, texts)
    return commit, texts
def show_list_file(repo: Path, commit: str, name: str) -> str:
    try:
        return git_bytes("show", f"{commit}:repo/{name}", cwd=repo, timeout=LIST_FETCH_TIMEOUT).decode("utf-8")
    except GitTimeout as e:
        raise fail(f"배포 목록 repo/{name} 을 읽지 못했습니다", e) from None
    except subprocess.CalledProcessError:
        raise Fail(5, f"배포 목록에 repo/{name} 이 없습니다(커밋 {commit[:7]}). 플러그인을 업데이트하십시오.")
    except UnicodeDecodeError:
        raise Fail(5, f"배포 목록 repo/{name} 이 UTF-8이 아닙니다(커밋 {commit[:7]}). 플러그인을 업데이트하십시오.") from None
def check_versions(commit: str, texts: dict[str, str]) -> None:
    parsed = {}
    for name, text in texts.items():
        try:
            parsed[name] = parse_yaml(text)
        except (ValueError, yaml.YAMLError):
            parsed[name] = None
    index, routes = parsed["index.yaml"], parsed["routes.yaml"]
    if not (
        isinstance(parsed["meta.yaml"], dict)
        and isinstance(index, dict) and index.get("version") == INDEX_VERSION
        and isinstance(routes, dict) and routes.get("version") == ROUTES_VERSION
    ):
        raise Fail(5, (
            f"배포 목록(커밋 {commit[:7]})의 형식 version을 읽을 수 없습니다. "
            f"이 플러그인은 index.yaml version {INDEX_VERSION}, routes.yaml version {ROUTES_VERSION}을 읽습니다. "
            "플러그인을 업데이트하십시오."
        ))
def write_dist(dest: Path, url: str, commit: str, texts: dict[str, str]) -> None:
    require_credential_free_url(url)
    dest.mkdir()
    for name, text in texts.items():
        (dest / name).write_text(text, encoding="utf-8")
    source = {"url": url, "ref": DIST_REF, "commit": commit, "fetched_at": now()}
    (dest / "source.yaml").write_text(yaml.safe_dump(source, sort_keys=False), encoding="utf-8")
def run_sync(home: Path, linked_source_root: Path | None = None) -> subprocess.CompletedProcess:
    args = ["uv", "run", "--quiet", str(SYNC), "--offline", "--home", str(home)]
    if linked_source_root is not None:
        args.extend(("--linked-source-root", str(linked_source_root)))
    return subprocess.run(
        args,
        capture_output=True, text=True,
    )
def commit_paths(home: Path, message: str, paths: list[str]) -> str | None:
    """지정한 경로의 변경만 커밋한다. 사용자가 손으로 바꾼 다른 파일은 담지 않는다."""
    dot_git = home / ".git"
    if dot_git.is_symlink() or not dot_git.exists() or (dot_git.is_dir() and not is_safe_git_dir(home)):
        raise OSError(f"데이터 폴더 git 메타데이터가 안전하지 않음 ({dot_git})")
    top = Path(git("rev-parse", "--show-toplevel", cwd=home))
    if not top.samefile(home):
        raise OSError(f"데이터 폴더가 git 저장소 루트가 아님 ({home})")
    git_dir = git("rev-parse", "--absolute-git-dir", cwd=home)
    repo = (f"--git-dir={git_dir}", f"--work-tree={home.resolve()}")
    git(*repo, "add", "-A", "--", *paths, cwd=home)
    if not git(*repo, "status", "--porcelain", "--", *paths, cwd=home):
        return None
    git(*repo, "commit", "-q", "-m", message, "--", *paths, cwd=home)
    return git(*repo, "rev-parse", "HEAD", cwd=home)
def dist_readable(home: Path) -> bool:
    return all(load_yaml(home / DIST_DIR / n) is not None for n in LIST_FILES)
def replace_file(path: Path, data: bytes) -> None:
    """파일을 한 번에 바꾼다. 심볼릭 링크이면 링크는 두고 가리키는 파일을 바꾸며, 권한을 지킨다."""
    target = path.resolve()
    fd, tmp = tempfile.mkstemp(prefix=".tmp-meta-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        shutil.copymode(target, tmp)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
def sync_failed(result: subprocess.CompletedProcess) -> None:
    tail = "\n".join(result.stderr.strip().splitlines()[-3:])
    warn(f"사용자 목록 sync가 실패해 정리를 건너뛰었습니다. managing-design-skills 최신화로 clone을 확인하십시오.\n{tail}")
def publish_local(home: Path, old: bytes, new: bytes, pair: dict[str, str]) -> bool:
    """정리한 meta.yaml과 인덱스 두 개를 게시한다. 그동안 meta.yaml이 old에서 바뀌었으면 게시하지 않고 거짓이다.

    실패하면 세 파일을 모두 되돌린다. 프로세스가 도중에 종료되면 표시 파일이 남고 finish_local이 이어서 마친다.
    """
    marker = home / LOCAL_MARKER
    with locked_home(home):
        if (home / "meta.yaml").read_bytes() != old:
            return False
        if marker.is_symlink():
            marker.unlink()
        fd = open_regular_nofollow(home, LOCAL_MARKER,
                                   os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NONBLOCK)
        try:
            with os.fdopen(fd, "wb") as target:
                target.write(new)
        except BaseException:
            marker.unlink(missing_ok=True)
            raise
        try:
            replace_file(home / "meta.yaml", new)
            problem = write_generated_pair(home, pair)
        except OSError:
            replace_file(home / "meta.yaml", old)
            marker.unlink()
            raise
        marker.unlink()
    if problem:
        warn(problem)
    return True
def replace_local_marker(home: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".tmp-local-marker-", dir=home)
    try:
        with os.fdopen(fd, "wb") as target:
            target.write(data)
        os.replace(tmp, home / LOCAL_MARKER)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
def finish_local(home: Path) -> tuple[list[str], bool] | None:
    """도중에 종료된 사용자 목록 정리를 마친다. 끝나지 않은 정리가 없으면 None, 있으면 clean_local과 같은 값이다.

    meta.yaml은 이미 바뀌었으므로 sync로 두 인덱스를 맞춘다. 그 뒤 사용자가 meta.yaml을 고쳤으면 관여하지 않는다.
    """
    marker = home / LOCAL_MARKER
    marker_identity = None
    with locked_home(home):
        if marker.is_symlink():
            marker.unlink()
            return None
        if not marker.is_file():
            return None
        try:
            fd = open_regular_nofollow(home, LOCAL_MARKER, os.O_RDONLY | os.O_NONBLOCK)
            info = os.fstat(fd)
            marker_identity = (info.st_dev, info.st_ino, info.st_ctime_ns)
            with os.fdopen(fd, "rb") as source:
                new = source.read()
        except FileNotFoundError:
            return None
        except OSError:
            if marker.is_symlink():
                marker.unlink()
                return None
            raise
        if new != (home / "meta.yaml").read_bytes():
            marker.unlink()
            return None
        text = read_generated(home, ("index.yaml",))["index.yaml"]
    try:
        kept = {s["id"] for s in (yaml.safe_load(new) or {}).get("sources") or []}
    except (yaml.YAMLError, ValueError, TypeError, KeyError, AttributeError):
        warn("복구 표시 파일의 meta.yaml 형식이 올바르지 않아 사용자 목록 정리를 건너뜁니다.")
        return [], True
    try:
        removed = [s["id"] for s in yaml.safe_load(text or "")["sources"] if s["id"] not in kept]
    except (yaml.YAMLError, ValueError, TypeError, KeyError):
        removed = []  # 이전 인덱스를 읽을 수 없으면 뺀 항목을 알 수 없다. 인덱스는 아래 sync가 새로 만든다.
    result = run_sync(home)
    if result.returncode:
        sync_failed(result)
        return [], True
    with locked_home(home):
        try:
            fd = open_regular_nofollow(home, LOCAL_MARKER, os.O_RDONLY | os.O_NONBLOCK)
        except FileNotFoundError:
            current_meta = (home / "meta.yaml").read_bytes()
            if current_meta == new:
                return removed, False
            replace_local_marker(home, current_meta)
            return [], True
        except OSError:
            return [], True
        info = os.fstat(fd)
        with os.fdopen(fd, "rb") as source:
            current = source.read()
        current_meta = (home / "meta.yaml").read_bytes()
        if (info.st_dev, info.st_ino, info.st_ctime_ns) != marker_identity:
            return [], True
        if current_meta != new:
            replace_local_marker(home, current_meta)
            return [], True
        if current != new:
            return [], True
        marker.unlink()
    return removed, False
def clean_local(home: Path, dist_text: str) -> tuple[list[str], bool]:
    """사용자 목록에서 배포 사본(meta.yaml 원문 dist_text)과 겹치는 source를 빼고 그룹 대응을 맞춘다.

    임시 폴더에서 sync까지 성공한 뒤에만 반영한다. 돌려주는 값은 (뺀 id 목록, 건너뛰었는가)다.
    """
    finished = finish_local(home)
    if finished and finished[1]:
        return finished
    done = finished[0] if finished else []
    # 방금 마친 정리는 이 명령이 남긴 변경이므로 사용자의 변경으로 보지 않는다.
    if finished is None and git("status", "--porcelain", "--", *LIST_FILES, cwd=home):
        warn("사용자 목록(meta.yaml, index.yaml, routes.yaml)에 커밋하지 않은 변경이 있어 정리를 건너뛰었습니다.")
        return [], True
    meta = load_yaml(home / "meta.yaml")
    if meta is None:
        warn("사용자 목록 meta.yaml 을 읽을 수 없어 정리를 건너뛰었습니다.")
        return done, True
    problem = meta_problem(meta, home / "meta.yaml")
    if problem:  # id는 아래에서 경로로 쓰므로 먼저 확인한다.
        warn(f"사용자 목록 정리를 건너뛰었습니다: {problem}")
        return done, True
    dist_meta = yaml.safe_load(dist_text)
    # GitHub 저장소 이름은 대소문자를 구분하지 않으므로 id는 소문자로 비교한다.
    dist_ids = {id_key(str(s.get("id"))) for s in dist_meta.get("sources") or [] if isinstance(s, dict)}
    sources = meta.get("sources") or []
    removed = [s["id"] for s in sources if id_key(str(s.get("id"))) in dist_ids]
    keep = [s for s in sources if id_key(str(s.get("id"))) not in dist_ids]
    groups = dist_meta.get("category_groups") or {}
    if not removed and meta.get("category_groups") == groups:
        return done, False
    old = (home / "meta.yaml").read_bytes()
    new_text = edit_meta_text(old.decode("utf-8"), dist_text, {id_key(str(i)) for i in removed})
    check = yaml.safe_load(new_text) or {}
    if ([str(x.get("id")) for x in check.get("sources") or []] != [str(x.get("id")) for x in keep]
            or (check.get("category_groups") or {}) != groups):
        warn("사용자 목록 meta.yaml 을 안전하게 고칠 수 없어 정리를 건너뛰었습니다.")
        return done, True
    new = new_text.encode("utf-8")
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-local-", dir=home))
    try:
        (tmp / "meta.yaml").write_bytes(new)
        # sync는 index.yaml에 기록된 커밋을 이미 검사한 것으로 본다. 없으면 정지 신호를 승인한 source에서 정리가 멈춘다.
        if (home / "index.yaml").is_file():
            shutil.copyfile(home / "index.yaml", tmp / "index.yaml")
        # sync가 남은 source의 clone을 읽도록 임시 폴더에 링크를 둔다. sync는 추적 파일이 HEAD와 다른 clone만 커밋의 내용으로 다시 푼다.
        for s in keep:
            link = tmp / s["id"]
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(home / s["id"], target_is_directory=True)
        result = run_sync(tmp, linked_source_root=home)
        if result.returncode:
            sync_failed(result)
            return done, True
        pair = {name: (tmp / name).read_text(encoding="utf-8") for name in GENERATED_FILES}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not publish_local(home, old, new, pair):
        warn("사용자 목록 meta.yaml 이 정리하는 동안 바뀌어 정리를 건너뛰었습니다.")
        return done, True
    return done + removed, False
def commit_refresh(home: Path, commit: str, removed: list[str], skipped: bool) -> str | None:
    paths = [DIST_DIR] if skipped else [DIST_DIR, *LIST_FILES]
    message = f"chore: update distributed list to {commit[:7]}"
    if removed:
        message += "\n\nRemoved from the local list: " + ", ".join(removed)
    try:
        # git이 .distributed/를 경로로 읽는 동안 다른 갱신이 그 폴더를 교체하지 않게 한다.
        with locked_home(home):
            return commit_paths(home, message, paths)
    except (OSError, subprocess.CalledProcessError) as e:
        raise fail("데이터 폴더 커밋에 실패했습니다", e, hint=False, repo=home)
def cmd_refresh(home: Path, args) -> tuple[dict, int]:
    with locked_home(home):
        if require_mode(home) == "author":
            raise Fail(2, "refresh-dist는 사용자 모드 데이터 폴더에서만 실행합니다. 작성자 모드에서는 sync.py를 쓰십시오.")
        source = load_yaml(home / DIST_DIR / "source.yaml")
        stale = is_stale(home, source)
        url = dist_url(home / DIST_DIR)
    result = {
        "checked": False, "changed": False, "dist_commit": (source or {}).get("commit"),
        "removed_local": [], "local_skipped": False, "commit": None,
    }
    if args.if_stale and (not stale or failed_recently(home)):
        return result, 0
    try:
        latest = latest_commit(url)
        result["checked"] = True
        with locked_home(home):
            current = (load_yaml(home / DIST_DIR / "source.yaml") or {}).get("commit") == latest and dist_readable(home)
        commit = latest
        texts: dict[str, str] = {}
        if not current:
            commit, texts = download_dist(url, home)
    except Fail as e:
        if e.code != 5:
            record_failure(home)
            raise
        # 읽을 수 없는 목록도 확인한 것으로 남겨 --if-stale이 24시간 동안 같은 실패를 되풀이하지 않게 한다.
        clear_failure(home)
        try:
            write_checked_at(home)
        except OSError:
            pass  # 기록하지 못해도 형식 문제를 알리는 종료 코드 5를 지킨다.
        raise Fail(5, f"{e} {REFRESH_HINT}")
    except OSError as e:
        record_failure(home)
        if result["checked"]:
            raise fail("배포 사본을 바꾸지 못했습니다", e)
        raise
    try:
        if current:
            # 받을 것이 없으면 추적하지 않는 checked_at만 고쳐 커밋할 변경을 만들지 않는다.
            write_checked_at(home)
        else:
            swap_dist(home, lambda new: write_dist(new, url, commit, texts))
            result.update(changed=True, dist_commit=commit)
    except OSError as e:
        raise fail("배포 사본을 바꾸지 못했습니다", e)
    clear_failure(home)
    try:
        cleaned = finish_local(home) if current else clean_local(home, texts["meta.yaml"])
    except Exception as e:  # 정리는 부가 단계라 어떤 실패도 배포 사본 커밋을 막지 않는다.
        warn(f"사용자 목록 정리를 건너뛰었습니다: {e}")
        cleaned = [], True
    if cleaned is None:
        return result, 0
    removed, skipped = cleaned
    result.update(removed_local=removed, local_skipped=skipped)
    result["commit"] = commit_refresh(home, commit, removed, skipped)
    return result, 0
