# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""repo/meta.yaml의 sources를 clone/최신화하고 repo/index.yaml을 다시 생성한다.

사용법:
    uv run scripts/sync.py            # fetch 후 인덱싱
    uv run scripts/sync.py --offline  # fetch 없이 인덱싱만 (include 수정 후 확인용)

meta.yaml은 사람이 편집하며 이 스크립트는 읽기만 한다.
index.yaml은 이 스크립트만 기록한다(source별 commit, skills).
"""

import subprocess
import sys
from pathlib import Path

import yaml

REPO_DIR = Path(__file__).resolve().parent.parent / "repo"
META = REPO_DIR / "meta.yaml"
INDEX = REPO_DIR / "index.yaml"
HEADER = """\
# 생성 파일: `uv run scripts/sync.py` 가 meta.yaml 을 읽어 기록한다. 직접 고치지 않는다.
# - sources[].commit 은 인덱싱한 clone 의 HEAD 다.
# - skills[].path 는 repo/ 기준 스킬 디렉토리, skills[].id 는 <source.id>/<name> 이다.
"""


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def fetch(src: dict) -> None:
    dest = REPO_DIR / src["id"]
    branch = src.get("branch", "main")
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "--depth", "1", "--branch", branch, src["url"], str(dest))
        return
    # clone은 upstream 미러이므로 로컬 변경을 보존하지 않는다(force push에도 대응).
    git("fetch", "--depth", "1", "origin", branch, cwd=dest)
    git("reset", "--hard", "FETCH_HEAD", cwd=dest)


def parse_frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        data = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        # 따옴표 없는 콜론 등으로 YAML이 깨진 frontmatter: key: value 한 줄씩 읽는다.
        data = {}
        for line in text[3:end].splitlines():
            key, sep, value = line.partition(":")
            if sep and not line.startswith((" ", "\t")):
                data[key.strip()] = value.strip().strip("'\"")
    return data if isinstance(data, dict) else {}


def index(src: dict) -> list[dict]:
    root = REPO_DIR / src["id"]
    files = sorted({p for pattern in src["include"] for p in root.glob(pattern)})
    if not files:
        print(f"warn: {src['id']}: include 에 맞는 SKILL.md 없음", file=sys.stderr)
    skills = []
    for f in files:
        fm = parse_frontmatter(f.read_text(encoding="utf-8"))
        name = str(fm.get("name") or f.parent.name)
        desc = " ".join(str(fm.get("description") or "").split())
        if not desc:
            print(f"warn: {f.relative_to(REPO_DIR)}: description 없음", file=sys.stderr)
        skills.append({
            "id": f"{src['id']}/{name}",
            "name": name,
            "path": str(f.parent.relative_to(REPO_DIR)),
            "description": desc,
        })
    return skills


def main() -> None:
    offline = "--offline" in sys.argv[1:]
    meta = yaml.safe_load(META.read_text(encoding="utf-8"))
    seen: dict[str, str] = {}
    sources = []
    for src in meta["sources"]:
        if not offline:
            fetch(src)
        commit = git("rev-parse", "HEAD", cwd=REPO_DIR / src["id"])
        skills = index(src)
        for s in skills:
            if s["id"] in seen:
                print(f"warn: 스킬 id 중복 {s['id']} ({seen[s['id']]}, {s['path']})", file=sys.stderr)
            seen[s["id"]] = s["path"]
        sources.append({"id": src["id"], "commit": commit, "skills": skills})
        print(f"{src['id']}: {len(skills)} skills @ {commit[:7]}")

    known = {s["id"] for s in meta["sources"]}
    for d in sorted(REPO_DIR.glob("*/*/")):
        if f"{d.parent.name}/{d.name}" not in known:
            print(f"warn: meta.yaml 에 없는 clone {d.relative_to(REPO_DIR)}", file=sys.stderr)

    out = {"version": 1, "sources": sources}
    body = yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000)
    INDEX.write_text(HEADER + body, encoding="utf-8")
    print(f"total: {len(seen)} skills")


if __name__ == "__main__":
    main()
