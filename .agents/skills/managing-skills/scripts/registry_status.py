# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""repo/meta.yaml, repo/index.yaml, repo/ 아래 clone 폴더를 읽어 등록 현황을 출력한다. 파일을 기록하지 않는다.

사용법:
    uv run registry_status.py [--root <path>] [--json]
    uv run registry_status.py --parse-url <url> [--json]
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

OWNER = r"[A-Za-z0-9-]+"
NAME = r"[A-Za-z0-9_.-]+"
URL_FORMS = [
    re.compile(rf"^https?://(?:www\.)?github\.com/(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?"
               rf"(?:/(?:tree|blob)/(?P<b>[^/]+)(?:/.*)?)?/?$"),
    re.compile(rf"^git@github\.com:(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?/?$"),
    re.compile(rf"^ssh://git@github\.com/(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?/?$"),
    re.compile(rf"^(?P<o>{OWNER})/(?P<r>{NAME}?)(?:\.git)?/?$"),
]


def parse_url(text: str) -> dict | None:
    """GitHub 주소에서 id, 정규화한 clone 주소, 브랜치 힌트를 구한다. 해석할 수 없으면 None."""
    for form in URL_FORMS:
        m = form.match(text.strip())
        if m and m["r"] not in ("", ".", ".."):
            sid = f"{m['o']}/{m['r']}"
            return {"id": sid, "url": f"https://github.com/{sid}.git", "branch": m.groupdict().get("b") or ""}
    return None


def git_head(path: Path) -> str | None:
    r = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def project_root(arg: str | None) -> Path:
    if arg:
        root = Path(arg).resolve()
    else:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit("error: git 저장소 밖에서 실행했습니다. --root 로 프로젝트 루트를 지정하세요.")
        root = Path(r.stdout.strip())
    for need in ("repo/meta.yaml", "scripts/sync.py"):
        if not (root / need).is_file():
            sys.exit(f"error: {root / need} 이 없습니다. design-router 프로젝트 루트가 아닙니다.")
    return root


def load_yaml(path: Path, problems: list[str]):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        problems.append(f"{path.name} 없음")
    except (OSError, ValueError, yaml.YAMLError) as e:
        problems.append(f"{path.name} 읽기 실패: {type(e).__name__}")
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


def status(root: Path) -> dict:
    repo = root / "repo"
    problems: list[str] = []
    meta = load_yaml(repo / "meta.yaml", problems)
    index = load_yaml(repo / "index.yaml", problems)

    # GitHub id는 대소문자를 구분하지 않으므로 소문자 키로 비교하고 표기는 파일에 적힌 대로 보존한다.
    declared: dict[str, dict] = {}
    for i, src in enumerate(source_list(meta, "meta.yaml", problems)):
        if not isinstance(src, dict):
            problems.append(f"meta.yaml sources[{i}]: 매핑이 아님")
            continue
        sid, url = src.get("id"), src.get("url")
        if not sid and url:
            parsed = parse_url(str(url))
            if not parsed:
                problems.append(f"meta.yaml sources[{i}]: 주소에서 id를 구할 수 없음 ({url})")
                continue
            sid = parsed["id"]
        if not sid:
            problems.append(f"meta.yaml sources[{i}]: id와 url이 모두 없음")
            continue
        sid = str(sid)
        if sid.lower() in declared:
            problems.append(f"meta.yaml: id 중복 {sid}")
            continue
        declared[sid.lower()] = {"id": sid, "url": "" if url is None else str(url)}

    indexed: list[dict] = []
    for i, src in enumerate(source_list(index, "index.yaml", problems)):
        if not isinstance(src, dict) or not src.get("id"):
            problems.append(f"index.yaml sources[{i}]: id 없음")
            continue
        skills = src.get("skills") if isinstance(src.get("skills"), list) else []
        indexed.append({"id": str(src["id"]), "commit": str(src.get("commit") or ""), "skills": skills})
    indexed_keys = {s["id"].lower() for s in indexed}

    sources, pending_remove, seen = [], [], set()
    groups: dict[str, int] = {}
    ungrouped = 0
    for src in indexed:
        for skill in src["skills"]:
            if not isinstance(skill, dict):
                continue
            seen.add(skill.get("id"))
            if skill.get("group"):
                groups[str(skill["group"])] = groups.get(str(skill["group"]), 0) + 1
            else:
                ungrouped += 1
        entry = {"id": src["id"], "commit": src["commit"], "skills": len(src["skills"])}
        if src["id"].lower() not in declared:
            pending_remove.append(entry)
            continue
        clone = repo / src["id"]
        if not clone.is_dir():
            entry.update(clone="없음", head="")
        else:
            head = git_head(clone)
            if head is None:
                problems.append(f"{src['id']}: clone HEAD를 읽을 수 없음")
            entry.update(clone="일치" if head == src["commit"] else "어긋남", head=head or "")
        sources.append(entry)

    pending_add = [
        {**d, "clone": "있음" if (repo / d["id"]).is_dir() else "없음"}
        for key, d in sorted(declared.items()) if key not in indexed_keys
    ]
    known = set(declared) | indexed_keys
    orphans = sorted(
        f"{owner.name}/{d.name}"
        for owner in repo.iterdir() if owner.is_dir() and not owner.name.startswith(".")
        for d in owner.iterdir() if d.is_dir() and f"{owner.name}/{d.name}".lower() not in known
    )
    return {
        "sources": sources,
        "groups": dict(sorted(groups.items())),
        "ungrouped": ungrouped,
        "source_count": len(indexed),
        "meta_source_count": len(declared),
        # sync.py의 total과 같게 스킬 id 기준으로 중복을 제거해 센다.
        "total_skills": len(seen),
        "pending_add": pending_add,
        "pending_remove": sorted(pending_remove, key=lambda e: e["id"].lower()),
        "orphan_clones": orphans,
        "problems": problems,
    }


def print_human(s: dict) -> None:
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
    print("[등록되지 않은 clone] meta.yaml, index.yaml 어디에도 없음")
    print("\n".join(s["orphan_clones"]) or "없음")
    print("[문제]")
    print("\n".join(s["problems"]) or "없음")


def main() -> None:
    ap = argparse.ArgumentParser(description="design-router 등록 현황을 출력한다(읽기 전용).")
    ap.add_argument("--root", help="프로젝트 루트. 생략하면 현재 디렉토리의 git 최상위 경로")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap.add_argument("--parse-url", metavar="URL", help="GitHub 주소를 해석해 id, url, branch를 출력")
    args = ap.parse_args()

    if args.parse_url is not None:
        parsed = parse_url(args.parse_url)
        if not parsed:
            sys.exit(f"error: GitHub 저장소 주소로 해석할 수 없습니다: {args.parse_url}")
        if args.json:
            print(json.dumps(parsed, ensure_ascii=False, sort_keys=True, indent=2))
        else:
            for key in ("id", "url", "branch"):
                print(f"{key}: {parsed[key]}")
        return

    s = status(project_root(args.root))
    if args.json:
        print(json.dumps(s, ensure_ascii=False, sort_keys=True, indent=2))
    else:
        print_human(s)


if __name__ == "__main__":
    main()
