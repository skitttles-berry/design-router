# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더의 meta.yaml, index.yaml, clone 폴더를 읽어 등록 현황을 출력한다. 파일을 기록하지 않는다.

예외로, 앞선 실행이 배포 사본 교체나 인덱스 기록 도중 종료되었으면 이전 상태로 되돌리거나 남은 임시 파일을 지운 뒤 읽는다.
데이터 폴더는 --home, 환경 변수 DESIGN_ROUTER_HOME, ~/.design-router 순서로 정한다.
.distributed/ 가 있으면 사용자 모드로 보고 배포 사본, 사용자 목록, 사용자 설정 overrides.yaml을 함께 보여 준다.

사용법:
    uv run registry_status.py [--home <path>] [--json]
    uv run registry_status.py --parse-url <url> [--json]
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
# 스킬 폴더가 링크여도 플러그인의 scripts/를 찾도록 이 파일의 실제 위치에서 계산한다.
SCRIPTS = Path(os.path.realpath(__file__)).parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from common import git, id_key, is_safe_clone_path, is_safe_path, is_unknown_clone, parse_yaml, read_yaml, redact_url, resolve_home  # noqa: E402
from data_folder_state import locked_home, read_generated  # noqa: E402
from meta_rules import has_url_credentials, is_source_id  # noqa: E402
from overrides import resolve_overrides  # noqa: E402
from registry import OVERRIDES_FILE, read_overrides  # noqa: E402

OWNER = r"[A-Za-z0-9-]+"
NAME = r"[A-Za-z0-9_.-]+"
URL_FORMS = [
    re.compile(rf"^(?:https?://)?(?:www\.)?github\.com/(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?(?:/(?P<path>.*))?$"),
    re.compile(rf"^git@github\.com:(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?/?$"),
    re.compile(rf"^ssh://git@github\.com/(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?/?$"),
    re.compile(rf"^(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?/?$"),
]


def parse_url(text: str) -> dict | None:
    """GitHub 주소에서 id, 정규화한 clone 주소, 브랜치 힌트와 후보를 구한다. 해석할 수 없으면 None.

    주소만으로는 브랜치 이름과 그 뒤의 경로를 가를 수 없으므로, 가능한 이름을 짧은 것부터 모두 후보로 준다.
    입력 링크의 query와 fragment는 정규화하면서 제거한다.
    """
    address = re.split(r"[?#]", text, maxsplit=1)[0].strip()
    if has_url_credentials(address):
        return None
    for form in URL_FORMS:
        m = form.match(address)
        if m and is_source_id(sid := f"{m['o']}/{m['r']}"):
            kind, *rest = (m.groupdict().get("path") or "").split("/")
            parts = [p for p in rest if p] if kind in ("tree", "blob") else []
            return {"id": sid, "url": f"https://github.com/{sid}.git", "branch": parts[0] if parts else "",
                    "branch_candidates": ["/".join(parts[:n]) for n in range(1, len(parts) + 1)]}
    return None


def git_head(path: Path) -> str | None:
    try:
        return git("rev-parse", "HEAD", cwd=path)
    except (OSError, subprocess.CalledProcessError):  # 들어갈 수 없는 폴더에서는 git을 실행하지 못해 OSError가 난다.
        return None


def data_home(arg: str | None) -> Path:
    home = resolve_home(arg)
    if not os.path.isfile(home / "meta.yaml"):
        print(f"error: {home / 'meta.yaml'} 이 없습니다. design-router 데이터 폴더가 아닙니다.", file=sys.stderr)
        sys.exit(3)
    return home


def load_yaml(home: Path, rel: str, problems: list[str]):
    try:
        return read_yaml(home / rel)
    except FileNotFoundError:
        problems.append(f"{rel} 없음")
    except (OSError, ValueError, yaml.YAMLError) as e:
        problems.append(f"{rel} 읽기 실패: {type(e).__name__}")
    return None


def source_list(data, label: str, problems: list[str]) -> list:
    if data is None:
        return []
    if not isinstance(data, dict):
        problems.append(f"{label}: 최상위가 매핑이 아님")
        return []
    sources = data.get("sources")
    if sources is None:
        problems.append(f"{label}: sources 없음")
        return []
    if not isinstance(sources, list):
        problems.append(f"{label}: sources 가 목록이 아님")
        return []
    return sources


