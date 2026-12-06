# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""repo/routes.yaml, repo/index.yaml, repo/meta.yaml을 읽어 라우팅 후보를 좁힌다. 파일을 기록하지 않는다.

사용법:
    uv run find_skills.py groups [--root <path>] [--json]
    uv run find_skills.py search [--group G]... [--keyword K]... [--limit N] [--root <path>] [--json]
    uv run find_skills.py show <id 또는 이름>... [--root <path>] [--json]

종료 코드: 0 정상, 1 show에서 찾지 못함 또는 이름 중복, 2 사용법 오류, 3 인덱스 파일 없음 또는 읽기 실패
"""

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

DEFAULT_LIMIT = 30


def load(root: Path) -> tuple[dict, dict, dict]:
    """세 YAML 파일을 읽는다. 하나라도 없거나 읽을 수 없으면 종료 코드 3으로 끝낸다."""
    loaded = []
    for name in ("meta.yaml", "index.yaml", "routes.yaml"):
        path = root / "repo" / name
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("최상위가 매핑이 아님")
        except (OSError, ValueError, yaml.YAMLError) as e:
            print(f"error: {path} 을 읽을 수 없습니다 ({type(e).__name__}: {e})", file=sys.stderr)
            print(f"design-router 폴더({root})에서 `uv run scripts/sync.py` 를 실행해 인덱스를 다시 만드세요.",
                  file=sys.stderr)
            sys.exit(3)
        loaded.append(data)
    return loaded[0], loaded[1], loaded[2]


def emit(data: dict, as_json: bool, human) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        human(data)


def cmd_groups(root: Path, meta: dict, routes: dict, as_json: bool) -> int:
    skills = routes.get("skills") or []
    counts: dict[str, int] = {}
    for s in skills:
        if s.get("group"):
            counts[s["group"]] = counts.get(s["group"], 0) + 1
    groups = [{"name": g, "categories": list(cats or []), "skills": counts.get(g, 0)}
              for g, cats in (meta.get("category_groups") or {}).items()]
    data = {"root": str(root), "groups": groups,
            "ungrouped": sum(1 for s in skills if not s.get("group")), "total": len(skills)}

    def human(d):
        print(f"root: {d['root']}")
        for g in d["groups"]:
            print(f"{g['name']}: {g['skills']} skills ({', '.join(g['categories'])})")
        print(f"(그룹 없음): {d['ungrouped']}")
        print(f"total: {d['total']} skills")

    emit(data, as_json, human)
    return 0


def cmd_search(root: Path, meta: dict, routes: dict, args) -> int:
    known = list(meta.get("category_groups") or {})
    groups = list(dict.fromkeys(args.group or []))
    bad = [g for g in groups if g not in known]
    if bad:
        print(f"error: 없는 그룹 이름: {', '.join(bad)}", file=sys.stderr)
        print(f"쓸 수 있는 그룹: {', '.join(known)}", file=sys.stderr)
        return 2
    keywords = list(dict.fromkeys(k.lower() for k in args.keyword or []))
    # contracts.md 규칙: 그룹으로 좁혀도 성격이 섞인 general 그룹은 후보에 함께 넣는다.
    allowed = set(groups) | {"general"}

    ranked = []
    for order, s in enumerate(routes.get("skills") or []):
        if groups and s.get("group") not in allowed:
            continue
        subs = [{"name": c.get("name", ""), "summary": c.get("summary", "")} for c in s.get("subcommands") or []]
        fields = [str(s.get("id", "")), str(s.get("category") or ""), str(s.get("summary", ""))]
        fields += [str(v) for c in subs for v in (c["name"], c["summary"])]
        hay = "\n".join(fields).lower()
        score = sum(1 for k in keywords if k in hay)
        if keywords and score == 0:
            continue
        for c in subs:
            text = f"{c['name']}\n{c['summary']}".lower()
            c["matched"] = any(k in text for k in keywords)
        entry = {"id": s.get("id"), "group": s.get("group"), "category": s.get("category"),
                 "invocation": s.get("invocation"), "priority": s.get("priority", 0),
                 "summary": s.get("summary", ""), "score": score,
                 "mentions_keys": list(s.get("mentions_keys") or []), "subcommands": subs}
        ranked.append((order, entry))
    if keywords:
        ranked.sort(key=lambda p: (-p[1]["score"], -p[1]["priority"], p[0]))
    shown = [e for _, e in ranked[:args.limit]]
    data = {"root": str(root), "query": {"groups": groups, "keywords": keywords, "limit": args.limit},
            "matched": len(ranked), "shown": len(shown), "skills": shown}

    def human(d):
        q = d["query"]
        print(f"root: {d['root']}")
        print(f"group: {', '.join(dict.fromkeys(q['groups'] + ['general'])) if q['groups'] else '(전체)'}"
              f" / keyword: {', '.join(q['keywords']) or '(없음)'}")
        if d["shown"] < d["matched"]:
            print(f"결과: 전체 {d['matched']}건 중 {d['shown']}건 표시 (--limit {q['limit']})")
        else:
            print(f"결과: {d['matched']}건")
        for e in d["skills"]:
            tags = [f"group={e['group'] or '-'}", f"category={e['category'] or '-'}", f"priority={e['priority']}"]
            if keywords:
                tags.append(f"score={e['score']}")
            if e["invocation"] == "manual":
                tags.append("manual")
            print(f"- {e['id']} [{' '.join(tags)}]")
            print(f"  {e['summary']}")
            if e["subcommands"]:
                names = [c["name"] + ("*" if c["matched"] else "") for c in e["subcommands"]]
                print(f"  하위 명령: {', '.join(names)}")
            if e["mentions_keys"]:
                print(f"  언급된 키: {', '.join(e['mentions_keys'])}")

    emit(data, args.json, human)
    return 0


def cmd_show(root: Path, index: dict, routes: dict, args) -> int:
    repo = root / "repo"
    routable = {str(s.get("id")).lower(): {c.get("name") for c in s.get("subcommands") or []}
                for s in routes.get("skills") or []}
    by_id: dict[str, tuple[dict, dict]] = {}
    by_name: dict[str, list[str]] = {}
    for src in index.get("sources") or []:
        for sk in src.get("skills") or []:
            key = str(sk.get("id")).lower()
            by_id[key] = (src, sk)
            by_name.setdefault(str(sk.get("name")).lower(), []).append(key)

    def abs_or_none(rel):
        return str(repo / rel) if rel else None

    skills, not_found, seen = [], [], set()
    for q in args.names:
        key = q.lower()
        if key not in by_id:
            hits = by_name.get(key, [])
            if len(hits) != 1:
                not_found.append({"query": q, "candidates": sorted(by_id[h][1]["id"] for h in hits)})
                continue
            key = hits[0]
        if key in seen:
            continue
        seen.add(key)
        src, sk = by_id[key]
        skill_dir = repo / sk.get("path", "")
        skill_md = skill_dir / "SKILL.md"
        names = routable.get(key, set())
        skills.append({
            "id": sk.get("id"), "name": sk.get("name"), "source": src.get("id"), "commit": src.get("commit"),
            "category": sk.get("category"), "group": sk.get("group"), "invocation": sk.get("invocation"),
            "priority": src.get("priority", 0), "description": sk.get("description", ""),
            "short_description": sk.get("short_description"), "default_prompt": sk.get("default_prompt"),
            "argument_hint": sk.get("argument_hint"), "mentions_keys": list(sk.get("mentions_keys") or []),
            "subcommands": [{"name": c.get("name"), "description": c.get("description", ""),
                             "routable": c.get("name") in names} for c in sk.get("subcommands") or []],
            "skill_dir": str(skill_dir), "skill_md": str(skill_md), "skill_md_exists": skill_md.is_file(),
            "preview": abs_or_none(sk.get("preview")), "demo_prompt": abs_or_none(sk.get("demo_prompt")),
        })
    data = {"root": str(root), "skills": skills, "not_found": not_found}

    def human(d):
        print(f"root: {d['root']}")
        for s in d["skills"]:
            print()
            print(f"[{s['id']}]")
            print(f"source: {s['source']} @ {s['commit']}")
            print(f"group: {s['group'] or '-'} / category: {s['category'] or '-'}"
                  f" / invocation: {s['invocation']} / priority: {s['priority']}")
            print(f"description: {s['description']}")
            for k in ("short_description", "default_prompt", "argument_hint"):
                if s[k]:
                    print(f"{k}: {s[k]}")
            if s["mentions_keys"]:
                print(f"mentions_keys: {', '.join(s['mentions_keys'])}")
            for c in s["subcommands"]:
                print(f"  - {c['name']}{'' if c['routable'] else ' (라우팅 제외)'}: {c['description']}")
            print(f"skill_md: {s['skill_md']}{'' if s['skill_md_exists'] else ' (없음)'}")
            for k in ("preview", "demo_prompt"):
                if s[k]:
                    print(f"{k}: {s[k]}")
        for n in d["not_found"]:
            print()
            if n["candidates"]:
                print(f"[이름 중복] {n['query']}: 전체 id로 다시 지정하세요")
                for c in n["candidates"]:
                    print(f"  - {c}")
            else:
                print(f"[찾지 못함] {n['query']}")

    emit(data, args.json, human)
    return 1 if not_found else 0


def positive(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("1 이상의 정수여야 합니다")
    return n


def main() -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="design-router 폴더. 생략하면 이 스크립트의 실제 경로에서 구한다")
    common.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap = argparse.ArgumentParser(description="design-router 인덱스에서 디자인 스킬 후보를 찾는다(읽기 전용).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("groups", parents=[common], help="그룹, 분야, 그룹별 스킬 수")
    p = sub.add_parser("search", parents=[common], help="routes.yaml에서 후보 검색")
    p.add_argument("--group", action="append", help="그룹 이름. 여러 번 줄 수 있고 general 그룹이 함께 들어간다")
    p.add_argument("--keyword", action="append", help="대소문자를 무시한 부분 문자열. 여러 번 줄 수 있다")
    p.add_argument("--limit", type=positive, default=DEFAULT_LIMIT, help=f"최대 표시 건수 (기본 {DEFAULT_LIMIT})")
    p = sub.add_parser("show", parents=[common], help="index.yaml에서 상세 조회")
    p.add_argument("names", nargs="+", metavar="ID_OR_NAME", help="전체 id(대소문자 무시) 또는 유일한 스킬 이름")
    args = ap.parse_args()

    # 심볼릭 링크로 실행해도 원본 위치를 기준으로 삼는다: <root>/.agents/skills/using-design-skills/scripts/
    root = Path(args.root).resolve() if args.root else Path(os.path.realpath(__file__)).parents[4]
    meta, index, routes = load(root)
    if args.cmd == "groups":
        return cmd_groups(root, meta, routes, args.json)
    if args.cmd == "search":
        return cmd_search(root, meta, routes, args)
    return cmd_show(root, index, routes, args)


if __name__ == "__main__":
    sys.exit(main())
