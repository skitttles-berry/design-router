# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더의 routes.yaml, index.yaml, meta.yaml을 읽어 라우팅 후보를 좁힌다. 파일을 기록하지 않는다.

예외로, 중단된 배포 사본 교체나 생성 파일 쌍의 중단된 기록이 남아 있으면 목록을 읽기 전에 복구한다.
데이터 폴더는 --home, 환경 변수 DESIGN_ROUTER_HOME, ~/.design-router 순서로 정하고 링크를 따라간다.
데이터 폴더에 .distributed/가 있으면 사용자 모드로, 배포 사본과 사용자 목록을 함께 읽고 overrides.yaml을 적용한다.

사용법:
    uv run find_skills.py groups [--home <path>] [--json]
    uv run find_skills.py search [--group G]... [--keyword K]... [--limit N] [--home <path>] [--json]
    uv run find_skills.py show <id 또는 이름>... [--include-disabled] [--home <path>] [--json]

종료 코드: 0 정상, 1 show에서 찾지 못함 또는 이름 중복, 2 사용법 오류,
3 데이터 폴더 없음 또는 목록 파일 없음, 읽기 실패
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
from common import id_key, resolve_home  # noqa: E402
from registry import ListError, Registry, drop_disabled, load_registry  # noqa: E402

DEFAULT_LIMIT = 30
OUTSIDE_LIMIT = 10  # 그룹 밖 후보의 최대 표시 건수(조정값)
# 키워드가 걸린 자리의 강도(조정값). 키워드마다 걸린 자리 가운데 가장 강한 것을 쓴다.
ID_STRENGTH = 3
LABEL_STRENGTH = 2  # category, summary, 하위 명령의 name과 summary
DETAIL_STRENGTH = 1  # description, 하위 명령의 description, 묶음 단위라 스킬을 구분하지 못하는 keywords


def load(home: Path, include_disabled: bool) -> Registry:
    """합쳐진 등록 목록을 읽는다. 읽을 수 없으면 모드에 맞는 안내를 내고 종료 코드 3으로 끝낸다."""
    if not home.is_dir():
        print(f"error: 데이터 폴더 {home} 이 없습니다", file=sys.stderr)
        print("managing-design-skills 또는 using-design-skills 스킬을 불러 데이터 폴더를 준비하세요.", file=sys.stderr)
        sys.exit(3)
    try:
        return load_registry(home, include_disabled=include_disabled)
    except ListError as e:
        print(f"error: {e}", file=sys.stderr)
        if e.mode == "user":
            print("사용자 모드입니다. managing-design-skills 스킬로 최신화를 실행해 목록을 다시 받으세요.",
                  file=sys.stderr)
        else:
            sync = SCRIPTS / "sync.py"
            print(f"작성자 모드입니다. `uv run {sync} --offline --home {home}` 를 실행해 인덱스를 다시 만드세요.",
                  file=sys.stderr)
        sys.exit(3)


def emit(data: dict, as_json: bool, human) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        human(data)


def cmd_groups(home: Path, reg: Registry, as_json: bool) -> int:
    skills = [s for _, s in reg.routes]
    counts: dict[str, int] = {}
    for s in skills:
        if s.get("group"):
            counts[s["group"]] = counts.get(s["group"], 0) + 1
    groups = [{"name": g, "categories": list(cats or []), "skills": counts.get(g, 0)}
              for g, cats in (reg.meta.get("category_groups") or {}).items()]
    data = {"home": str(home), "mode": reg.mode, "groups": groups,
            "ungrouped": sum(1 for s in skills if not s.get("group")), "total": len(skills)}

    def human(d):
        print(f"home: {d['home']} ({d['mode']})")
        for g in d["groups"]:
            print(f"{g['name']}: {g['skills']} skills ({', '.join(g['categories'])})")
        print(f"(그룹 없음): {d['ungrouped']}")
        print(f"total: {d['total']} skills")

    emit(data, as_json, human)
    return 0


