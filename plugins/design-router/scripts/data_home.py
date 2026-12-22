# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더를 정하고, 사용자 모드의 준비, 배포 사본 갱신, 필요 시 내려받기를 맡는다.

사용법:
    uv run data_home.py status [--home <경로>] [--json]
    uv run data_home.py setup [--home <경로>] [--json]
    uv run data_home.py refresh-dist [--if-stale] [--home <경로>] [--json]
    uv run data_home.py ensure <스킬 id>... [--extra <스킬 id>=<경로>]... [--home <경로>] [--json]

데이터 폴더는 --home, 환경 변수 DESIGN_ROUTER_HOME, ~/.design-router 순서로 정하며 링크를 따라간다.
배포 목록 주소는 환경 변수 DESIGN_ROUTER_DIST, .distributed/source.yaml 의 url, 기본 주소 순서로 정한다.

종료 코드: 0 정상, 1 ensure에서 일부 스킬을 건너뜀, 2 사용법 오류 또는 작성자 모드의 refresh-dist,
3 setup 대상 경로가 이미 있음 또는 데이터 폴더나 meta.yaml 없음, 4 네트워크, 권한, git 오류,
5 배포 목록의 형식 version을 읽을 수 없음
"""

import argparse
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import (  # noqa: E402
    INDEX_VERSION, LIST_FILES, ROUTES_VERSION, ListError, git, git_error, git_ok, is_user_mode, load_registry,
    resolve_home,
)

DEFAULT_DIST = "https://github.com/skitttles-berry/design-router.git"
DIST_REF = "main"
STALE_AFTER = timedelta(hours=24)
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"
SYNC = Path(os.path.realpath(__file__)).parent / "sync.py"
GIT_NAME, GIT_EMAIL = "design-router", "design-router@localhost"
GITIGNORE = """\
# design-router 데이터 폴더: clone 폴더, 확인 시각, 임시 폴더는 추적하지 않는다.
/*/
!/.distributed/
/.distributed/checked_at
/.tmp*
"""
LOCAL_META_HEADER = """\
# 사용자 목록: managing-design-skills 스킬이 편집한다. 배포 목록 사본은 .distributed/ 에 있다.
# category_groups 는 배포 사본을 따르며, 배포 사본을 갱신할 때 다르면 덮어쓴다.
"""
ENV_DOC = Path(os.path.realpath(__file__)).parent.parent / "docs" / "environment.md"
ENV_HINT = f"실행 환경 문제이면 {ENV_DOC} 를 참고하십시오."
REFRESH_HINT = (
    "자동 갱신은 최대 24시간 뒤에 일어나므로, 플러그인을 업데이트한 뒤 새 목록을 바로 받으려면 "
    "managing-design-skills의 최신화를 실행하십시오."
)
SKIP_NOTES = {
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


def fail(what: str, e: OSError | subprocess.CalledProcessError, hint: bool = True) -> Fail:
    """종료 코드 4의 Fail을 만든다. git 오류는 fatal, error 줄만 옮기고, hint가 참이면 실행 환경 문서 안내를 붙인다."""
    detail = git_error(e) if isinstance(e, subprocess.CalledProcessError) else str(e)
    return Fail(4, f"{what}: {detail}" + (f"\n{ENV_HINT}" if hint else ""))


def warn(message: str) -> None:
    print(message, file=sys.stderr)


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
    return "user" if is_user_mode(home) else "author"


def require_mode(home: Path) -> str:
    m = mode(home)
    if m is None:
        what = "데이터 폴더가 아닙니다(meta.yaml 없음)" if home.exists() else "데이터 폴더가 없습니다"
        raise Fail(3, f"{what}: {home}")
    return m


def load_yaml(path: Path):
    """YAML 파일을 읽어 딕셔너리를 돌려준다. 없거나 읽을 수 없으면 None이다."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        return None
    return data if isinstance(data, dict) else None


def read_checked_at(home: Path) -> str | None:
    try:
        return (home / ".distributed" / "checked_at").read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def write_checked_at(home: Path) -> None:
    (home / ".distributed" / "checked_at").write_text(now() + "\n", encoding="utf-8")


def is_stale(home: Path, source: dict | None) -> bool:
    last = parse_time(read_checked_at(home)) or parse_time((source or {}).get("fetched_at"))
    return last is None or datetime.now(timezone.utc) - last > STALE_AFTER


def dist_url(home: Path | None) -> str:
    url = os.environ.get("DESIGN_ROUTER_DIST")
    if not url and home is not None:
        source = load_yaml(home / ".distributed" / "source.yaml") or {}
        url = source.get("url") if isinstance(source.get("url"), str) else None
    url = url or DEFAULT_DIST
    # 로컬 경로는 git을 다른 작업 폴더에서 실행해도 같은 곳을 가리키도록 절대 경로로 바꾼다.
    local = Path(url).expanduser()
    return str(local.resolve()) if local.exists() else url


def latest_commit(url: str) -> str:
    try:
        out = git("ls-remote", url, f"refs/heads/{DIST_REF}")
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
            git("fetch", "-q", "--depth", "1", url, f"refs/heads/{DIST_REF}", cwd=tmp)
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
            parsed[name] = yaml.safe_load(text)
        except yaml.YAMLError:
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
    m = mode(home) if home.exists() else None
    dist = None
    if m == "user":
        source = load_yaml(home / ".distributed" / "source.yaml") or {}
        fetched = source.get("fetched_at")
        dist = {
            "commit": source.get("commit"),
            "fetched_at": fetched.strftime(TIME_FMT) if isinstance(fetched, datetime) else fetched,
            "checked_at": read_checked_at(home),
            "stale": is_stale(home, source),
        }
    return {"home": str(home), "exists": home.exists(), "mode": m, "dist": dist}, 0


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
    try:
        os.rename(tmp, home)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        # 시스템 임시 폴더가 다른 파일 시스템이면 이름을 바꿀 수 없어 복사한다.
        try:
            shutil.copytree(tmp, home, symlinks=True)
        except BaseException:
            shutil.rmtree(home, ignore_errors=True)
            raise


def cmd_setup(home: Path, args) -> tuple[dict, int]:
    if os.path.lexists(home):
        raise Fail(3, f"대상 경로가 이미 있습니다: {home}")
    tmp = setup_tmp(home)
    try:
        commit, identity_set = init_home(tmp)
        if os.path.lexists(home):
            raise Fail(3, f"대상 경로가 이미 있습니다: {home}")
        move_into_place(tmp, home)
    except subprocess.CalledProcessError as e:
        raise fail("데이터 폴더 준비 중 git 오류가 발생했습니다", e)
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
    return all(load_yaml(home / ".distributed" / n) is not None for n in LIST_FILES)


def replace_dist(home: Path, url: str, commit: str, texts: dict[str, str]) -> None:
    """새 사본을 임시 폴더에 만든 뒤 .distributed/와 바꾼다. 실패하면 기존 사본을 되돌린다."""
    staging = Path(tempfile.mkdtemp(prefix=".tmp-dist-", dir=home))
    try:
        write_dist(staging / "new", url, commit, texts)
        current = home / ".distributed"
        os.rename(current, staging / "old")
        try:
            os.rename(staging / "new", current)
        except OSError:
            os.rename(staging / "old", current)
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _top_blocks(lines: list[str]) -> dict[str, tuple[int, int]]:
    """최상위 키마다 (시작 줄, 끝 줄 다음)을 돌려준다. 블록 끝의 빈 줄과 주석 줄은 다음 블록 몫으로 둔다."""
    starts = [(i, ln.split(":", 1)[0]) for i, ln in enumerate(lines)
              if ln[:1].isalpha() and ":" in ln and not ln.startswith("#")]
    blocks = {}
    for n, (i, key) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        while end > i + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
            end -= 1
        blocks[key] = (i, end)
    return blocks


def _drop_sources(lines: list[str], a: int, b: int, drop: set[str]) -> bool:
    """sources 블록 lines[a:b]에서 id(소문자)가 drop에 있는 항목을 바로 위 주석 줄과 함께 제자리에서 뺀다.

    뺀 항목이 있으면 참을 돌려준다.
    """
    dashes = [i for i in range(a + 1, b) if lines[i].lstrip().startswith("- ")]
    indent = len(lines[dashes[0]]) - len(lines[dashes[0]].lstrip()) if dashes else 0
    items = [i for i in dashes if len(lines[i]) - len(lines[i].lstrip()) == indent]
    cut: set[int] = set()
    for n, i in enumerate(items):
        end = items[n + 1] if n + 1 < len(items) else b
        while end > i + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
            end -= 1
        item = yaml.safe_load("".join(lines[i:end])) or [{}]
        if str((item[0] or {}).get("id")).lower() not in drop:
            continue
        start = i
        while start > a + 1 and lines[start - 1].lstrip().startswith("#"):
            start -= 1
        if start > a + 1 and not lines[start - 1].strip():
            start -= 1
        cut.update(range(start, end))
    if not cut:
        return False
    kept = [ln for k, ln in enumerate(lines[a + 1:b], a + 1) if k not in cut]
    while kept and not kept[0].strip():
        kept.pop(0)
    if not any(ln.lstrip().startswith("- ") for ln in kept):
        kept = []
        lines[a] = "sources: []\n"
    lines[a + 1:b] = kept
    return True


def edit_meta_text(text: str, dist_text: str, drop: set[str]) -> str:
    """사용자 목록 meta.yaml 원문을 줄 단위로 고친다. 주석과 서식은 그대로 둔다.

    category_groups 블록은 배포 사본 원문으로 바꾸고, id(소문자)가 drop에 있는 source 항목을 바로 위 주석 줄과 함께 뺀다.
    """
    lines = text.splitlines(keepends=True)
    dist_lines = dist_text.splitlines(keepends=True)
    blocks, dist_blocks = _top_blocks(lines), _top_blocks(dist_lines)
    if "sources" in blocks and blocks["sources"][1] > blocks["sources"][0] + 1:
        if _drop_sources(lines, *blocks["sources"], drop):
            blocks = _top_blocks(lines)
    if "category_groups" in dist_blocks:
        da, db = dist_blocks["category_groups"]
        new_block = dist_lines[da:db]
        if "category_groups" in blocks:
            a, b = blocks["category_groups"]
            lines[a:b] = new_block
        else:
            lines += ["\n", *new_block]
    return "".join(lines)


def clean_local(home: Path, dist_meta: dict) -> tuple[list[str], bool]:
    """사용자 목록에서 배포 사본과 겹치는 source를 빼고 그룹 대응을 맞춘다.

    임시 폴더에서 sync까지 성공한 뒤에만 반영한다. 돌려주는 값은 (뺀 id 목록, 건너뛰었는가)다.
    """
    if git("status", "--porcelain", "--", *LIST_FILES, cwd=home):
        warn("사용자 목록(meta.yaml, index.yaml, routes.yaml)에 커밋하지 않은 변경이 있어 정리를 건너뛰었습니다.")
        return [], True
    meta = load_yaml(home / "meta.yaml")
    if meta is None:
        warn("사용자 목록 meta.yaml 을 읽을 수 없어 정리를 건너뛰었습니다.")
        return [], True
    # GitHub 저장소 이름은 대소문자를 구분하지 않으므로 id는 소문자로 비교한다.
    dist_ids = {str(s.get("id")).lower() for s in dist_meta.get("sources") or [] if isinstance(s, dict)}
    sources = meta.get("sources") or []
    removed = [s["id"] for s in sources if str(s.get("id")).lower() in dist_ids]
    keep = [s for s in sources if str(s.get("id")).lower() not in dist_ids]
    groups = dist_meta.get("category_groups") or {}
    if not removed and meta.get("category_groups") == groups:
        return [], False
    dist_text = (home / ".distributed" / "meta.yaml").read_text(encoding="utf-8")
    new_text = edit_meta_text((home / "meta.yaml").read_text(encoding="utf-8"), dist_text,
                              {str(i).lower() for i in removed})
    check = yaml.safe_load(new_text) or {}
    if ([str(x.get("id")) for x in check.get("sources") or []] != [str(x.get("id")) for x in keep]
            or (check.get("category_groups") or {}) != groups):
        warn("사용자 목록 meta.yaml 을 안전하게 고칠 수 없어 정리를 건너뛰었습니다.")
        return [], True
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-local-", dir=home))
    try:
        (tmp / "meta.yaml").write_text(new_text, encoding="utf-8")
        # sync가 남은 source의 clone을 읽도록 임시 폴더에 링크를 둔다. clone 자체는 건드리지 않는다.
        for s in keep:
            link = tmp / s["id"]
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(home / s["id"], target_is_directory=True)
        result = run_sync(tmp)
        if result.returncode:
            tail = "\n".join(result.stderr.strip().splitlines()[-3:])
            warn(f"사용자 목록 sync가 실패해 정리를 건너뛰었습니다. managing-design-skills 최신화로 clone을 확인하십시오.\n{tail}")
            return [], True
        for name in LIST_FILES:
            os.replace(tmp / name, home / name)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return removed, False


def cmd_refresh(home: Path, args) -> tuple[dict, int]:
    if require_mode(home) == "author":
        raise Fail(2, "refresh-dist는 사용자 모드 데이터 폴더에서만 실행합니다. 작성자 모드에서는 sync.py를 쓰십시오.")
    source = load_yaml(home / ".distributed" / "source.yaml")
    result = {
        "checked": False, "changed": False, "dist_commit": (source or {}).get("commit"),
        "removed_local": [], "local_skipped": False, "commit": None,
    }
    if args.if_stale and not is_stale(home, source):
        return result, 0
    url = dist_url(home)
    latest = latest_commit(url)
    result["checked"] = True
    try:
        if source and source.get("commit") == latest and dist_readable(home):
            # 받을 것이 없으면 추적하지 않는 checked_at만 고쳐 커밋할 변경을 만들지 않는다.
            write_checked_at(home)
            return result, 0
        commit, texts = download_dist(url, home)
        replace_dist(home, url, commit, texts)
    except Fail as e:
        if e.code != 5:
            raise
        # 읽을 수 없는 목록도 확인한 것으로 남겨 --if-stale이 24시간 동안 같은 실패를 되풀이하지 않게 한다.
        try:
            write_checked_at(home)
        except OSError:
            pass  # 기록하지 못해도 형식 문제를 알리는 종료 코드 5를 지킨다.
        raise Fail(5, f"{e} {REFRESH_HINT}")
    except OSError as e:
        raise fail("배포 사본을 바꾸지 못했습니다", e)
    result.update(changed=True, dist_commit=commit)
    paths = [".distributed"]
    try:
        removed, skipped = clean_local(home, yaml.safe_load(texts["meta.yaml"]))
    except Exception as e:  # 정리는 부가 단계라 어떤 실패도 배포 사본 커밋을 막지 않는다.
        warn(f"사용자 목록 정리를 건너뛰었습니다: {e}")
        removed, skipped = [], True
    result.update(removed_local=removed, local_skipped=skipped)
    if not skipped:
        paths += list(LIST_FILES)
    message = f"chore: update distributed list to {commit[:7]}"
    if removed:
        message += "\n\nRemoved from the local list: " + ", ".join(removed)
    try:
        result["commit"] = commit_paths(home, message, paths)
    except subprocess.CalledProcessError as e:
        raise fail("데이터 폴더 커밋에 실패했습니다", e, hint=False)
    return result, 0


# ---------------------------------------------------------------- ensure


REF_RE = re.compile(r"\]\((\.\./[^)\s#?]+)|`(\.\./[^`\s]+)`")


def skill_refs(home: Path, source: str, path: str) -> list[str]:
    """SKILL.md가 링크나 코드 표기로 가리키는 스킬 폴더 밖 파일을 저장소 최상위 기준 경로로 돌려준다.

    확장자가 있는 파일만 따르고 폴더와 저장소 밖을 가리키는 참조는 버린다. 따라간 파일 속의 참조는 따르지 않는다.
    """
    try:
        text = (home / path / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rel_dir = os.path.relpath(path, source)
    refs = set()
    for match in REF_RE.finditer(text):
        target = os.path.normpath(os.path.join(rel_dir, match.group(1) or match.group(2)))
        if target != ".." and not target.startswith("../") and os.path.splitext(target)[1]:
            refs.add(Path(target).as_posix())
    return sorted(refs)


def parse_extras(values: list[str]) -> dict[str, list[str]]:
    extras: dict[str, list[str]] = {}
    for value in values:
        sid, sep, rel = value.partition("=")
        norm = os.path.normpath(rel) if rel else ""
        if not sep or not sid or not rel or os.path.isabs(rel) or norm == ".." or norm.startswith("../"):
            raise Fail(2, f"--extra 는 <스킬 id>=<저장소 최상위 기준 상대 경로> 형식이며 저장소 밖을 가리킬 수 없습니다: {value}")
        extras.setdefault(sid, []).append(norm)
    return extras


def skill_table(home: Path) -> tuple[dict, dict]:
    """스킬 id에서 (목록 종류, source id, commit, path)로 가는 표와 배포 source의 url 표를 만든다."""
    try:
        reg = load_registry(home)
    except ListError as e:
        raise Fail(3, f"인덱스를 읽을 수 없습니다: {e.path}") from e
    urls = {s["id"]: s.get("url") for s in reg.meta.get("sources") or [] if isinstance(s, dict)}
    skills: dict[str, tuple] = {}
    for registry, src in reg.sources:
        for s in src.get("skills") or []:
            skills.setdefault(s["id"].lower(), (registry, src["id"], str(src.get("commit") or ""), s["path"]))
    return skills, urls


def reachable(url: str) -> bool:
    return git_ok("ls-remote", url, "HEAD")


def fetch_commit(repo: Path, commit: str) -> None:
    if not git_ok("cat-file", "-e", f"{commit}^{{commit}}", cwd=repo):
        git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit, cwd=repo)


def new_partial_clone(home: Path, dest: Path, url: str, commit: str, patterns: list[str]) -> None:
    """데이터 폴더 안 임시 폴더에 일부 clone을 만든 뒤 dest로 이름을 바꾼다."""
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-clone-", dir=home))
    try:
        git("clone", "-q", "--filter=blob:none", "--depth", "1", "--no-checkout", url, str(tmp / "c"))
        repo = tmp / "c"
        fetch_commit(repo, commit)
        git("sparse-checkout", "set", "--no-cone", *patterns, cwd=repo)
        git("checkout", "-q", "--detach", commit, cwd=repo)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(repo, dest)
        except OSError:
            # 다른 실행이 먼저 만들었으면 그 clone을 이어서 쓴다.
            if not (dest / ".git").exists():
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def prepare_clone(home: Path, sid: str, url: str, commit: str, paths: list[str]) -> str | None:
    """배포 source의 clone을 기록된 커밋과 필요한 경로로 맞춘다. 실패하면 건너뛸 이유를 돌려준다."""
    dest = home / sid
    patterns = sorted({f"/{p}" for p in paths})
    try:
        if not (dest / ".git").exists():
            new_partial_clone(home, dest, url, commit, patterns)
        if git_ok("config", "--bool", "core.sparseCheckout", cwd=dest) and \
                git("config", "--bool", "core.sparseCheckout", cwd=dest) == "true":
            missing = sorted(set(patterns) - set(git("sparse-checkout", "list", cwd=dest).splitlines()))
            if missing:
                git("sparse-checkout", "add", *missing, cwd=dest)
        if git("rev-parse", "HEAD", cwd=dest) != commit:
            fetch_commit(dest, commit)
            git("checkout", "-q", "--detach", commit, cwd=dest)
    except subprocess.CalledProcessError as e:
        warn(f"{sid}: {git_error(e)}")
        return "commit_unavailable" if reachable(url) else "network"
    except OSError as e:
        warn(f"{sid}: {e}")
        return "network"
    return None


def prepare_requested_sources(
    home: Path, wanted: dict[str, list[tuple[str, str, str, list[str]]]], urls: dict
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """source별 clone과 요청 스킬의 외부 참조를 준비한다."""
    failed = {}
    for source, requests in wanted.items():
        commit = requests[0][1]
        url = urls.get(source)
        if not url or not commit:
            failed[source] = "commit_unavailable"
            continue
        paths = [path for _, _, skill_path, extra_paths in requests for path in (skill_path, *extra_paths)]
        reason = prepare_clone(home, source, url, commit, paths)
        if reason:
            failed[source] = reason

    follow = {}
    for source, requests in wanted.items():
        if source in failed:
            continue
        by_skill = {}
        for sid, _, relative_path, _ in requests:
            path = str(Path(source) / relative_path)
            refs = [ref for ref in skill_refs(home, source, path) if not (home / source / ref).exists()]
            if refs:
                by_skill[sid] = refs
        if by_skill:
            follow[source] = by_skill

    for source, by_skill in follow.items():
        commit = wanted[source][0][1]
        prepare_clone(home, source, urls[source], commit, sorted({ref for refs in by_skill.values() for ref in refs}))

    followed = {}
    for source, by_skill in follow.items():
        for sid, refs in by_skill.items():
            followed[sid] = [ref for ref in refs if (home / source / ref).is_file()]
            for ref in refs:
                if ref not in followed[sid]:
                    warn(f"{sid}: SKILL.md가 가리키는 {ref} 을 받지 못했습니다")
    return failed, followed


def cmd_ensure(home: Path, args) -> tuple[dict, int]:
    m = require_mode(home)
    extras = parse_extras(args.extra or [])
    ids = list(dict.fromkeys([*args.ids, *extras]))
    skills, urls = skill_table(home)
    ready, skipped = [], []
    wanted: dict[str, list[tuple[str, str, str, list[str]]]] = {}
    for sid in ids:
        if sid.lower() not in skills:
            skipped.append({"id": sid, "reason": "not_found"})
            continue
        registry, source, commit, path = skills[sid.lower()]
        if m == "user" and registry == "distributed":
            rel = os.path.relpath(path, source)
            wanted.setdefault(source, []).append((sid, commit, rel, extras.get(sid, [])))
    failed, followed = prepare_requested_sources(home, wanted, urls)
    for sid in ids:
        if sid.lower() not in skills:
            continue
        registry, source, _, path = skills[sid.lower()]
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
    p.set_defaults(func=cmd_ensure)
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