def load_generated_yaml(home: Path, rel: str, problems: list[str]):
    path = Path(rel)
    folder = home / path.parent
    try:
        text = read_generated(folder, ("index.yaml",))["index.yaml"]
        if text is None:
            problems.append(f"{rel} 없음")
            return None
        return parse_yaml(text)
    except (OSError, ValueError, yaml.YAMLError) as e:
        problems.append(f"{rel} 읽기 실패: {type(e).__name__}")
        return None


def read_list(home: Path, prefix: str, problems: list[str]) -> tuple[dict[str, dict], list[dict], bool]:
    """prefix 아래 meta.yaml, index.yaml을 읽어 유효한 source와 skill 목록을 돌려준다.

    셋째 값은 두 파일의 sources를 모두 읽었는가다. 거짓이면 앞의 두 값에 없는 id도 등록되어 있을 수 있다.
    """
    meta_label, index_label = f"{prefix}meta.yaml", f"{prefix}index.yaml"
    meta = load_yaml(home, meta_label, problems)
    index = load_generated_yaml(home, index_label, problems)

    # GitHub id는 대소문자를 구분하지 않으므로 소문자 키로 비교하고 표기는 파일에 적힌 대로 보존한다.
    declared: dict[str, dict] = {}
    for i, src in enumerate(source_list(meta, meta_label, problems)):
        if not isinstance(src, dict):
            problems.append(f"{meta_label} sources[{i}]: 매핑이 아님")
            continue
        sid, url = src.get("id"), src.get("url")
        url_text = "" if url is None else str(url)
        if url_text and has_url_credentials(url_text):
            problems.append(f"{meta_label} sources[{i}]: URL에 사용자 이름, 암호, 토큰, query나 fragment를 넣을 수 없음")
        url_text = redact_url(url_text)
        if not sid and url:
            parsed = parse_url(url_text)
            if not parsed:
                problems.append(f"{meta_label} sources[{i}]: 주소에서 id를 구할 수 없음")
                continue
            sid = parsed["id"]
        if not sid:
            problems.append(f"{meta_label} sources[{i}]: id와 url이 모두 없음")
            continue
        if not is_source_id(sid):
            problems.append(f"{meta_label} sources[{i}]: id 형식이 잘못됨")
            continue
        if id_key(sid) in declared:
            problems.append(f"{meta_label}: id 중복 {sid}")
            continue
        declared[id_key(sid)] = {"id": sid, "url": url_text}

    indexed: list[dict] = []
    for i, src in enumerate(source_list(index, index_label, problems)):
        if not isinstance(src, dict) or not src.get("id"):
            problems.append(f"{index_label} sources[{i}]: id 없음")
            continue
        sid = src["id"]
        if not is_source_id(sid):
            problems.append(f"{index_label} sources[{i}]: id 형식이 잘못됨")
            continue
        raw_skills = src.get("skills")
        if not isinstance(raw_skills, list):
            problems.append(f"{index_label} sources[{i}]: skills 가 목록이 아님")
            raw_skills = []
        skills = []
        for skill_no, skill in enumerate(raw_skills):
            if not isinstance(skill, dict):
                problems.append(f"{sid}: index.yaml skills[{skill_no}]: 항목이 매핑이 아님")
                continue
            skill_id = skill.get("id")
            if not isinstance(skill_id, str) or not skill_id:
                problems.append(f"{sid}: index.yaml skills[{skill_no}]: id 형식이 잘못됨")
                continue
            skills.append(skill)
        indexed.append({"id": sid, "commit": str(src.get("commit") or ""), "skills": skills})
    complete = all(isinstance(data, dict) and isinstance(data.get("sources"), list) for data in (meta, index))
    return declared, indexed, complete


def clone_state(home: Path, src: dict, problems: list[str], report: bool) -> dict:
    """안전한 clone의 유무와 HEAD를 인덱스 commit과 비교한다."""
    clone = home / src["id"]
    if not is_safe_clone_path(clone, home):
        problems.append(f"{src['id']}: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀")
        return {"clone": "어긋남", "head": ""}
    if not os.path.isdir(clone):
        return {"clone": "없음", "head": ""}
    head = git_head(clone)
    if head is None and report:
        problems.append(f"{src['id']}: clone HEAD를 읽을 수 없음")
    return {"clone": "일치" if head == src["commit"] else "어긋남", "head": head or ""}


def subfolders(folder: Path, problems: list[str]) -> list[Path]:
    """점으로 시작하지 않는 안전한 하위 폴더를 정렬해 돌려준다."""
    try:
        result = []
        for d in folder.iterdir():
            if d.name.startswith("."):
                continue
            if not is_safe_path(d, folder):
                problems.append(f"{d}: 경로 안전성을 확인할 수 없어 건너뜀")
                continue
            if d.is_dir():
                result.append(d)
        return sorted(result)
    except OSError as e:
        problems.append(f"{folder}: 폴더를 읽을 수 없어 건너뜀 ({type(e).__name__})")
        return []