def joined(values) -> str:
    """키워드를 대조할 값들을 소문자 한 덩어리로 잇는다. 없는 값은 빈 문자열로 본다."""
    return "\n".join(str(v or "") for v in values).lower()


def cmd_search(home: Path, reg: Registry, args) -> int:
    known = list(reg.meta.get("category_groups") or {})
    groups = list(dict.fromkeys(args.group or []))
    bad = [g for g in groups if g not in known]
    if bad:
        print(f"error: 없는 그룹 이름: {', '.join(bad)}", file=sys.stderr)
        print(f"쓸 수 있는 그룹: {', '.join(known)}", file=sys.stderr)
        return 2
    keywords = list(dict.fromkeys(k.lower() for k in args.keyword or []))
    # contracts.md 규칙: 그룹으로 좁혀도 성격이 섞인 general 그룹은 후보에 함께 넣는다.
    allowed = set(groups) | {"general"}

    details = {id_key(str(sk.get("id"))): sk for _, src in reg.sources for sk in src.get("skills") or []}

    # contracts.md 규칙: 그룹과 키워드를 함께 주면 그룹 밖(general 제외)에서 키워드가 걸린 스킬도 따로 모은다.
    ranked, outside = [], []
    for order, (registry, s) in enumerate(reg.routes):
        out = bool(groups) and s.get("group") not in allowed
        if out and not keywords:
            continue
        subs = [{"name": c.get("name", ""), "summary": c.get("summary", "")} for c in s.get("subcommands") or []]
        detail = details.get(id_key(str(s.get("id"))), {})
        # routes.yaml에 없는 하위 명령은 폐기된 것이므로 그 설명에서는 찾지 않는다.
        sub_details = {c.get("name"): c.get("description") for c in detail.get("subcommands") or []}
        places = [
            (ID_STRENGTH, joined([s.get("id")])),
            (LABEL_STRENGTH, joined([s.get("category"), s.get("summary"),
                                     *(v for c in subs for v in (c["name"], c["summary"]))])),
            (DETAIL_STRENGTH, joined([detail.get("description"), *(detail.get("keywords") or []),
                                      *(sub_details.get(c["name"]) for c in subs)])),
        ]
        strengths = [max((n for n, text in places if k in text), default=0) for k in keywords]
        score = sum(1 for n in strengths if n)
        if keywords and score == 0:
            continue
        for c in subs:
            text = joined([c["name"], c["summary"], sub_details.get(c["name"])])
            c["matched"] = any(k in text for k in keywords)
        entry = {"id": s.get("id"), "group": s.get("group"), "category": s.get("category"),
                 "invocation": s.get("invocation"), "priority": s.get("priority", 0),
                 "summary": s.get("summary", ""), "score": score,
                 "mentions_keys": list(s.get("mentions_keys") or []), "subcommands": subs,
                 "registry": registry}
        (outside if out else ranked).append((order, sum(strengths), entry))
    if keywords:
        for lst in (ranked, outside):
            lst.sort(key=lambda p: (-p[2]["score"], -p[1], -p[2]["priority"], p[0]))
    shown = [e for _, _, e in ranked[:args.limit]]
    data = {"home": str(home), "mode": reg.mode, "query": {"groups": groups, "keywords": keywords, "limit": args.limit},
            "matched": len(ranked), "shown": len(shown), "skills": shown,
            "outside_matched": len(outside), "outside": [e for _, _, e in outside[:OUTSIDE_LIMIT]]}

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


def matches(reg: Registry, query: str) -> list[tuple[str, dict, dict]]:
    """전체 id가 query인 스킬을, 없으면 이름이 query인 스킬을 모두 (registry, source, 스킬)로 돌려준다."""
    key = id_key(query)
    entries = [(registry, src, sk) for registry, src in reg.sources for sk in src.get("skills") or []]
    return ([e for e in entries if id_key(str(e[2].get("id"))) == key]
            or [e for e in entries if id_key(str(e[2].get("name"))) == key])


