"""데이터 폴더와 실행 환경의 점검. data_home.py의 doctor가 쓴다.

읽기 전용이다. 끝나지 않은 기록이나 중단된 교체를 찾아도 되돌리지 않고 보고만 한다. 그래서 잠금과 읽기에 모두
recover=False를 쓰고, .git/index를 고칠 수 있는 git status도 부르지 않는다.
단독 실행용이 아니며 PEP 723 헤더가 없다. import 순서의 규칙은 common.py와 같다.
"""

import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from common import INDEX_VERSION, REMOTE_CHECK_TIMEOUT, ROUTES_VERSION, git, git_error, git_ok, load_yaml, redact_url
from meta_rules import has_url_credentials
from data_folder_state import DIST_DIR, Pending, locked_home, pending_dist_swap, pending_index_write
from registry import ListError, load_registry, read_list, read_overrides

# 보고하는 순서이기도 하다.
CHECKS = ("git", "uv", "data_folder", "writable", "pending_index_write", "dist_swap", "lists", "format_version",
          "leftovers", "overrides", "repo", "commit_signing", "dist_url_credentials", "dist_remote")
Found = dict[str, tuple[str, str]]  # 점검 이름: (상태, 설명)


def signing_on(repo: Path) -> bool:
    """그 저장소의 커밋에 서명하도록 설정되어 있는지 본다."""
    key = ("config", "--bool", "commit.gpgsign")
    return git_ok(*key, cwd=repo) and git(*key, cwd=repo) == "true"


def _reason(e: Exception) -> str:
    return git_error(e) if isinstance(e, subprocess.CalledProcessError) else str(e)


def _version(tool: str) -> tuple[str, str]:
    try:
        return "ok", subprocess.run([tool, "--version"], check=True, capture_output=True, text=True).stdout
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        return "fail", f"{tool} 을 실행할 수 없음 ({_reason(e)})"


def _check_folder(home: Path, mode: str | None) -> tuple[str, str]:
    if mode:
        return "ok", f"{'사용자' if mode == 'user' else '작성자'} 모드 ({home})"
    if not any(home.iterdir()):
        return "warn", f"빈 폴더이므로 처음 준비가 필요함 ({home})"
    return "fail", f"내용이 있지만 meta.yaml 이 없어 모드를 알 수 없음 ({home})"


def _check_writable(home: Path) -> tuple[str, str]:
    """권한만 확인한다. 파일을 만들어 보면 점검이 데이터 폴더를 바꾸게 된다."""
    for folder in (home, home / ".git", home / DIST_DIR):
        if os.path.isdir(folder) and not os.access(folder, os.W_OK | os.X_OK):
            return "fail", f"쓸 수 없음 ({folder})"
    return "ok", "쓸 수 있음"


def _check_lists(home: Path, mode: str, found: Found) -> object | None:
    """lists와 format_version을 채운다. 둘 다 문제가 없으면 등록 목록을 돌려준다."""
    folders = [home / DIST_DIR, home] if mode == "user" else [home]
    try:
        lists = [(folder, *read_list(folder, mode, recover=False)[1:]) for folder in folders]
        wrong = []
        for folder, index, routes in lists:
            for name, data, expected in (("index.yaml", index, INDEX_VERSION), ("routes.yaml", routes, ROUTES_VERSION)):
                version = data.get("version")
                if type(version) is not int or version != expected:
                    shown = version if type(version) is int else type(version).__name__
                    wrong.append(f"{folder / name} 의 version 이 {shown!r} (읽는 값: {expected})")
        registry = None if wrong else load_registry(home, include_disabled=True, recover=False)
    except ListError as e:
        found["lists"] = "fail", str(e)
    except Exception as e:  # version은 맞지만 항목의 구조가 틀리면 읽는 곳마다 다른 예외가 난다.
        found["lists"] = "fail", f"{home} 의 목록에 형식이 틀린 항목이 있어 읽을 수 없음 ({type(e).__name__}: {e})"
    else:
        found["lists"] = "ok", "목록 파일을 모두 읽을 수 있음"
        found["format_version"] = ("fail", "; ".join(wrong)) if wrong else ("ok", "플러그인이 읽는 형식임")
        return registry
    found["format_version"] = "skipped", "목록 파일을 읽을 수 없음"
    return None


def _check_leftovers(home: Path, pending: list[Pending]) -> tuple[str, str]:
    known = {home / ".tmp-refresh-failed", *(path for p in pending for path in p.paths)}
    names = sorted(p.name for p in home.iterdir() if p.name.startswith(".tmp") and p not in known)
    return ("warn", f"남은 임시 항목: {', '.join(names)}") if names else ("ok", "남은 임시 항목이 없음")


def _check_overrides(home: Path, mode: str, registry) -> tuple[str, str]:
    settings = read_overrides(home, mode)
    if settings.problem:
        return "warn", f"설정을 적용하지 않음: {settings.problem}"
    if registry is None and (settings.disable or settings.priority):
        return "skipped", "등록 목록을 읽지 못해 설정의 id를 확인할 수 없음"
    if registry and registry.overrides.unknown:
        return "warn", f"등록 목록에 없는 id: {', '.join(registry.overrides.unknown)}"
    return "ok", "문제가 없음"