def read_settings(home: Path, mode: str, source_ids, skill_ids, complete: bool, problems: list[str]) -> dict | None:
    """사용자 설정을 등록된 id에 맞추어 나눈다. 작성자 모드는 None이다. complete는 등록 목록을 모두 읽었는가다."""
    if mode != "user":
        return None
    found = resolve_overrides(read_overrides(home, mode), source_ids, skill_ids)
    if found.problem:
        problems.append(f"{OVERRIDES_FILE} 을 적용하지 않음: {found.problem}")
    if complete:
        problems += [f"{OVERRIDES_FILE}: 등록 목록에 없는 id {i}" for i in found.unknown]
    elif found.unknown:
        problems.append(f"{OVERRIDES_FILE}: 읽지 못한 목록이 있어 등록 여부를 확인하지 못한 id {len(found.unknown)}개")
    return {"disabled_sources": found.disabled_sources, "disabled_skills": found.disabled_skills,
            "priority": found.priority, "usage_log": found.usage_log}


def status(home: Path) -> dict:
    problems: list[str] = []
    dist_declared: dict[str, dict] = {}
    dist_indexed: list[dict] = []
    dist_complete = True
    # 읽는 동안 다른 프로세스가 배포 사본을 교체하면 두 사본의 파일이 섞이므로 한 잠금 안에서 읽는다.
    with locked_home(home) as mode:
        declared, indexed, complete = read_list(home, "", problems)
        if mode == "user":
            dist_declared, dist_indexed, dist_complete = read_list(home, ".distributed/", problems)
    local_registry = "local" if mode == "user" else "distributed"
    dist_keys = set(dist_declared) | {id_key(s["id"]) for s in dist_indexed}

    groups: dict[str, int] = {}
    ungrouped = 0
    seen = set()

    def count(src: dict) -> None:
        nonlocal ungrouped
        for skill in src["skills"]:
            key = id_key(skill["id"])
            if key in seen:
                continue
            seen.add(key)
            if skill.get("group"):
                groups[str(skill["group"])] = groups.get(str(skill["group"]), 0) + 1
            else:
                ungrouped += 1

    # 배포 사본 source의 clone은 필요할 때만 일부 내려받으므로 clone 상태는 참고로만 보이고 문제로 올리지 않는다.
    distributed_sources = []
    for src in dist_indexed:
        count(src)
        distributed_sources.append({"id": src["id"], "commit": src["commit"], "skills": len(src["skills"]),
                                    "registry": "distributed", **clone_state(home, src, problems, False)})

    sources, pending_remove = [], []
    for src in indexed:
        # 같은 id가 두 목록에 모두 있으면 배포 사본이 이기므로 사용자 목록 쪽은 세지 않는다.
        if id_key(src["id"]) not in dist_keys:
            count(src)
        entry = {"id": src["id"], "commit": src["commit"], "skills": len(src["skills"]), "registry": local_registry}
        if id_key(src["id"]) not in declared:
            pending_remove.append(entry)
            continue
        entry.update(clone_state(home, src, problems, True))
        sources.append(entry)

    indexed_keys = {id_key(s["id"]) for s in indexed}
    names = {k: d["id"] for k, d in declared.items()} | {id_key(s["id"]): s["id"] for s in indexed}
    for key in sorted((set(declared) | indexed_keys) & dist_keys):
        problems.append(f"{names[key]}: 배포 사본에도 있어 사용자 목록의 항목은 쓰이지 않음")
    pending_add = []
    for key, d in sorted(declared.items()):
        if key in indexed_keys:
            continue
        clone = home / d["id"]
        if is_safe_clone_path(clone, home):
            clone_status = "있음" if os.path.isdir(clone) else "없음"
        else:
            clone_status = "확인 불가"
            problems.append(f"{d['id']}: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀")
        pending_add.append({**d, "clone": clone_status})
    known = set(declared) | indexed_keys | dist_keys
    # 점으로 시작하는 폴더(.git, .distributed, 임시 폴더)는 clone이 아니므로 안을 읽지 않고 건너뛴다.
    orphans = sorted(
        f"{owner.name}/{d.name}"
        for owner in subfolders(home, problems)
        for d in subfolders(owner, problems)
        if is_unknown_clone(d, known)
    )
    overrides = read_settings(home, mode, known, map(str, seen), complete and dist_complete, problems)
    return {
        "home": str(home),
        "mode": mode,
        "sources": sources,
        "distributed_sources": distributed_sources,
        "groups": dict(sorted(groups.items())),
        "ungrouped": ungrouped,
        "source_count": len(indexed),
        "meta_source_count": len(declared),
        "distributed_source_count": len(dist_indexed),
        # sync.py의 total과 같게 스킬 id 기준으로 중복을 제거해 센다. 사용자 모드는 두 목록을 합산한다.
        "total_skills": len(seen),
        "pending_add": pending_add,
        "pending_remove": sorted(pending_remove, key=lambda e: e["id"].lower()),
        "orphan_clones": orphans,
        "overrides": overrides,
        "problems": problems,
    }


