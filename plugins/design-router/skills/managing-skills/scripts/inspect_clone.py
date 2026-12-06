# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""clone 안의 SKILL.md를 나열하거나 include, exclude glob이 고르는 스킬을 미리 계산한다. 파일을 기록하지 않는다.

상대 경로는 데이터 폴더(--home, 환경 변수 DESIGN_ROUTER_HOME, ~/.design-router 순서) 기준으로 해석한다.

사용법:
    uv run inspect_clone.py <owner>/<repo> [--home <path>] [--json]
    uv run inspect_clone.py <owner>/<repo> --include <glob> [--include <glob> ...] [--exclude <glob> ...] [--json]
"""

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

DESC_MAX = 120


def parse_frontmatter(text: str) -> dict:
    # 플러그인 scripts/sync.py의 parse_frontmatter와 같은 동작이어야 이름 판정이 sync 결과와 일치한다.
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        data = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        data = {}
        for line in text[3:end].splitlines():
            key, sep, value = line.partition(":")
            if sep and not line.startswith((" ", "\t")):
                data[key.strip()] = value.strip().strip("'\"")
    return data if isinstance(data, dict) else {}


def all_skill_files(root: Path) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        if "SKILL.md" in filenames:
            found.append(Path(dirpath, "SKILL.md"))
    return sorted(found)


def glob_skill_files(root: Path, includes: list[str], excludes: list[str], warnings: list[str]) -> list[Path]:
    # 플러그인 scripts/sync.py의 index()와 같은 집합 연산과 경고 조건을 따른다.
    included = {p for pattern in includes for p in root.glob(pattern)}
    excluded = set()
    for pattern in excludes:
        hits = set(root.glob(pattern))
        if not hits:
            warnings.append(f"warn: exclude {pattern} 에 맞는 파일 없음")
        excluded |= hits
    files = sorted(included - excluded)
    if not files:
        warnings.append("warn: include 에 맞는 SKILL.md 없음")
    return files


def describe(root: Path, f: Path) -> dict:
    fm = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
    desc = " ".join(str(fm.get("description") or "").split())
    return {
        "path": f.relative_to(root).as_posix(),
        "name": str(fm.get("name") or f.parent.name),
        "description": desc if len(desc) <= DESC_MAX else desc[: DESC_MAX - 3] + "...",
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="clone 안의 SKILL.md를 읽기 전용으로 조사한다.")
    ap.add_argument("clone", help="clone 경로. 상대 경로는 데이터 폴더 기준 (예: <owner>/<repo>)")
    ap.add_argument("--home", help="데이터 폴더. 생략하면 DESIGN_ROUTER_HOME, 그다음 ~/.design-router")
    ap.add_argument("--include", action="append", default=[], help="sync.py include와 같은 glob, 여러 번 지정 가능")
    ap.add_argument("--exclude", action="append", default=[], help="sync.py exclude와 같은 glob, 여러 번 지정 가능")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    args = ap.parse_args()

    home = Path(args.home or os.environ.get("DESIGN_ROUTER_HOME") or "~/.design-router").expanduser()
    # 절대 경로는 그대로 쓴다. Path의 / 연산은 오른쪽이 절대 경로이면 왼쪽을 버린다.
    root = (home / args.clone).resolve()
    if not root.is_dir():
        sys.exit(f"error: clone 경로가 디렉토리가 아닙니다: {args.clone}")
    if args.exclude and not args.include:
        sys.exit("error: --exclude 는 --include 와 함께 써야 합니다.")

    warnings: list[str] = []
    mode = "glob" if args.include else "all"
    files = glob_skill_files(root, args.include, args.exclude, warnings) if args.include else all_skill_files(root)
    skills = [describe(root, f) for f in files]

    by_name: dict[str, list[str]] = {}
    for s in skills:
        by_name.setdefault(s["name"], []).append(s["path"])
    duplicates = [{"name": n, "count": len(p), "paths": p} for n, p in sorted(by_name.items()) if len(p) > 1]
    for s in skills:
        s["copy"] = len(by_name[s["name"]]) > 1

    if args.json:
        out = {"root": str(root), "mode": mode, "count": len(skills), "skills": skills,
               "duplicates": duplicates, "warnings": warnings}
        print(json.dumps(out, ensure_ascii=False, sort_keys=True, indent=2))
        return

    for s in skills:
        mark = " [사본]" if s["copy"] else ""
        print(f"{s['path']}  name={s['name']}{mark}")
        if mode == "all":
            print(f"    {s['description'] or '(description 없음)'}")
    print(f"count: {len(skills)}")
    if duplicates:
        print(f"[같은 이름이 여러 위치에 있음] {len(duplicates)}개 이름")
        for d in duplicates:
            print(f"{d['name']}: {d['count']}곳")
            for p in d["paths"]:
                print(f"    {p}")
    for w in warnings:
        print(w)


if __name__ == "__main__":
    main()
