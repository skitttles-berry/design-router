# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더 meta.yaml의 sources를 clone/최신화하고 index.yaml과 routes.yaml을 다시 생성한다.

사용법:
    uv run sync.py                          # fetch 후 인덱싱
    uv run sync.py --offline                # fetch 없이 인덱싱만 (meta.yaml 수정 후 확인용)
    uv run sync.py --home <데이터 폴더>      # 데이터 폴더 지정
    uv run sync.py --source <owner>/<repo>  # 지정한 source만 fetch하고 나머지는 기존 clone으로 인덱싱 (여러 번 가능)
    uv run sync.py --keep-going             # 기존 clone의 fetch가 실패하면 그 clone으로 계속 (종료 코드 4)
    uv run sync.py --report [--offline] [--against <index.yaml>] [--baseline <앞선 보고 JSON>]
                                            # 인덱싱 뒤 최신화 판정 자료를 JSON으로

데이터 폴더는 --home, 환경 변수 DESIGN_ROUTER_HOME, ~/.design-router 순서로 정하며 링크를 따라간다.

meta.yaml은 사람이나 managing-design-skills 스킬이 편집하며 이 스크립트는 읽기만 한다.
index.yaml은 이 스크립트만 기록한다(source별 commit, priority, skills).
routes.yaml은 라우터가 먼저 읽는 축약 인덱스이며 역시 이 스크립트만 기록한다.
"""

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import (  # noqa: E402
    DIST_DIR, INDEX_VERSION, ROUTES_VERSION, git, git_error, id_key, is_file_in, is_unknown_clone, is_usable_name,
    load_yaml, locked_home, parse_frontmatter, parse_yaml, read_generated, read_yaml, resolve_home, same_address,
    select_skill_files, warn as write_warning, write_generated_pair,
)
from meta_rules import meta_problem  # noqa: E402

HEADER = """\
# 생성 파일: design-router 플러그인의 sync.py 가 meta.yaml 을 읽어 기록한다. 직접 고치지 않는다.
# - sources[].commit 은 인덱싱한 clone 의 HEAD 다.
# - skills[].path 는 데이터 폴더 기준 스킬 디렉토리, skills[].id 는 <source.id>/<name> 이다.
# - skills[].category 는 meta.yaml 의 분야, invocation 은 auto(자동 호출 가능) 또는 manual(이름 지정 시만) 이다.
# - skills[].group 은 meta.yaml category_groups 가 여러 분야를 묶은 공통 그룹이다.
# - 값이 없는 선택 필드는 키를 생략한다. mentions_keys 는 스킬 파일에 언급된 API 키로, 필수 조건이 아닌 참고 정보다.
"""
ROUTES_HEADER = """\
# 생성 파일: design-router 플러그인의 sync.py 가 index.yaml 과 함께 기록한다. 직접 고치지 않는다.
# 라우터가 먼저 읽는 축약 인덱스다. 후보를 좁힌 뒤 상세 정보는 index.yaml 에서 id 로 찾는다.
# - group 은 저장소마다 다른 분야(category)를 묶은 공통 그룹이며, 후보를 좁힐 때 쓴다.
# - summary 는 short_description 또는 description 첫 문장이며 200자를 넘으면 자른다.
# - invocation: manual 스킬은 사용자가 이름을 지정할 때만 고른다. priority 는 클수록 우선하는 동점 판정 값이다.
# - mentions_keys 는 참고 정보이므로 후보 제외에 쓰지 않는다. subcommands 에서 deprecated 명령은 뺐다.
# - 값이 없는 category, group, mentions_keys, subcommands 는 키를 생략한다.
"""
SUMMARY_MAX = 200
KEY_RE = re.compile(r"\b[A-Z][A-Z0-9_]*_API_KEY\b")
KEY_EXTS = {".md", ".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".yaml", ".yml", ".json", ".toml"}
# 추천 관계의 세 경우: 백틱으로 감싼 토큰, 동사 바로 뒤의 토큰, 하이픈이 든 독립 토큰.
SEE_ALSO_RES = (
    re.compile(r"`([A-Za-z0-9._-]+)`"),
    re.compile(r"\b(?:use|see|run|invoke|try|prefer)\s+(?:the\s+)?([A-Za-z0-9._-]+)", re.IGNORECASE),
    re.compile(r"(?<![A-Za-z0-9_-])([A-Za-z0-9._-]*-[A-Za-z0-9._-]*)(?![A-Za-z0-9_-])"),
)


class SyncError(Exception):
    """main()이 stderr의 error: 한 줄과 종료 코드 1로 바꾸는 실패."""


class GitFailure(SyncError):
    """git 명령 하나의 실패. detail은 git 오류 원문의 핵심 줄이다."""

    def __init__(self, src: dict, op: str, dest: Path, detail: str):
        super().__init__(f"{src['id']}: git {op} 실패 ({dest}): {detail}")
        self.detail = detail


def warn(message: str) -> None:
    write_warning(f"warn: {message}")


# clone의 .git이 손상되었을 때 git이 상위 폴더의 저장소(데이터 폴더나 배포 저장소)를 찾아 그쪽을 바꾸지 않게 한다.
CLONE_GIT = "--git-dir=.git"


def run_git(home: Path, src: dict, op: str, *args: str) -> str:
    """clone 경로에서 git을 실행한다. 실패는 삼키지 않고 git 오류 원문의 핵심 줄을 담은 GitFailure로 올린다."""
    dest = home / src["id"]
    try:
        return git(op, *args) if op == "clone" else git(CLONE_GIT, op, *args, cwd=dest)
    except subprocess.CalledProcessError as e:
        raise GitFailure(src, op, dest, git_error(e)) from None
    except OSError as e:
        # git이 설치되지 않았거나 실행할 수 없을 때도 traceback 대신 한 줄로 알린다.
        raise GitFailure(src, op, dest, str(e)) from None


def clone_origin(home: Path, src: dict) -> str:
    """clone의 설정에 적힌 origin 주소를 돌려준다. 없으면 빈 문자열이고, 여럿이면 쉼표로 이어 어느 주소와도 다르게 한다."""
    try:
        # remote get-url은 사용자의 insteadOf 설정으로 바꾼 주소를 돌려주므로 설정 값을 그대로 읽는다.
        return ", ".join(git(CLONE_GIT, "config", "--get-all", "remote.origin.url", cwd=home / src["id"]).splitlines())
    except (subprocess.CalledProcessError, OSError):
        return ""


def fetch(home: Path, src: dict, keep_going: bool) -> bool:
    """source를 clone하거나 최신화한다. keep_going이면 기존 clone의 fetch 실패를 경고로 알리고 거짓을 돌려준다."""
    dest = home / src["id"]
    branch = src.get("branch") or "main"
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        # "--"가 없으면 git이 -로 시작하는 url과 branch를 옵션(--upload-pack 등)으로 읽어 명령을 실행할 수 있다.
        run_git(home, src, "clone", "--depth", "1", "--branch", branch, "--", src["url"], str(dest))
        return True
    if not same_address(clone_origin(home, src), src["url"]):
        run_git(home, src, "config", "--replace-all", "remote.origin.url", src["url"])
    try:
        run_git(home, src, "fetch", "--depth", "1", "--", "origin", branch)
    except GitFailure as e:
        if not keep_going:
            raise
        warn(f"{src['id']}: git fetch 실패, 기존 clone 으로 계속 ({dest}): {e.detail}")
        return False
    # clone은 upstream 미러이므로 로컬 변경을 보존하지 않는다(force push에도 대응).
    run_git(home, src, "reset", "--hard", "FETCH_HEAD")
    return True


def check_clone(home: Path, src: dict) -> None:
    """내려받지 않는 source의 clone이 있는지, 주소가 meta.yaml과 같은지 확인한다."""
    dest = home / src["id"]
    if not dest.is_dir():
        raise SyncError(f"{src['id']}: clone 없음 ({dest}), --offline 없이 실행하면 내려받음")
    origin = clone_origin(home, src)
    if origin and not same_address(origin, src["url"]):
        warn(f"{src['id']}: clone 의 origin 이 meta.yaml 의 url 과 다름 ({origin}), "
             "이 source 를 내려받는 실행에서 새 주소로 바꿈")


def read_skill_md(home: Path, f: Path) -> str:
    try:
        return f.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        warn(f"{f.relative_to(home)}: UTF-8 이 아닌 바이트가 있어 대체 문자로 읽음")
        return f.read_text(encoding="utf-8", errors="replace")


def skill_name(home: Path, f: Path, fm: dict) -> str:
    """frontmatter의 name을 돌려준다. 없거나 id에 쓸 수 없는 값이면 스킬 폴더 이름이다."""
    if not fm.get("name"):
        return f.parent.name
    name = str(fm["name"])
    if is_usable_name(name):
        return name
    # 제어 문자가 든 값은 경고가 한 줄로 남도록 repr로 적는다.
    warn(f"{f.relative_to(home)}: name {name if name.isprintable() else repr(name)} 을 쓸 수 없어 폴더 이름 사용")
    return f.parent.name


def openai_meta(clone: Path, skill_dir: Path) -> tuple[dict, dict]:
    path = skill_dir / "agents" / "openai.yaml"
    data = is_file_in(path, clone) and load_yaml(path) or {}
    iface, policy = data.get("interface"), data.get("policy")
    return (iface if isinstance(iface, dict) else {}), (policy if isinstance(policy, dict) else {})


def invocation(fm: dict, policy: dict) -> str:
    # fallback 파서는 값을 문자열로 돌려주므로 truthy 대신 문자열로 비교한다.
    if str(fm.get("disable-model-invocation")).lower() == "true":
        return "manual"
    if str(policy.get("allow_implicit_invocation")).lower() == "false":
        return "manual"
    return "auto"


def category(src: dict, rel_dir: str) -> str | None:
    i = src.get("category_from_path")
    if i is not None:
        parts = rel_dir.split("/")
        return parts[i] if i < len(parts) else None
    return src.get("category")


def manifest_keywords(path: Path, root: Path) -> list[str] | None:
    """매니페스트의 keywords를 정규화해 돌려준다. 읽을 수 없거나, 실제 경로가 root 밖이거나, 문자열이 든 목록이 아니면 None이다."""
    try:
        real = path.resolve()
        data = json.loads(real.read_text(encoding="utf-8", errors="replace")) if real.is_relative_to(root) else None
    except (OSError, ValueError, RuntimeError):  # RuntimeError: 순환 링크, 지나치게 깊은 JSON
        return None
    values = data.get("keywords") if isinstance(data, dict) else None
    texts = [v for v in values if isinstance(v, str)] if isinstance(values, list) else []
    if not texts:
        return None
    found: dict[str, str] = {}
    for text in (" ".join(t.split()) for t in texts):
        if text:
            found.setdefault(text.lower(), text)
    return list(found.values())


def keywords(clone: Path, skill_dir: Path) -> list[str]:
    """스킬 폴더에서 clone 루트까지 올라가며 유효한 keywords를 가진 가장 가까운 매니페스트의 값을 돌려준다."""
    root = clone.resolve()
    for folder in (skill_dir, *skill_dir.parents):
        for tool in (".claude-plugin", ".codex-plugin"):
            found = manifest_keywords(folder / tool / "plugin.json", root)
            if found is not None:
                return found
        if folder == clone:
            break
    return []


def subcommands(text: str) -> list[dict]:
    cmds, header = [], None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        lowered = [c.lower() for c in cells]
        if lowered[0] == "command" and "description" in lowered:
            header = cells
            continue
        if header is None or set(line) <= set("|-: "):
            continue
        name = cells[0].replace("`", "").split()
        if len(cells) < len(header) or not name:
            continue
        cmds.append({"name": name[0], "description": cells[[h.lower() for h in header].index("description")]})
    return cmds


def mentions_keys(clone: Path, skill_dir: Path) -> list[str]:
    keys = set()
    for dirpath, dirnames, filenames in os.walk(skill_dir):
        # 자체 SKILL.md를 가진 하위 디렉토리는 별도 스킬로 인덱싱되므로 건너뛴다.
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in ("node_modules", "test", "tests") and not (Path(dirpath, d) / "SKILL.md").exists()
        )
        for name in sorted(filenames):
            f = Path(dirpath, name)
            if f.suffix in KEY_EXTS and is_file_in(f, clone):
                keys.update(KEY_RE.findall(f.read_text(encoding="utf-8", errors="replace")))
    return sorted(keys)


def see_also(desc: str, name: str, ids: dict[str, str]) -> list[str]:
    """desc가 가리키는 스킬의 id를 처음 나온 순서대로 중복 없이 돌려준다. ids는 한 source의 소문자 name별 id다."""
    found = sorted((m.start(1), m.group(1).rstrip(".").lower()) for rx in SEE_ALSO_RES for m in rx.finditer(desc))
    return list(dict.fromkeys(ids[n] for _, n in found if n in ids and n != name.lower()))


def truncate(text: str) -> str:
    return text if len(text) <= SUMMARY_MAX else text[: SUMMARY_MAX - 1] + "…"


def summarize(text: str) -> str:
    m = re.search(r"[.!?](\s|$)", text)
    return truncate(text[: m.start() + 1] if m else text)


def optional(value) -> str | None:
    return str(value) if value not in (None, "") else None


def demo_file(home: Path, clone: Path, skill_dir: Path, name: str) -> str | None:
    # MengTo 일부 스킬은 demo/ 대신 스킬 디렉토리 바로 아래에 미리보기 파일을 둔다.
    for p in (skill_dir / "demo" / name, skill_dir / name):
        if is_file_in(p, clone):
            return str(p.relative_to(home))
    return None


def group_map(meta: dict) -> dict[str, str]:
    groups: dict[str, str] = {}
    for group, cats in (meta.get("category_groups") or {}).items():
        for cat in cats:
            if cat in groups:
                warn(f"분야 {cat} 가 여러 그룹에 있음 ({groups[cat]}, {group})")
                continue
            groups[cat] = group
    return groups


def skill_entry(home: Path, src: dict, f: Path, groups: dict[str, str]) -> dict:
    clone = home / src["id"]
    text = read_skill_md(home, f)
    fm = parse_frontmatter(text)
    name = skill_name(home, f, fm)
    desc = " ".join(str(fm.get("description") or "").split())
    if not desc:
        warn(f"{f.relative_to(home)}: description 없음")
    cat = category(src, str(f.parent.relative_to(clone)))
    if not cat:
        warn(f"{f.relative_to(home)}: 분야 없음")
    iface, policy = openai_meta(clone, f.parent)
    return {
        "id": f"{src['id']}/{name}",
        "name": name,
        "path": str(f.parent.relative_to(home)),
        "category": optional(cat),
        "group": groups.get(cat),
        "invocation": invocation(fm, policy),
        "description": desc,
        "short_description": optional(iface.get("short_description")),
        "default_prompt": optional(iface.get("default_prompt")),
        "argument_hint": optional(fm.get("argument-hint")),
        "keywords": keywords(clone, f.parent),
        "subcommands": subcommands(text),
        "mentions_keys": mentions_keys(clone, f.parent),
        "see_also": [],  # source의 스킬 이름을 모두 알아야 하므로 index()가 채운다.
        "preview": demo_file(home, clone, f.parent, "preview.jpg"),
        "demo_prompt": demo_file(home, clone, f.parent, "PROMPT.md"),
    }


def index(home: Path, src: dict, groups: dict[str, str]) -> list[dict]:
    files, problems = select_skill_files(home / src["id"], src["include"], src.get("exclude") or [])
    for problem in problems:
        warn(f"{src['id']}: {problem}")
    skills = [skill_entry(home, src, f, groups) for f in files]
    ids: dict[str, str] = {}
    for s in skills:
        ids.setdefault(s["name"].lower(), s["id"])  # 같은 name이 여럿이면 먼저 나온 스킬을 가리킨다.
    for s in skills:
        s["see_also"] = see_also(s["description"], s["name"], ids)
    return [{k: v for k, v in s.items() if v not in (None, [])} for s in skills]


def route(skill: dict, priority: int) -> dict:
    r = {
        "id": skill["id"],
        "category": skill.get("category"),
        "group": skill.get("group"),
        "summary": truncate(skill["short_description"]) if "short_description" in skill else summarize(skill["description"]),
        "invocation": skill["invocation"],
        "priority": priority,
        "mentions_keys": skill.get("mentions_keys"),
        # 폐기된 별칭으로 라우팅하지 않도록 routes에서만 뺀다(원문은 index.yaml에 남는다).
        "subcommands": [
            {"name": c["name"], "summary": truncate(c["description"])}
            for c in skill.get("subcommands", [])
            if "deprecated" not in c["description"].lower()
        ],
    }
    return {k: v for k, v in r.items() if v not in (None, [])}


def render(header: str, data: dict) -> str:
    return header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000)


def distributed_meta(home: Path) -> dict | None:
    """사용자 모드에서 배포 사본의 meta.yaml을 읽는다. 작성자 모드이거나 읽을 수 없으면 None이다."""
    with locked_home(home) as mode:
        return load_yaml(home / DIST_DIR / "meta.yaml") if mode == "user" else None


def index_sources(home: Path, meta: dict, targets: set[str], keep_going: bool) -> tuple[list[dict], list[dict], int, list[str]]:
    """source마다 clone을 맞추고 인덱싱해 (index 항목, routes 항목, 고유 스킬 id 수, 최신화하지 못한 id)를 돌려준다.

    targets(id_key로 맞춘 source id)에 있는 source만 내려받는다.
    """
    seen: dict[str, str] = {}
    names: dict[str, str] = {}
    groups = group_map(meta)
    ungrouped: set[str] = set()
    sources, routes, failed = [], [], []
    for src in meta.get("sources") or []:
        if id_key(src["id"]) not in targets:
            check_clone(home, src)
        elif not fetch(home, src, keep_going):
            failed.append(src["id"])
        commit = run_git(home, src, "rev-parse", "HEAD")
        priority = src.get("priority") or 0
        skills = index(home, src, groups)
        for s in skills:
            if "category" in s and "group" not in s:
                ungrouped.add(s["category"])
            key = id_key(s["id"])
            if key in seen:
                warn(f"스킬 id 중복 {s['id']} ({seen[key]}, {s['path']})")
            seen[key] = s["path"]
            if names.setdefault(s["name"], src["id"]) != src["id"]:
                warn(f"스킬 이름 중복 {s['name']} ({names[s['name']]}, {src['id']})")
            routes.append(route(s, priority))
        sources.append({"id": src["id"], "commit": commit, "priority": priority, "skills": skills})
        print(f"{src['id']}: {len(skills)} skills @ {commit[:7]}")

    for cat in sorted(ungrouped):
        warn(f"분야 {cat} 가 category_groups 에 없음")
    return sources, routes, len(seen), failed


def warn_group_mismatch(meta: dict, dist: dict | None) -> None:
    if dist is not None and (meta.get("category_groups") or {}) != (dist.get("category_groups") or {}):
        warn("사용자 목록의 category_groups 가 배포 사본과 다름, 검색은 배포 사본의 그룹을 쓰고 "
             "다음 배포 사본 갱신 때 덮어씀")


def warn_unknown_clones(home: Path, meta: dict, dist: dict | None) -> None:
    # GitHub의 owner/repo는 대소문자를 구분하지 않으므로 소문자로 비교한다.
    known = {id_key(s["id"]) for s in meta.get("sources") or []}
    # 사용자 모드에서 배포 사본의 source clone은 필요 시 내려받으므로 미등록 clone이 아니다.
    listed = (dist or {}).get("sources")
    known |= {id_key(s["id"]) for s in (listed if isinstance(listed, list) else [])
              if isinstance(s, dict) and isinstance(s.get("id"), str)}
    for d in sorted(home.glob("*/*/")):
        if is_unknown_clone(d, known):
            warn(f"meta.yaml 에 없는 clone {d.relative_to(home)}")


def load_meta(home: Path) -> dict:
    """데이터 폴더 meta.yaml을 읽고, 내려받거나 쓰기 전에 전체 형식을 확인한다."""
    path = home / "meta.yaml"
    try:
        meta = read_yaml(path)
    except OSError as e:
        raise SyncError(f"meta.yaml 을 읽을 수 없음 ({path}): {e.strerror or e}") from None
    except (ValueError, yaml.YAMLError) as e:
        raise SyncError(f"meta.yaml 을 읽을 수 없음 ({path}): {' '.join(str(e).split())}") from None
    problem = meta_problem(meta, path)
    if problem:
        raise SyncError(problem)
    return meta


def download_targets(home: Path, meta: dict, offline: bool, named: list[str] | None) -> set[str]:
    """내려받을 source의 id를 id_key 표기로 돌려준다. named(--source)가 없으면 모든 source다."""
    known = {id_key(s["id"]) for s in meta.get("sources") or []}
    for sid in named or []:
        if id_key(sid) not in known:
            raise SyncError(f"--source {sid} 가 meta.yaml 에 없음 ({home / 'meta.yaml'})")
    if offline:
        return set()
    return {id_key(sid) for sid in named} if named else known


def outputs(sources: list[dict], routes: list[dict]) -> dict[str, str]:
    return {"index.yaml": render(HEADER, {"version": INDEX_VERSION, "sources": sources}),
            "routes.yaml": render(ROUTES_HEADER, {"version": ROUTES_VERSION, "skills": routes})}

def write_outputs(home: Path, texts: dict[str, str]) -> None:
    """두 생성 파일을 함께 기록하고, 쓰기 실패 시 기존 내용을 복구한다."""
    try:
        warning = write_generated_pair(home, texts)
    except OSError as e:
        raise SyncError(str(e)) from None
    if warning:
        warn(warning)


def index_pass(home: Path, meta: dict, targets: set[str], keep_going: bool) -> tuple[list[dict], list[dict], int, list[str]]:
    result = index_sources(home, meta, targets, keep_going)
    dist = distributed_meta(home)
    warn_group_mismatch(meta, dist)
    warn_unknown_clones(home, meta, dist)
    return result


def captured(home: Path, meta: dict, targets: set[str], keep_going: bool = False) -> tuple[tuple, str]:
    """index_pass의 stdout은 버리고 stderr는 모아 (결과, stderr 원문)으로 돌려준다."""
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        result = index_pass(home, meta, targets, keep_going)
    return result, err.getvalue()


def warn_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("warn:")]


def read_index(path: Path, home: Path | None = None, missing_ok: bool = False) -> dict:
    try:
        if home is not None and path.resolve() == (home / "index.yaml").resolve():
            text = read_generated(home, ("index.yaml",))["index.yaml"]
            if text is None:
                if missing_ok:
                    return {}
                raise FileNotFoundError(path)
        else:
            text = path.read_text(encoding="utf-8")
        data = parse_yaml(text)
    except (OSError, ValueError, yaml.YAMLError) as e:
        raise SyncError(f"비교할 인덱스를 읽을 수 없음 ({path}): {' '.join(str(e).split())}") from None
    if not isinstance(data, dict):
        raise SyncError(f"비교할 인덱스의 최상위가 매핑이 아님 ({path})")
    return data


def source_changes(old: dict, new_sources: list[dict]) -> list[dict]:
    """source마다 스킬 id 집합이나 커밋이 바뀐 것만 이전, 이후 값과 함께 돌려준다."""
    before = {s["id"]: s for s in old.get("sources") or [] if isinstance(s, dict) and s.get("id")}
    after = {s["id"]: s for s in new_sources}
    changes = []
    for sid in sorted(before.keys() | after.keys(), key=str.lower):
        a = {k["id"] for k in before.get(sid, {}).get("skills") or []}
        b = {k["id"] for k in after.get(sid, {}).get("skills") or []}
        ca = str(before.get(sid, {}).get("commit") or "") or None
        cb = str(after.get(sid, {}).get("commit") or "") or None
        if a == b and ca == cb:
            continue
        changes.append({
            "id": sid,
            "before": len(a) if sid in before else None,
            "after": len(b) if sid in after else None,
            "commit_before": ca,
            "commit_after": cb,
            "added": [{"id": k["id"], "category": k.get("category"), "group": k.get("group"),
                       "description": k.get("description")}
                      for k in sorted(after.get(sid, {}).get("skills") or [], key=lambda k: k["id"]) if k["id"] in b - a],
            "removed": sorted(a - b),
        })
    return changes


def read_baseline(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        lines = data["baseline_warnings"]
        if not isinstance(lines, list):
            raise ValueError("baseline_warnings 가 목록이 아님")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SyncError(f"앞선 보고를 읽을 수 없음 ({path}): {' '.join(str(e).split())}") from None
    return [str(line) for line in lines]


def report(home: Path, meta: dict, targets: set[str], keep_going: bool, against: Path | None,
           baseline: Path | None) -> dict:
    """인덱싱하고 두 생성 파일을 쓴 뒤, 최신화 판정에 쓰는 자료를 돌려준다.

    비교 기준은 against(없으면 실행 전의 index.yaml)다. 경고 기준선은 baseline으로 준 앞선 보고의 기준선이고,
    없으면 실행 전 상태를 내려받지 않고 인덱싱했을 때의 warn: 줄이다. 새 경고는 기준선에 없던 warn: 줄이다.
    결정성은 쓴 뒤 내려받지 않고 한 번 더 인덱싱해 두 생성 파일의 내용이 같은지로 본다.
    """
    old_path = against or home / "index.yaml"
    old = read_index(old_path, home, missing_ok=against is None)
    if baseline:
        base_lines = read_baseline(baseline)
    else:
        try:
            base_lines = warn_lines(captured(home, meta, set())[1])
        except SyncError:
            base_lines = []  # 새로 더한 source처럼 clone이 아직 없으면 기준선 없이 모든 경고를 새 경고로 본다.
    (sources, routes, total, failed), err = captured(home, meta, targets, keep_going)
    sys.stderr.write(err)
    texts = outputs(sources, routes)
    write_outputs(home, texts)
    try:
        (again_sources, again_routes, *_), _ = captured(home, meta, set())
        deterministic = outputs(again_sources, again_routes) == texts
    except SyncError:
        deterministic = False  # 생성 파일을 쓴 뒤이므로 오류로 끝내지 않고 결정성 실패로 알린다.
    base = set(base_lines)
    return {
        "total": total,
        "deterministic": deterministic,
        "new_warnings": sorted({line for line in warn_lines(err) if line not in base}),
        "baseline_warnings": sorted(base),
        "sources": source_changes(old, sources),
        "failed_sources": failed,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--home")
    parser.add_argument("--source", action="append")
    parser.add_argument("--keep-going", action="store_true")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--against")
    parser.add_argument("--baseline")
    args = parser.parse_args()
    if (args.against or args.baseline) and not args.report:
        parser.error("--against 와 --baseline 은 --report 와 함께 쓴다")
    if args.source and args.offline:
        parser.error("--source 는 --offline 과 함께 쓸 수 없다")
    home = resolve_home(args.home)
    try:
        meta = load_meta(home)
        targets = download_targets(home, meta, args.offline, args.source)
        if args.report:
            against, baseline = (Path(a).expanduser().resolve() if a else None for a in (args.against, args.baseline))
            data = report(home, meta, targets, args.keep_going, against, baseline)
            failed = data["failed_sources"]
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            sources, routes, total, failed = index_pass(home, meta, targets, args.keep_going)
            write_outputs(home, outputs(sources, routes))
            print(f"total: {total} skills")
    except SyncError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    if failed:
        sys.exit(4)  # 인덱스는 기록했지만 내려받지 못한 source가 있다(--keep-going).


if __name__ == "__main__":
    main()
