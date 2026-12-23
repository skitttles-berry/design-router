# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더를 정하고, 사용자 모드의 준비, 배포 사본 갱신, 필요 시 내려받기를 맡는다.

사용법:
    uv run data_home.py status [--home <경로>] [--json]
    uv run data_home.py setup [--home <경로>] [--json]
    uv run data_home.py refresh-dist [--if-stale] [--home <경로>] [--json]
    uv run data_home.py ensure <스킬 id>... [--extra <스킬 id>=<경로>]... [--include-disabled] [--home <경로>] [--json]
    uv run data_home.py record-usage --kind create|run --skill <스킬 id>... [--group <그룹>]... [--drafts <N>]
        [--chosen <N>] [--home <경로>] [--json]
    uv run data_home.py doctor [--offline] [--home <경로>] [--json]

데이터 폴더는 --home, 환경 변수 DESIGN_ROUTER_HOME, ~/.design-router 순서로 정하며 링크를 따라간다.
배포 목록 주소는 환경 변수 DESIGN_ROUTER_DIST, .distributed/source.yaml 의 url, 기본 주소 순서로 정한다.

종료 코드: 0 정상, 1 ensure에서 일부 스킬을 건너뜀 또는 doctor에서 fail인 점검이 있음,
2 사용법 오류 또는 작성자 모드의 refresh-dist, 3 setup 대상 경로가 비어 있지 않음 또는 데이터 폴더나 meta.yaml 없음,
4 네트워크(시간 초과 포함), 권한, git 오류, 5 배포 목록의 형식 version을 읽을 수 없음
"""

import argparse
import errno
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import (  # noqa: E402
    DIST_DIR, GENERATED_FILES, INDEX_VERSION, LIST_FETCH_TIMEOUT, LIST_FILES, REMOTE_CHECK_TIMEOUT, ROUTES_VERSION,
    ListError, Registry, git, git_error, git_ok, home_mode, id_key, load_registry, load_yaml, locked_home,
    parse_yaml, read_generated, read_overrides, resolve_home, swap_dist, warn, write_generated_pair,
)
from doctor import run_checks, signing_on  # noqa: E402
from meta_edit import edit_meta_text  # noqa: E402
from meta_rules import meta_problem  # noqa: E402
from partial_clone import prepare_requested_sources  # noqa: E402

DEFAULT_DIST = "https://github.com/skitttles-berry/design-router.git"
DIST_REF = "main"
STALE_AFTER = timedelta(hours=24)
RETRY_AFTER = timedelta(hours=1)  # refresh-dist --if-stale이 실패한 뒤 원격을 다시 확인하기까지의 간격
REFRESH_FAILED = ".tmp-refresh-failed"
LOCAL_MARKER = ".tmp-local-publish"  # 사용자 목록 정리의 게시가 끝나지 않았다는 표시. 새 meta.yaml의 내용을 담는다.
USAGE_FILE = "usage.jsonl"
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"
SYNC = Path(os.path.realpath(__file__)).parent / "sync.py"
GIT_NAME, GIT_EMAIL = "design-router", "design-router@localhost"
GITIGNORE = """\
# design-router 데이터 폴더: clone 폴더, 확인 시각, 사용 기록, 임시 폴더는 추적하지 않는다.
/*/
!/.distributed/
/.distributed/checked_at
/usage.jsonl
/.tmp*
"""
LOCAL_META_HEADER = """\
# 사용자 목록: managing-design-skills 스킬이 편집한다. 배포 목록 사본은 .distributed/ 에 있다.
# category_groups 는 배포 사본을 따르며, 배포 사본을 갱신할 때 다르면 덮어쓴다.
"""
ENV_DOC = Path(os.path.realpath(__file__)).parent.parent / "docs" / "environment.md"
ENV_HINT = f"실행 환경 문제이면 {ENV_DOC} 를 참고하십시오."
SIGN_HINT = f"커밋 서명에 실패했습니다. 해결 방법은 {ENV_DOC} 의 \"증상과 해결\"에서 커밋 서명 항목을 참고하십시오."
# git은 서명 실패를 종료 코드로 구분하지 않는다. "commit object"는 서명 도구의 문구 없이 끝날 때도 git이 쓰는 줄이다.
SIGN_ERROR = re.compile(r"gpg|\bsign|public key|commit object", re.IGNORECASE)
REFRESH_HINT = (
    "자동 갱신은 최대 24시간 뒤에 일어나므로, 플러그인을 업데이트한 뒤 새 목록을 바로 받으려면 "
    "managing-design-skills의 최신화를 실행하십시오."
)
SKIP_NOTES = {
    "disabled": "사용자 설정 overrides.yaml 에서 끈 스킬입니다. 이번에만 쓰려면 --include-disabled 를 주십시오.",
    "not_found": "두 목록 어디에도 없는 스킬 id입니다.",
    "commit_unavailable": "기록된 커밋을 받을 수 없습니다. refresh-dist로 배포 목록을 갱신하십시오.",
    "network": f"네트워크나 권한 오류로 받지 못했습니다. {ENV_HINT}",
    "author_mode_missing": "clone이 없습니다. sync.py를 실행해 clone을 받으십시오.",
    "local_missing": "사용자 목록 source의 clone이 없습니다. managing-design-skills 최신화를 실행하십시오.",
}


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
    if (repo and isinstance(e, subprocess.CalledProcessError) and e.cmd[1] == "commit"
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


def is_empty(home: Path) -> bool:
    """항목이 하나도 없는 실제 폴더인지 본다."""
    try:
        return not any(home.iterdir())
    except OSError:
        return False


def require_mode(home: Path) -> str:
    m = mode(home)
    if m is None:
        what = "데이터 폴더가 아닙니다(meta.yaml 없음)" if home.exists() else "데이터 폴더가 없습니다"
        raise Fail(3, f"{what}: {home}")
    return m


def read_registry(home: Path) -> Registry:
    """꺼진 스킬까지 든 등록 목록을 읽는다."""
    try:
        return load_registry(home, include_disabled=True)
    except ListError as e:
        raise Fail(3, f"인덱스를 읽을 수 없습니다: {e.path}") from e


def read_line(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except (OSError, ValueError):
        return None


def read_checked_at(home: Path) -> str | None:
    return read_line(home / DIST_DIR / "checked_at")


def write_checked_at(home: Path) -> None:
    with locked_home(home):
        (home / DIST_DIR / "checked_at").write_text(now() + "\n", encoding="utf-8")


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
        (home / REFRESH_FAILED).write_text(now() + "\n", encoding="utf-8")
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


def latest_commit(url: str) -> str:
    try:
        out = git("ls-remote", "--", url, f"refs/heads/{DIST_REF}", timeout=REMOTE_CHECK_TIMEOUT)
    except subprocess.CalledProcessError as e:
        raise fail(f"배포 목록의 최신 커밋을 확인하지 못했습니다({url})", e)
    if not out:
        raise Fail(4, f"배포 목록에 {DIST_REF} 브랜치가 없습니다: {url}")
    return out.split()[0]


def download_dist(url: str, workdir: Path) -> tuple[str, dict[str, str]]:
    """배포 목록 세 파일을 한 커밋에서 받아 형식을 검사한다. workdir 안의 임시 저장소는 지운다."""
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-fetch-", dir=workdir))
    try:
        try:
            git("init", "-q", "--bare", str(tmp))
            git("fetch", "-q", "--depth", "1", "--", url, f"refs/heads/{DIST_REF}", cwd=tmp,
                timeout=LIST_FETCH_TIMEOUT)
            commit = git("rev-parse", "FETCH_HEAD", cwd=tmp)
        except subprocess.CalledProcessError as e:
            raise fail(f"배포 목록을 받지 못했습니다({url})", e)
        texts = {name: show_list_file(tmp, commit, name) for name in LIST_FILES}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check_versions(commit, texts)
    return commit, texts


def show_list_file(repo: Path, commit: str, name: str) -> str:
    try:
        # git()은 끝 공백을 지우므로 원본 바이트를 그대로 받는다.
        return subprocess.run(
            ["git", "show", f"{commit}:repo/{name}"], cwd=repo, check=True, capture_output=True, text=True
        ).stdout
    except subprocess.CalledProcessError:
        raise Fail(5, f"배포 목록에 repo/{name} 이 없습니다(커밋 {commit[:7]}). 플러그인을 업데이트하십시오.")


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
    dest.mkdir()
    for name, text in texts.items():
        (dest / name).write_text(text, encoding="utf-8")
    source = {"url": url, "ref": DIST_REF, "commit": commit, "fetched_at": now()}
    (dest / "source.yaml").write_text(yaml.safe_dump(source, sort_keys=False), encoding="utf-8")


def dump_meta(path: Path, header: str, meta: dict) -> None:
    body = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000, default_flow_style=None)
    path.write_text(header + body, encoding="utf-8")


def run_sync(home: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["uv", "run", "--quiet", str(SYNC), "--offline", "--home", str(home)],
        capture_output=True, text=True,
    )


def commit_paths(home: Path, message: str, paths: list[str]) -> str | None:
    """지정한 경로의 변경만 커밋한다. 사용자가 손으로 바꾼 다른 파일은 담지 않는다."""
    git("add", "-A", "--", *paths, cwd=home)
    if not git("status", "--porcelain", "--", *paths, cwd=home):
        return None
    git("commit", "-q", "-m", message, "--", *paths, cwd=home)
    return git("rev-parse", "HEAD", cwd=home)


# ---------------------------------------------------------------- status


def cmd_status(home: Path, args) -> tuple[dict, int]:
    # 모드와 배포 사본의 값을 한 잠금 안에서 읽어, 교체 전이나 후 한쪽의 상태만 낸다.
    with locked_home(home):
        m = mode(home)
        dist = None
        if m == "user":
            source = load_yaml(home / DIST_DIR / "source.yaml") or {}
            fetched = source.get("fetched_at")
            dist = {
                "commit": source.get("commit"),
                "fetched_at": fetched.strftime(TIME_FMT) if isinstance(fetched, datetime) else fetched,
                "checked_at": read_checked_at(home),
                "stale": is_stale(home, source),
                "failed_at": read_failed_at(home),
            }
    settings = read_overrides(home, m)
    return {
        "home": str(home), "exists": home.exists(), "empty": is_empty(home), "mode": m, "dist": dist,
        "overrides_problem": settings.problem, "usage_log": settings.usage_log,
    }, 0


# ---------------------------------------------------------------- setup


def setup_tmp(home: Path) -> Path:
    try:
        home.parent.mkdir(parents=True, exist_ok=True)
        try:
            tmp = Path(tempfile.mkdtemp(prefix=f".{home.name}.tmp-", dir=home.parent))
        except PermissionError:
            # Codex 샌드박스처럼 데이터 폴더 경로만 쓰기를 허용하면 상위 폴더에 임시 폴더를 만들 수 없다.
            tmp = Path(tempfile.mkdtemp(prefix=f"{home.name}.tmp-"))
        umask = os.umask(0)
        os.umask(umask)
        tmp.chmod(0o777 & ~umask)  # mkdtemp의 0700을 일반 폴더 권한으로 되돌린다.
    except OSError as e:
        raise fail("데이터 폴더를 만들 수 없습니다", e)
    return tmp


def init_home(tmp: Path) -> tuple[str, bool]:
    """tmp에 사용자 모드 데이터 폴더를 만들고 커밋한다. (배포 목록 커밋, git 사용자 정보를 설정했는가)를 돌려준다."""
    git("init", "-q", str(tmp))
    url = dist_url(None)
    commit, texts = download_dist(url, tmp)
    write_dist(tmp / ".distributed", url, commit, texts)
    groups = (yaml.safe_load(texts["meta.yaml"]) or {}).get("category_groups") or {}
    dump_meta(tmp / "meta.yaml", LOCAL_META_HEADER, {"version": 1, "category_groups": groups, "sources": []})
    result = run_sync(tmp)
    if result.returncode:
        raise Fail(4, f"사용자 목록 인덱스를 만들지 못했습니다: {result.stderr.strip()}")
    (tmp / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    identity_set = False
    for key, value in (("user.name", GIT_NAME), ("user.email", GIT_EMAIL)):
        if not git_ok("config", key, cwd=tmp):
            git("config", key, value, cwd=tmp)
            identity_set = True
    git("add", "-A", cwd=tmp)
    git("commit", "-q", "-m", "chore: initialize design-router data folder", cwd=tmp)
    return commit, identity_set


def move_into_place(tmp: Path, home: Path) -> None:
    """tmp를 데이터 폴더 자리로 옮긴다. 이미 있던 빈 폴더이면 그 권한을 지킨다."""
    existed = home.is_dir()
    if existed:
        tmp.chmod(stat.S_IMODE(home.stat().st_mode) | stat.S_IRWXU)
    try:
        os.rename(tmp, home)  # 빈 폴더 위로는 이름을 바꿀 수 있다.
    except OSError as e:
        # 시스템 임시 폴더가 다른 파일 시스템이면 이름을 바꿀 수 없어 복사한다. 빈 폴더가 마운트 지점이거나 상위 폴더에
        # 쓸 수 없을 때도 이름은 바꿀 수 없지만 그 안에는 쓸 수 있다.
        if e.errno != errno.EXDEV and not (existed and e.errno in (errno.EBUSY, errno.EACCES, errno.EPERM)):
            raise
        require_vacant(home)
        try:
            shutil.copytree(tmp, home, symlinks=True, dirs_exist_ok=existed)
        except BaseException:
            for path in list(home.iterdir()) if existed else [home]:
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    path.unlink(missing_ok=True)
            raise


def require_vacant(home: Path) -> None:
    if os.path.lexists(home) and not is_empty(home):
        raise Fail(3, f"대상 경로가 이미 있습니다: {home}")


def cmd_setup(home: Path, args) -> tuple[dict, int]:
    require_vacant(home)
    tmp = setup_tmp(home)
    try:
        commit, identity_set = init_home(tmp)
        require_vacant(home)
        move_into_place(tmp, home)
    except subprocess.CalledProcessError as e:
        raise fail("데이터 폴더 준비 중 git 오류가 발생했습니다", e, repo=tmp)
    except OSError as e:
        raise fail("데이터 폴더 준비 중 쓰기에 실패했습니다", e)
    finally:
        # 이름을 바꿔 옮겼으면 tmp가 이미 없으므로 성공과 실패 모두 지운다.
        shutil.rmtree(tmp, ignore_errors=True)
    if identity_set:
        warn(f"git 사용자 정보가 없어 데이터 폴더 저장소에만 {GIT_NAME} <{GIT_EMAIL}> 를 설정했습니다.")
    return {"home": str(home), "dist_commit": commit, "git_identity_set": identity_set}, 0


# ---------------------------------------------------------------- refresh-dist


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
        marker.write_bytes(new)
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


def finish_local(home: Path) -> tuple[list[str], bool] | None:
    """도중에 종료된 사용자 목록 정리를 마친다. 끝나지 않은 정리가 없으면 None, 있으면 clean_local과 같은 값이다.

    meta.yaml은 이미 바뀌었으므로 sync로 두 인덱스를 맞춘다. 그 뒤 사용자가 meta.yaml을 고쳤으면 관여하지 않는다.
    """
    marker = home / LOCAL_MARKER
    if not marker.is_file():
        return None
    with locked_home(home):
        try:
            new = marker.read_bytes()
        except FileNotFoundError:
            return None  # 잠금을 기다리는 동안 다른 프로세스가 게시를 마쳤다.
        if new != (home / "meta.yaml").read_bytes():
            marker.unlink()
            return None
        text = read_generated(home, ("index.yaml",))["index.yaml"]
    kept = {s["id"] for s in (yaml.safe_load(new) or {}).get("sources") or []}
    try:
        removed = [s["id"] for s in yaml.safe_load(text or "")["sources"] if s["id"] not in kept]
    except (yaml.YAMLError, TypeError, KeyError):
        removed = []  # 이전 인덱스를 읽을 수 없으면 뺀 항목을 알 수 없다. 인덱스는 아래 sync가 새로 만든다.
    result = run_sync(home)
    if result.returncode:
        sync_failed(result)
        return [], True
    marker.unlink(missing_ok=True)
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
        result = run_sync(tmp)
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
    except subprocess.CalledProcessError as e:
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
    result["commit"] = commit_refresh(home, latest if current else commit, removed, skipped)
    return result, 0


# ---------------------------------------------------------------- ensure


def parse_extras(values: list[str]) -> dict[str, list[str]]:
    extras: dict[str, list[str]] = {}
    for value in values:
        sid, sep, rel = value.partition("=")
        norm = os.path.normpath(rel) if rel else ""
        if not sep or not sid or not rel or os.path.isabs(rel) or norm == ".." or norm.startswith("../"):
            raise Fail(2, f"--extra 는 <스킬 id>=<저장소 최상위 기준 상대 경로> 형식이며 저장소 밖을 가리킬 수 없습니다: {value}")
        extras.setdefault(sid, []).append(norm)
    return extras


def skill_table(reg: Registry) -> tuple[dict, dict]:
    """스킬 id에서 (목록 종류, source id, commit, path)로 가는 표와 배포 source의 url 표를 만든다."""
    urls = {s["id"]: s.get("url") for s in reg.meta.get("sources") or [] if isinstance(s, dict)}
    skills: dict[str, tuple] = {}
    for registry, src in reg.sources:
        for s in src.get("skills") or []:
            skills.setdefault(id_key(s["id"]), (registry, src["id"], str(src.get("commit") or ""), s["path"]))
    return skills, urls


def cmd_ensure(home: Path, args) -> tuple[dict, int]:
    m = require_mode(home)
    extras = parse_extras(args.extra or [])
    ids = list(dict.fromkeys([*args.ids, *extras]))
    reg = read_registry(home)
    skills, urls = skill_table(reg)
    disabled = frozenset() if args.include_disabled else reg.disabled
    ready, skipped = [], []
    wanted: dict[str, list[tuple[str, str, str, list[str]]]] = {}
    for sid in ids:
        if id_key(sid) not in skills or id_key(sid) in disabled:
            skipped.append({"id": sid, "reason": "disabled" if id_key(sid) in skills else "not_found"})
            continue
        registry, source, commit, path = skills[id_key(sid)]
        if m == "user" and registry == "distributed":
            rel = os.path.relpath(path, source)
            wanted.setdefault(source, []).append((sid, commit, rel, extras.get(sid, [])))
    failed, followed = prepare_requested_sources(home, wanted, urls)
    for sid in ids:
        if id_key(sid) not in skills or id_key(sid) in disabled:
            continue
        registry, source, _, path = skills[id_key(sid)]
        skill_dir = home / path
        if source in failed:
            reason = failed[source]
        elif (skill_dir / "SKILL.md").is_file():
            item = {"id": sid, "skill_dir": str(skill_dir), "skill_md": str(skill_dir / "SKILL.md")}
            if followed.get(sid):
                item["followed"] = [str(home / source / ref) for ref in followed[sid]]
            ready.append(item)
            continue
        elif m == "author":
            reason = "author_mode_missing"
        elif registry == "local":
            reason = "local_missing"
        else:
            reason = "commit_unavailable"
        skipped.append({"id": sid, "reason": reason})
    for item in skipped:
        warn(f"{item['id']}: {SKIP_NOTES[item['reason']]}")
    return {"ready": ready, "skipped": skipped}, 1 if skipped else 0


# ---------------------------------------------------------------- record-usage


def cmd_record_usage(home: Path, args) -> tuple[dict, int]:
    """사용 기록 한 줄을 더한다. 요청 문장, 프로젝트 경로, 파일 이름을 받는 인자는 두지 않는다."""
    if args.drafts is not None and args.drafts < 1:
        raise Fail(2, "--drafts 는 1 이상이어야 합니다.")
    if args.chosen is not None and not (args.drafts and 1 <= args.chosen <= args.drafts):
        raise Fail(2, "--chosen 은 --drafts 와 함께 주며 1과 --drafts 사이여야 합니다.")
    m = require_mode(home)
    if not read_overrides(home, m).usage_log:
        return {"recorded": False, "path": None}, 0
    # 등록된 id와 그룹만 등록된 표기로 적으므로, 이 인자로 요청 문장이나 경로가 기록에 들어가지 않는다.
    reg = read_registry(home)
    known = {id_key(s["id"]): s["id"] for _, src in reg.sources for s in src["skills"]}
    groups = list(dict.fromkeys(args.group or []))
    unknown = [i for i in args.skill if id_key(i) not in known]
    if unknown:
        raise Fail(2, f"등록 목록에 없는 스킬 id입니다: {', '.join(unknown)}")
    unknown = [g for g in groups if g not in (reg.meta.get("category_groups") or {})]
    if unknown:
        raise Fail(2, f"등록 목록에 없는 그룹입니다: {', '.join(unknown)}")
    entry = {"at": now(), "kind": args.kind, "groups": groups,
             "skills": list(dict.fromkeys(known[id_key(i)] for i in args.skill))}
    entry.update({key: value for key, value in (("drafts", args.drafts), ("chosen", args.chosen)) if value is not None})
    path = home / USAGE_FILE
    try:
        append_line(home, path, json.dumps(entry, ensure_ascii=False))
    except OSError as e:
        raise fail("사용 기록을 쓰지 못했습니다", e)
    return {"recorded": True, "path": str(path)}, 0


def append_line(home: Path, path: Path, line: str) -> None:
    """여러 프로세스가 함께 써도 줄이 섞이지 않게 잠금 안에서 한 번에 쓴다."""
    data = f"{line}\n".encode()
    with locked_home(home):
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o666)
        try:
            size = os.fstat(fd).st_size
            if size and os.pread(fd, 1, size - 1) != b"\n":
                data = b"\n" + data  # 쓰다가 중단된 줄에 이어 쓰면 두 줄을 모두 읽을 수 없다.
            if os.write(fd, data) != len(data):
                raise OSError(f"일부만 기록함 ({path})")
        finally:
            os.close(fd)


# ---------------------------------------------------------------- doctor


def cmd_doctor(home: Path, args) -> tuple[dict, int]:
    data = run_checks(home, args.offline, dist_url)
    return data, 0 if data["ok"] else 1


# ---------------------------------------------------------------- main


def emit(data: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    def fmt(v):
        if isinstance(v, dict):
            return ", ".join(f"{k}={fmt(x)}" for k, x in v.items())
        return "null" if v is None else str(v).lower() if isinstance(v, bool) else str(v)

    for key, value in data.items():
        if isinstance(value, list):
            print(f"{key}:" + ("" if value else " []"))
            for item in value:
                print(f"  - {fmt(item)}")
        else:
            print(f"{key}: {fmt(value)}")


def main() -> int:
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home")
    common.add_argument("--json", action="store_true")
    parser = argparse.ArgumentParser(description="design-router 데이터 폴더 보조 스크립트")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", parents=[common]).set_defaults(func=cmd_status)
    sub.add_parser("setup", parents=[common]).set_defaults(func=cmd_setup)
    p = sub.add_parser("refresh-dist", parents=[common])
    p.add_argument("--if-stale", action="store_true")
    p.set_defaults(func=cmd_refresh)
    p = sub.add_parser("ensure", parents=[common])
    p.add_argument("ids", nargs="+", metavar="skill_id")
    p.add_argument("--extra", action="append", metavar="SKILL_ID=PATH")
    p.add_argument("--include-disabled", action="store_true")
    p.set_defaults(func=cmd_ensure)
    p = sub.add_parser("record-usage", parents=[common])
    p.add_argument("--kind", required=True, choices=("create", "run"))
    p.add_argument("--skill", required=True, action="extend", nargs="+", metavar="SKILL_ID")
    p.add_argument("--group", action="append")
    p.add_argument("--drafts", type=int, metavar="N")
    p.add_argument("--chosen", type=int, metavar="N")
    p.set_defaults(func=cmd_record_usage)
    p = sub.add_parser("doctor", parents=[common])
    p.add_argument("--offline", action="store_true")
    p.set_defaults(func=cmd_doctor)
    args = parser.parse_args()
    home = resolve_home(args.home)
    try:
        data, code = args.func(home, args)
    except Fail as e:
        warn(str(e))
        return e.code
    except subprocess.CalledProcessError as e:
        warn(str(fail("git 오류가 발생했습니다", e)))
        return 4
    except OSError as e:
        warn(str(fail("데이터 폴더를 읽거나 쓰지 못했습니다", e)))
        return 4
    emit(data, args.json)
    return code


if __name__ == "__main__":
    sys.exit(main())