def cmd_show(home: Path, full: Registry, args) -> int:
    """full은 끈 스킬이 든 목록이다. --include-disabled가 없으면 끈 스킬을 뺀 목록에서 찾는다."""
    # 두 목록의 path 모두 데이터 폴더 기준이다. clone이 아직 없어도 경로는 알린다.
    routable = {id_key(str(s.get("id"))): {c.get("name") for c in s.get("subcommands") or []}
                for _, s in full.routes}
    reg = full if args.include_disabled else drop_disabled(full)

    def abs_or_none(rel):
        return str(home / rel) if rel else None

    skills, not_found, seen = [], [], set()
    for q in args.names:
        hits = matches(reg, q)
        if len(hits) != 1:
            miss = {"query": q, "candidates": sorted(sk["id"] for _, _, sk in hits)}
            if not hits and len(matches(full, q)) == 1:
                miss["disabled"] = True
            not_found.append(miss)
            continue
        registry, src, sk = hits[0]
        key = id_key(str(sk.get("id")))
        if key in seen:
            continue
        seen.add(key)
        skill_dir = home / sk.get("path", "")
        skill_md = skill_dir / "SKILL.md"
        names = routable.get(key, set())
        skills.append({
            "id": sk.get("id"), "name": sk.get("name"), "source": src.get("id"), "commit": src.get("commit"),
            "category": sk.get("category"), "group": sk.get("group"), "invocation": sk.get("invocation"),
            "priority": sk.get("priority", 0), "description": sk.get("description", ""),
            "short_description": sk.get("short_description"), "default_prompt": sk.get("default_prompt"),
            "argument_hint": sk.get("argument_hint"), "mentions_keys": list(sk.get("mentions_keys") or []),
            "see_also": [i for i in sk.get("see_also") or [] if id_key(str(i)) not in full.disabled],
            "subcommands": [{"name": c.get("name"), "description": c.get("description", ""),
                             "routable": c.get("name") in names} for c in sk.get("subcommands") or []],
            "skill_dir": str(skill_dir), "skill_md": str(skill_md), "skill_md_exists": skill_md.is_file(),
            "preview": abs_or_none(sk.get("preview")), "demo_prompt": abs_or_none(sk.get("demo_prompt")),
            "registry": registry,
        })
    data = {"home": str(home), "mode": full.mode, "skills": skills, "not_found": not_found}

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
            if s["see_also"]:
                print(f"see_also: {', '.join(s['see_also'])}")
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
            elif n.get("disabled"):
                print(f"[찾지 못함] {n['query']}: 사용자 설정에서 꺼진 스킬입니다. --include-disabled 를 주면 조회합니다")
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
    p = sub.add_parser("search", parents=[common], help="routes.yaml과 index.yaml에서 후보 검색")
    p.add_argument("--group", action="append", help="그룹 이름. 여러 번 줄 수 있고 general 그룹이 함께 들어간다")
    p.add_argument("--keyword", action="append", help="대소문자를 무시한 부분 문자열. 여러 번 줄 수 있다")
    p.add_argument("--limit", type=positive, default=DEFAULT_LIMIT, help=f"최대 표시 건수 (기본 {DEFAULT_LIMIT})")
    p = sub.add_parser("show", parents=[common], help="index.yaml에서 상세 조회")
    p.add_argument("names", nargs="+", metavar="ID_OR_NAME", help="전체 id(대소문자 무시) 또는 유일한 스킬 이름")
    p.add_argument("--include-disabled", action="store_true", help="overrides.yaml로 끈 스킬도 조회한다")
    args = ap.parse_args()

    home = resolve_home(args.home)
    # show는 찾지 못한 스킬이 꺼진 것인지 가려야 하므로 끈 스킬도 읽는다.
    reg = load(home, include_disabled=args.cmd == "show")
    if args.cmd == "groups":
        return cmd_groups(home, reg, args.json)
    if args.cmd == "search":
        return cmd_search(home, reg, args)
    return cmd_show(home, reg, args)


if __name__ == "__main__":
    sys.exit(main())