def _check_repo(home: Path, found: Found) -> None:
    """repo와 commit_signing을 채운다."""
    found["commit_signing"] = "skipped", "데이터 폴더의 git 저장소를 확인할 수 없음"
    try:
        # 데이터 폴더에 저장소가 없으면 git은 상위 폴더의 저장소를 찾는다.
        top = Path(git("rev-parse", "--show-toplevel", cwd=home))
        if not top.samefile(home):
            found["repo"] = "fail", f"데이터 폴더가 git 저장소가 아님 ({home})"
            return
        found["commit_signing"] = (
            ("warn", "커밋 서명(commit.gpgsign)이 켜져 있어, 서명할 수 없으면 처음 준비와 배포 사본 갱신의 커밋이 실패함")
            if signing_on(home) else ("ok", "커밋 서명이 꺼져 있음"))
        for name in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
            git("var", name, cwd=home)
    except (OSError, subprocess.CalledProcessError) as e:
        found["repo"] = "fail", f"데이터 폴더의 git 저장소에 커밋할 수 없음 ({_reason(e)})"
    else:
        found["repo"] = "ok", "데이터 폴더가 git 저장소이고 커밋할 사용자 정보가 있음"


def _check_remote(url: str) -> tuple[str, str]:
    safe_url = redact_url(url)
    if has_url_credentials(url):
        return "fail", "배포 목록 URL에 인증 정보, query나 fragment를 넣지 마십시오. HTTP(S) 사용자 이름도 금지하며 비공개 HTTPS는 Git credential helper를 사용하십시오."
    try:
        git("ls-remote", "--", url, "HEAD", timeout=REMOTE_CHECK_TIMEOUT)
    except (OSError, subprocess.CalledProcessError) as e:
        return "warn", f"배포 주소에 닿지 않음 ({safe_url}): {_reason(e)}"
    return "ok", f"배포 주소에 닿음 ({safe_url})"


def _check_stored_dist_url(dist: Path) -> tuple[str, str]:
    source = load_yaml(dist / "source.yaml") or {}
    url = source.get("url") if isinstance(source.get("url"), str) else None
    if not url:
        return "skipped", "저장된 배포 URL이 없음"
    if has_url_credentials(url):
        return "fail", "source.yaml의 배포 URL에 인증 정보, query나 fragment가 있습니다. 파일에서 지우고 해당 인증 정보도 교체하십시오."
    return "ok", "source.yaml에 저장된 배포 URL에 인증 정보가 없음"


def _check_home(home: Path, mode: str | None, found: Found, dist_url: Callable[[Path | None], str]) -> str:
    """잠금 안에서 데이터 폴더의 점검을 채우고 배포 주소를 돌려준다."""
    found["data_folder"] = _check_folder(home, mode)
    index_write, swap = pending_index_write(home), pending_dist_swap(home)
    found["pending_index_write"] = ("warn", index_write.detail) if index_write else ("ok", "끝나지 않은 기록이 없음")
    found["dist_swap"] = ("warn", swap.detail) if swap else ("ok", "중단된 교체가 없음")
    found["leftovers"] = _check_leftovers(home, [p for p in (index_write, swap) if p])
    if mode is None:
        return dist_url(None)
    registry = None
    if index_write or swap:
        reason = "끝나지 않은 인덱스 기록이나 배포 사본 교체가 있어 읽지 않음"
        found["lists"] = found["format_version"] = "skipped", reason
    else:
        registry = _check_lists(home, mode, found)
    if mode == "user":
        dist = swap.paths[0] / "old" if swap else home / DIST_DIR
        found["dist_url_credentials"] = _check_stored_dist_url(dist)
        found["overrides"] = _check_overrides(home, mode, registry)
        if found["git"][0] == "ok":
            _check_repo(home, found)
    return dist_url(swap.paths[0] / "old" if swap else home / DIST_DIR)


def run_checks(home: Path, offline: bool, dist_url: Callable[[Path | None], str]) -> dict:
    """모든 점검을 실행해 doctor의 출력 {home, mode, ok, checks}를 만든다.

    dist_url은 배포 사본 폴더(없으면 None)를 받아 배포 주소를 정하는 함수다.
    """
    mode = None
    found: Found = {"git": _version("git"), "uv": _version("uv")}
    if not os.path.lexists(home):
        found["data_folder"] = "warn", f"데이터 폴더가 없어 처음 준비가 필요함 ({home})"
    elif not os.path.isdir(home):
        found["data_folder"] = "fail", f"데이터 폴더 경로가 폴더가 아님 ({home})"
    else:
        found["writable"] = _check_writable(home)
        if not os.access(home, os.R_OK | os.X_OK):
            found["data_folder"] = "fail", f"데이터 폴더를 읽을 수 없음 ({home})"
    if "writable" in found and "data_folder" not in found:
        with locked_home(home, recover=False) as folder_mode:
            mode = folder_mode if os.path.isfile(home / "meta.yaml") else None
            url = _check_home(home, mode, found, dist_url)
    else:
        url = dist_url(None)

    # 네트워크를 쓰는 점검은 다른 명령을 막지 않도록 잠금 밖에서 한다.
    if offline:
        found["dist_remote"] = "skipped", "--offline 으로 실행함"
    elif found["git"][0] != "ok":
        found["dist_remote"] = "skipped", "git 을 실행할 수 없음"
    elif mode != "author":
        found["dist_remote"] = _check_remote(url)

    if mode == "author":
        rest = "작성자 모드에서는 해당하지 않음"
    elif mode is None:
        rest = "데이터 폴더가 준비되지 않음"
    else:
        rest = "git 을 실행할 수 없음"
    checks = []
    for name in CHECKS:
        status, detail = found.get(name, ("skipped", rest))
        # 주소에 든 인증 값은 가리고, 여러 줄인 오류는 한 줄로 만든다.
        detail = re.sub(r"(?<=://)[^/@\s]*@", "", " ".join(detail.split()))
        checks.append({"name": name, "status": status, "detail": detail})
    return {"home": str(home), "mode": mode, "ok": all(c["status"] != "fail" for c in checks), "checks": checks}