def print_human(s: dict) -> None:
    print(f"home: {s['home']} (mode {s['mode']})")
    if s["mode"] == "user":
        print("[배포 사본 source] clone 없음은 정상")
        for e in s["distributed_sources"] or [None]:
            print(f"{e['id']}: {e['skills']} skills @ {e['commit'][:7]} (clone {e['clone']})" if e else "없음")
        print(f"distributed sources: {s['distributed_source_count']}")
        print()
        print("[사용자 목록 source]")
    else:
        print("[source별 현황]")
    for e in s["sources"]:
        print(f"{e['id']}: {e['skills']} skills @ {e['commit'][:7]} (clone {e['clone']})")
    print(f"sources: {s['source_count']} (meta.yaml {s['meta_source_count']})")
    print(f"total: {s['total_skills']} skills")
    print()
    print("[그룹별 스킬 수]")
    for group, n in s["groups"].items():
        print(f"{group}: {n}")
    print(f"(그룹 없음): {s['ungrouped']}")
    print()
    print("[미처리 추가] meta.yaml에만 있음")
    for e in s["pending_add"] or [None]:
        print(f"{e['id']} url={e['url'] or '-'} clone={e['clone']}" if e else "없음")
    print("[미처리 제거] index.yaml에만 있음")
    for e in s["pending_remove"] or [None]:
        print(f"{e['id']} ({e['skills']} skills)" if e else "없음")
    where = "배포 사본과 사용자 목록" if s["mode"] == "user" else "meta.yaml, index.yaml"
    print(f"[등록되지 않은 clone] {where} 어디에도 없음")
    print("\n".join(s["orphan_clones"]) or "없음")
    o = s["overrides"]
    if o and any(o.values()):
        print("[사용자 설정] 위 수치에는 끈 스킬도 포함")
        print(f"끈 source: {', '.join(o['disabled_sources']) or '없음'}")
        print(f"끈 스킬: {', '.join(o['disabled_skills']) or '없음'}")
        print(f"우선순위: {', '.join(f'{i}={n}' for i, n in o['priority'].items()) or '없음'}")
        print(f"사용 기록: {'켜짐' if o['usage_log'] else '꺼짐'}")
    print("[문제]")
    print("\n".join(s["problems"]) or "없음")


def main() -> None:
    ap = argparse.ArgumentParser(description="design-router 등록 현황을 출력한다(읽기 전용).")
    ap.add_argument("--home", help="데이터 폴더. 생략하면 DESIGN_ROUTER_HOME, 그다음 ~/.design-router")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap.add_argument("--parse-url", metavar="URL", help="GitHub 주소를 해석해 id, url, branch, branch_candidates를 출력")
    args = ap.parse_args()

    if args.parse_url is not None:
        parsed = parse_url(args.parse_url)
        if not parsed:
            if has_url_credentials(re.split(r"[?#]", args.parse_url, maxsplit=1)[0].strip()):
                sys.exit("error: URL에 사용자 이름, 암호나 토큰을 넣지 마십시오. 비공개 HTTPS는 Git credential helper를 사용하십시오.")
            sys.exit("error: GitHub 저장소 주소로 해석할 수 없습니다.")
        if args.json:
            print(json.dumps(parsed, ensure_ascii=False, sort_keys=True, indent=2))
        else:
            for key in ("id", "url", "branch"):
                print(f"{key}: {parsed[key]}")
            if len(parsed["branch_candidates"]) > 1:  # 하나뿐인 후보는 branch와 같다.
                print(f"branch_candidates: {', '.join(parsed['branch_candidates'])}")
        return

    s = status(data_home(args.home))
    if args.json:
        print(json.dumps(s, ensure_ascii=False, sort_keys=True, indent=2))
    else:
        print_human(s)


if __name__ == "__main__":
    main()
