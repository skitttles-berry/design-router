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

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
# 스킬 폴더가 링크여도 플러그인의 scripts/를 찾도록 이 파일의 실제 위치에서 계산한다.
SCRIPTS = Path(os.path.realpath(__file__)).parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
# sync.py와 같은 함수로 SKILL.md를 고르고 frontmatter를 읽어야 이름 판정이 sync 결과와 일치한다.
from common import as_line, is_file_in, is_usable_name, parse_frontmatter, resolve_home, select_skill_files  # noqa: E402

DESC_MAX = 120


def all_skill_files(root: Path) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        f = Path(dirpath, "SKILL.md")
        if "SKILL.md" in filenames and is_file_in(f, root):
            found.append(f)
    return sorted(found)


def describe(root: Path, f: Path) -> dict:
    fm = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
    name = as_line(fm.get("name") or "")
    desc = " ".join(as_line(fm.get("description") or "").split())
    return {
        "path": f.relative_to(root).as_posix(),
        "name": name if is_usable_name(name) else f.parent.name,
        "description": desc if len(desc) <= DESC_MAX else desc[: DESC_MAX - 3] + "...",
    }


def main() -> None:
    sys.stdout.reconfigure(errors="backslashreplace")  # SKILL.md의 값에는 UTF-8로 쓸 수 없는 문자가 있을 수 있다.
    ap = argparse.ArgumentParser(description="clone 안의 SKILL.md를 읽기 전용으로 조사한다.")
    ap.add_argument("clone", help="clone 경로. 상대 경로는 데이터 폴더 기준 (예: <owner>/<repo>)")
    ap.add_argument("--home", help="데이터 폴더. 생략하면 DESIGN_ROUTER_HOME, 그다음 ~/.design-router")
    ap.add_argument("--include", action="append", default=[], help="sync.py include와 같은 glob, 여러 번 지정 가능")
    ap.add_argument("--exclude", action="append", default=[], help="sync.py exclude와 같은 glob, 여러 번 지정 가능")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    args = ap.parse_args()

    # 절대 경로는 그대로 쓴다. Path의 / 연산은 오른쪽이 절대 경로이면 왼쪽을 버린다.
    root = (resolve_home(args.home) / args.clone).resolve()
    if not root.is_dir():
        sys.exit(f"error: clone 경로가 디렉토리가 아닙니다: {args.clone}")
    if args.exclude and not args.include:
        sys.exit("error: --exclude 는 --include 와 함께 써야 합니다.")

    mode = "glob" if args.include else "all"
    files, problems = select_skill_files(root, args.include, args.exclude) if args.include else (all_skill_files(root), [])
    warnings = [f"warn: {p}" for p in problems]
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
