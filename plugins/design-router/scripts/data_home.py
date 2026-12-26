# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더 명령행과 준비, 필요 시 내려받기, 사용 기록, 점검을 맡는다.

배포 사본의 초기 내용과 전체 갱신 절차는 distribution.py가 맡는다.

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
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import git, git_ok, id_key, load_yaml, open_regular_nofollow, resolve_home, warn  # noqa: E402
from data_folder_state import DIST_DIR, locked_home  # noqa: E402
from distribution import (  # noqa: E402
    ENV_HINT, Fail, TIME_FMT, cmd_refresh, dist_url, download_dist, fail, is_stale, mode, now, read_checked_at,
    read_failed_at, require_mode, run_sync, write_dist,
)
from doctor import run_checks  # noqa: E402
from partial_clone import prepare_requested_sources  # noqa: E402
from registry import ListError, Registry, load_registry, read_overrides  # noqa: E402

USAGE_FILE = "usage.jsonl"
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
# git은 서명 실패를 종료 코드로 구분하지 않는다. "commit object"는 서명 도구의 문구 없이 끝날 때도 git이 쓰는 줄이다.
SKIP_NOTES = {
    "disabled": "사용자 설정 overrides.yaml 에서 끈 스킬입니다. 이번에만 쓰려면 --include-disabled 를 주십시오.",
    "not_found": "두 목록 어디에도 없는 스킬 id입니다.",
    "commit_unavailable": "기록된 커밋을 받을 수 없습니다. refresh-dist로 배포 목록을 갱신하십시오.",
    "unsafe_path": "clone 경로 또는 git 메타데이터가 안전하지 않습니다. 링크나 별도 git 메타데이터 경로를 정리한 뒤 다시 시도하십시오.",
    "unsafe_url": "배포 목록의 등록 URL에 인증 정보, query나 fragment가 있습니다. 배포 목록 관리자에게 주소 수정을 요청하십시오. 비공개 HTTPS는 Git credential helper를 사용해야 합니다.",
    "network": f"네트워크나 권한 오류로 받지 못했습니다. {ENV_HINT}",
    "author_mode_missing": "clone이 없습니다. sync.py를 실행해 clone을 받으십시오.",
    "local_missing": "사용자 목록 source의 clone이 없습니다. managing-design-skills 최신화를 실행하십시오.",
}












def is_empty(home: Path) -> bool:
    """항목이 하나도 없는 실제 폴더인지 본다."""
    try:
        return not any(home.iterdir())
    except OSError:
        return False




def read_registry(home: Path) -> Registry:
    """꺼진 스킬까지 든 등록 목록을 읽는다."""
    try:
        return load_registry(home, include_disabled=True)
    except ListError as e:
        raise Fail(3, f"인덱스를 읽을 수 없습니다: {e.path}") from e






























def dump_meta(path: Path, header: str, meta: dict) -> None:
    body = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000, default_flow_style=None)
    path.write_text(header + body, encoding="utf-8")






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
        fd = open_regular_nofollow(path.parent, path.name,
                                   os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NONBLOCK)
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
