# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더의 routes.yaml, index.yaml, meta.yaml을 읽어 라우팅 후보를 좁힌다. 파일을 기록하지 않는다.

데이터 폴더는 --home, 환경 변수 DESIGN_ROUTER_HOME, ~/.design-router 순서로 정하고 링크를 따라간다.
데이터 폴더에 .distributed/가 있으면 사용자 모드로, 배포 사본과 사용자 목록을 함께 읽는다.

사용법:
    uv run find_skills.py groups [--home <path>] [--json]
    uv run find_skills.py search [--group G]... [--keyword K]... [--limit N] [--home <path>] [--json]
    uv run find_skills.py show <id 또는 이름>... [--home <path>] [--json]

종료 코드: 0 정상, 1 show에서 찾지 못함 또는 이름 중복, 2 사용법 오류,
3 데이터 폴더 없음 또는 목록 파일 없음, 읽기 실패
"""

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
# 스킬 폴더가 링크여도 플러그인의 scripts/를 찾도록 이 파일의 실제 위치에서 계산한다.
SCRIPTS = Path(os.path.realpath(__file__)).parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from common import LIST_FILES, is_user_mode, resolve_home  # noqa: E402

DEFAULT_LIMIT = 30
OUTSIDE_LIMIT = 10  # 그룹 밖 후보의 최대 표시 건수(조정값)


def load_list(folder: Path, home: Path, mode: str) -> tuple[dict, dict, dict]:
    """한 목록의 세 YAML 파일을 읽는다. 하나라도 없거나 읽을 수 없으면 종료 코드 3으로 끝낸다."""
    loaded = []
    for name in LIST_FILES:
        path = folder / name
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("최상위가 매핑이 아님")
        except (OSError, ValueError, yaml.YAMLError) as e:
            print(f"error: {path} 을 읽을 수 없습니다 ({type(e).__name__}: {e})", file=sys.stderr)
            if mode == "user":
                print("사용자 모드입니다. managing-design-skills 스킬로 최신화를 실행해 목록을 다시 받으세요.",
                      file=sys.stderr)
            else:
                sync = SCRIPTS / "sync.py"
                print(f"작성자 모드입니다. `uv run {sync} --offline --home {home}` 를 실행해 인덱스를 다시 만드세요.",
                      file=sys.stderr)
            sys.exit(3)
        loaded.append(data)
    return loaded[0], loaded[1], loaded[2]


def load(home: Path) -> tuple[str, dict, list, list]:
    """모드를 정하고 목록을 읽어 (mode, meta, [(registry, source)], [(registry, route)])를 돌려준다.

    사용자 모드에서는 배포 사본 뒤에 사용자 목록을 잇고, 배포 사본에 있는 source id는 사용자 목록에서 뺀다.
    """
    if not home.is_dir():
        print(f"error: 데이터 폴더 {home} 이 없습니다", file=sys.stderr)
        print("managing-design-skills 또는 using-design-skills 스킬을 불러 데이터 폴더를 준비하세요.", file=sys.stderr)
        sys.exit(3)
    if not is_user_mode(home):
        meta, index, routes = load_list(home, home, "author")
        return ("author", meta,
                [("distributed", s) for s in index.get("sources") or []],
                [("distributed", s) for s in routes.get("skills") or []])
    meta, index, routes = load_list(home / ".distributed", home, "user")
    _, l_index, l_routes = load_list(home, home, "user")
    # GitHub의 owner/repo는 대소문자를 구분하지 않으므로 id 비교도 대소문자를 무시한다.
    taken = {str(s.get("id")).lower() for s in index.get("sources") or []}
    kept = [s for s in l_index.get("sources") or [] if str(s.get("id")).lower() not in taken]
    kept_skills = {str(sk.get("id")).lower() for s in kept for sk in s.get("skills") or []}
    sources = [("distributed", s) for s in index.get("sources") or []] + [("local", s) for s in kept]
    route_list = [("distributed", s) for s in routes.get("skills") or []]
    route_list += [("local", s) for s in l_routes.get("skills") or [] if str(s.get("id")).lower() in kept_skills]
    # 그룹 대응은 사용자 목록이 배포 사본을 따르므로 배포 사본의 meta를 쓴다.
    return "user", meta, sources, route_list


def emit(data: dict, as_json: bool, human) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        human(data)


def cmd_groups(home: Path, mode: str, meta: dict, routes: list, as_json: bool) -> int:
    skills = [s for _, s in routes]
    counts: dict[str, int] = {}
    for s in skills:
        if s.get("group"):
            counts[s["group"]] = counts.get(s["group"], 0) + 1
    groups = [{"name": g, "categories": list(cats or []), "skills": counts.get(g, 0)}
              for g, cats in (meta.get("category_groups") or {}).items()]
    data = {"home": str(home), "mode": mode, "groups": groups,
            "ungrouped": sum(1 for s in skills if not s.get("group")), "total": len(skills)}

    def human(d):
        print(f"home: {d['home']} ({d['mode']})")
        for g in d["groups"]:
            print(f"{g['name']}: {g['skills']} skills ({', '.join(g['categories'])})")
        print(f"(그룹 없음): {d['ungrouped']}")
        print(f"total: {d['total']} skills")

    emit(data, as_json, human)
    return 0


def cmd_search(home: Path, mode: str, meta: dict, routes: list, args) -> int:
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

    # contracts.md 규칙: 그룹과 키워드를 함께 주면 그룹 밖(general 제외)에서 키워드가 걸린 스킬도 따로 모은다.
    ranked, outside = [], []
    for order, (registry, s) in enumerate(routes):
        out = bool(groups) and s.get("group") not in allowed
        if out and not keywords:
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
                 "mentions_keys": list(s.get("mentions_keys") or []), "subcommands": subs,
                 "registry": registry}
        (outside if out else ranked).append((order, entry))
    if keywords:
        for lst in (ranked, outside):
            lst.sort(key=lambda p: (-p[1]["score"], -p[1]["priority"], p[0]))
    shown = [e for _, e in ranked[:args.limit]]
    data = {"home": str(home), "mode": mode, "query": {"groups": groups, "keywords": keywords, "limit": args.limit},
            "matched": len(ranked), "shown": len(shown), "skills": shown,
            "outside_matched": len(outside), "outside": [e for _, e in outside[:OUTSIDE_LIMIT]]}

    def human(d):
        q = d["query"]
        print(f"home: {d['home']} ({d['mode']})")
        print(f"group: {', '.join(dict.fromkeys(q['groups'] + ['general'])) if q['groups'] else '(전체)'}"
              f" / keyword: {', '.join(q['keywords']) or '(없음)'}")
        if d["shown"] < d["matched"]:
            print(f"결과: 전체 {d['matched']}건 중 {d['shown']}건 표시 (--limit {q['limit']})")
        else:
            print(f"결과: {d['matched']}건")
        print_entries(d["skills"])
        if d["outside"]:
            if len(d["outside"]) < d["outside_matched"]:
                print(f"그룹 밖 후보: 전체 {d['outside_matched']}건 중 {len(d['outside'])}건 표시")
            else:
                print(f"그룹 밖 후보: {d['outside_matched']}건")
            print_entries(d["outside"])

    def print_entries(entries):
        for e in entries:
            tags = [f"group={e['group'] or '-'}", f"category={e['category'] or '-'}", f"priority={e['priority']}"]
            if keywords:
                tags.append(f"score={e['score']}")
            if e["invocation"] == "manual":
                tags.append("manual")
            if e["registry"] == "local":
                tags.append("local")
            print(f"- {e['id']} [{' '.join(tags)}]")
            print(f"  {e['summary']}")
            if e["subcommands"]:
                names = [c["name"] + ("*" if c["matched"] else "") for c in e["subcommands"]]
                print(f"  하위 명령: {', '.join(names)}")
            if e["mentions_keys"]:
                print(f"  언급된 키: {', '.join(e['mentions_keys'])}")

    emit(data, args.json, human)
    return 0


def cmd_show(home: Path, mode: str, sources: list, routes: list, args) -> int:
    # 두 목록의 path 모두 데이터 폴더 기준이다. clone이 아직 없어도 경로는 알린다.
    routable = {str(s.get("id")).lower(): {c.get("name") for c in s.get("subcommands") or []}
                for _, s in routes}
    by_id: dict[str, tuple[str, dict, dict]] = {}
    by_name: dict[str, list[str]] = {}
    for registry, src in sources:
        for sk in src.get("skills") or []:
            key = str(sk.get("id")).lower()
            by_id[key] = (registry, src, sk)
            by_name.setdefault(str(sk.get("name")).lower(), []).append(key)

    def abs_or_none(rel):
        return str(home / rel) if rel else None

    skills, not_found, seen = [], [], set()
    for q in args.names:
        key = q.lower()
        if key not in by_id:
            hits = by_name.get(key, [])
            if len(hits) != 1:
                not_found.append({"query": q, "candidates": sorted(by_id[h][2]["id"] for h in hits)})
                continue
            key = hits[0]
        if key in seen:
            continue
        seen.add(key)
        registry, src, sk = by_id[key]
        skill_dir = home / sk.get("path", "")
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
            "registry": registry,
        })
    data = {"home": str(home), "mode": mode, "skills": skills, "not_found": not_found}

    def human(d):
        print(f"home: {d['home']} ({d['mode']})")
        for s in d["skills"]:
            print()
            print(f"[{s['id']}]")
            print(f"source: {s['source']} @ {s['commit']} ({s['registry']})")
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
    common.add_argument("--home", help="데이터 폴더. 생략하면 DESIGN_ROUTER_HOME, ~/.design-router 순서로 정한다")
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

    home = resolve_home(args.home)
    mode, meta, sources, routes = load(home)
    if args.cmd == "groups":
        return cmd_groups(home, mode, meta, routes, args.json)
    if args.cmd == "search":
        return cmd_search(home, mode, meta, routes, args)
    return cmd_show(home, mode, sources, routes, args)


if __name__ == "__main__":
    sys.exit(main())
