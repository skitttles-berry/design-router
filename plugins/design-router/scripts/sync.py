# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더 meta.yaml의 sources를 clone/최신화하고 index.yaml과 routes.yaml을 다시 생성한다.

사용법:
    uv run sync.py                          # fetch 후 인덱싱
    uv run sync.py --offline                # fetch 없이 인덱싱만 (meta.yaml 수정 후 확인용)
    uv run sync.py --home <데이터 폴더>      # 데이터 폴더 지정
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
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import INDEX_VERSION, ROUTES_VERSION, git, git_error, parse_frontmatter, resolve_home, select_skill_files  # noqa: E402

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
REQUIRED = ("id", "url", "include")


class SyncError(Exception):
    """main()이 stderr의 error: 한 줄과 종료 코드 1로 바꾸는 실패."""


def warn(message: str) -> None:
    print(f"warn: {message}", file=sys.stderr)


def run_git(home: Path, src: dict, op: str, *args: str) -> str:
    """clone 경로에서 git을 실행한다. 실패는 삼키지 않고 git 오류 원문의 핵심 줄을 담은 SyncError로 올린다."""
    dest = home / src["id"]
    try:
        return git(op, *args, cwd=None if op == "clone" else dest)
    except subprocess.CalledProcessError as e:
        raise SyncError(f"{src['id']}: git {op} 실패 ({dest}): {git_error(e)}") from None
    except OSError as e:
        # git이 설치되지 않았거나 실행할 수 없을 때도 traceback 대신 한 줄로 알린다.
        raise SyncError(f"{src['id']}: git {op} 실패 ({dest}): {e}") from None


def fetch(home: Path, src: dict) -> None:
    dest = home / src["id"]
    branch = src.get("branch", "main")
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        run_git(home, src, "clone", "--depth", "1", "--branch", branch, src["url"], str(dest))
        return
    # clone은 upstream 미러이므로 로컬 변경을 보존하지 않는다(force push에도 대응).
    run_git(home, src, "fetch", "--depth", "1", "origin", branch)
    run_git(home, src, "reset", "--hard", "FETCH_HEAD")


def openai_meta(skill_dir: Path) -> tuple[dict, dict]:
    try:
        data = yaml.safe_load((skill_dir / "agents" / "openai.yaml").read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        return {}, {}
    if not isinstance(data, dict):
        return {}, {}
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
    if "category_from_path" in src:
        parts, i = rel_dir.split("/"), src["category_from_path"]
        return parts[i] if 0 <= i < len(parts) else None
    return src.get("category")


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


def mentions_keys(skill_dir: Path) -> list[str]:
    keys = set()
    for dirpath, dirnames, filenames in os.walk(skill_dir):
        # 자체 SKILL.md를 가진 하위 디렉토리는 별도 스킬로 인덱싱되므로 건너뛴다.
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in ("node_modules", "test", "tests") and not (Path(dirpath, d) / "SKILL.md").exists()
        )
        for name in sorted(filenames):
            f = Path(dirpath, name)
            if f.suffix in KEY_EXTS and f.is_file():
                keys.update(KEY_RE.findall(f.read_text(encoding="utf-8", errors="ignore")))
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


def demo_file(home: Path, skill_dir: Path, name: str) -> str | None:
    # MengTo 일부 스킬은 demo/ 대신 스킬 디렉토리 바로 아래에 미리보기 파일을 둔다.
    for p in (skill_dir / "demo" / name, skill_dir / name):
        if p.is_file():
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
    text = f.read_text(encoding="utf-8")
    fm = parse_frontmatter(text)
    name = str(fm.get("name") or f.parent.name)
    desc = " ".join(str(fm.get("description") or "").split())
    if not desc:
        warn(f"{f.relative_to(home)}: description 없음")
    cat = category(src, str(f.parent.relative_to(home / src["id"])))
    if not cat:
        warn(f"{f.relative_to(home)}: 분야 없음")
    iface, policy = openai_meta(f.parent)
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
        "subcommands": subcommands(text),
        "mentions_keys": mentions_keys(f.parent),
        "see_also": [],  # source의 스킬 이름을 모두 알아야 하므로 index()가 채운다.
        "preview": demo_file(home, f.parent, "preview.jpg"),
        "demo_prompt": demo_file(home, f.parent, "PROMPT.md"),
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


def distributed_ids(home: Path) -> set[str]:
    # 사용자 모드에서 배포 사본의 source clone은 필요 시 내려받으므로 미등록 clone이 아니다.
    path = home / ".distributed" / "meta.yaml"
    if not path.is_file():
        return set()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {s["id"].lower() for s in data.get("sources") or []}


def index_sources(home: Path, meta: dict, offline: bool) -> tuple[list[dict], list[dict], int]:
    """source마다 clone을 맞추고 인덱싱해 (index 항목, routes 항목, 고유 스킬 id 수)를 돌려준다."""
    seen: dict[str, str] = {}
    names: dict[str, str] = {}
    groups = group_map(meta)
    ungrouped: set[str] = set()
    sources, routes = [], []
    for src in meta.get("sources") or []:
        if not offline:
            fetch(home, src)
        elif not (home / src["id"]).is_dir():
            raise SyncError(f"{src['id']}: clone 없음 ({home / src['id']}), --offline 없이 실행하면 내려받음")
        commit = run_git(home, src, "rev-parse", "HEAD")
        priority = int(src.get("priority", 0))
        skills = index(home, src, groups)
        for s in skills:
            if "category" in s and "group" not in s:
                ungrouped.add(s["category"])
            key = s["id"].lower()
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
    return sources, routes, len(seen)


def warn_unknown_clones(home: Path, meta: dict) -> None:
    # GitHub의 owner/repo는 대소문자를 구분하지 않으므로 소문자로 비교한다.
    known = {s["id"].lower() for s in meta.get("sources") or []} | distributed_ids(home)
    for d in sorted(home.glob("*/*/")):
        # .git, .distributed 같은 점 폴더는 clone이 아니다.
        if d.parent.name.startswith(".") or d.name.startswith("."):
            continue
        if f"{d.parent.name}/{d.name}".lower() not in known:
            warn(f"meta.yaml 에 없는 clone {d.relative_to(home)}")


def load_meta(home: Path) -> dict:
    """데이터 폴더 meta.yaml을 읽고, 인덱싱 전에 sources 항목의 필수 필드를 확인한다."""
    path = home / "meta.yaml"
    try:
        meta = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise SyncError(f"meta.yaml 을 읽을 수 없음 ({path}): {e.strerror or e}") from None
    except (ValueError, yaml.YAMLError) as e:
        raise SyncError(f"meta.yaml 을 읽을 수 없음 ({path}): {' '.join(str(e).split())}") from None
    if not isinstance(meta, dict):
        raise SyncError(f"meta.yaml 의 최상위가 매핑이 아님 ({path})")
    sources = meta.get("sources") or []
    if not isinstance(sources, list):
        raise SyncError(f"meta.yaml 의 sources 가 목록이 아님 ({path})")
    for i, src in enumerate(sources, 1):
        if not isinstance(src, dict):
            raise SyncError(f"meta.yaml 의 sources {i}번째 항목이 매핑이 아님 ({path})")
        for field in REQUIRED:
            if src.get(field) is None:
                raise SyncError(f"meta.yaml 의 sources {i}번째 항목에 필수 필드 {field} 없음 ({path})")
    return meta


def outputs(sources: list[dict], routes: list[dict]) -> dict[str, str]:
    return {"index.yaml": render(HEADER, {"version": INDEX_VERSION, "sources": sources}),
            "routes.yaml": render(ROUTES_HEADER, {"version": ROUTES_VERSION, "skills": routes})}

def write_outputs(home: Path, texts: dict[str, str]) -> None:
    """두 생성 파일의 내용을 준비하고, 쓰기 실패 시 기존 내용을 복구한다."""
    temp = None
    keep_backup = False
    current = home
    try:
        temp = Path(tempfile.mkdtemp(prefix=".tmp-sync-", dir=home))
        entries, paths, inodes = [], set(), set()
        for name, text in texts.items():
            current = home / name
            try:
                target = current.resolve()
            except RuntimeError as e:
                raise OSError(str(e)) from e
            if target in paths:
                raise OSError(f"생성 파일이 같은 경로를 가리킴: {target}")
            paths.add(target)
            try:
                info = target.stat()
            except FileNotFoundError:
                info = None
            backup = None
            if info is not None:
                if not stat.S_ISREG(info.st_mode):
                    raise OSError(f"생성 파일이 일반 파일이 아님: {target}")
                inode = (info.st_dev, info.st_ino)
                if inode in inodes:
                    raise OSError(f"생성 파일이 같은 파일을 가리킴: {target}")
                inodes.add(inode)
                backup = temp / f"{name}.bak"
                shutil.copyfile(target, backup)
                fd = os.open(target, os.O_WRONLY)
                os.close(fd)
            staged = temp / name
            staged.write_text(text, encoding="utf-8")
            entries.append((target, staged, backup))
        attempted = []
        try:
            # shortcut: 강제 종료나 동시 실행의 쌍 일관성은 보장하지 않음, 잠금과 세대별 파일이 필요할 때 개선한다.
            for target, staged, backup in entries:
                current = target
                attempted.append((target, backup))
                shutil.copyfile(staged, target)
        except OSError as e:
            failures = []
            for target, backup in reversed(attempted):
                try:
                    if backup is None:
                        target.unlink(missing_ok=True)
                    else:
                        shutil.copyfile(backup, target)
                except OSError as restore_error:
                    failures.append(f"{target}: {' '.join(str(restore_error).split())}")
            message = f"인덱스 기록 실패 ({current}): {' '.join(str(e).split())}"
            if failures:
                keep_backup = True
                message += f"; 복구 실패 ({'; '.join(failures)}), 이전 파일 사본: {temp}"
            raise SyncError(message) from None
    except OSError as e:
        raise SyncError(f"인덱스 기록 준비 실패 ({current}): {' '.join(str(e).split())}") from None
    finally:
        if temp is not None and not keep_backup:
            try:
                shutil.rmtree(temp)
            except OSError as e:
                warn(f"임시 파일을 지우지 못함 ({temp}): {' '.join(str(e).split())}")


def index_pass(home: Path, meta: dict, offline: bool) -> tuple[list[dict], list[dict], int]:
    result = index_sources(home, meta, offline)
    warn_unknown_clones(home, meta)
    return result


def captured(home: Path, meta: dict, offline: bool) -> tuple[tuple, str]:
    """index_pass의 stdout은 버리고 stderr는 모아 (결과, stderr 원문)으로 돌려준다."""
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        result = index_pass(home, meta, offline)
    return result, err.getvalue()


def warn_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("warn:")]


def read_index(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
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


def report(home: Path, meta: dict, offline: bool, against: Path | None, baseline: Path | None) -> dict:
    """인덱싱하고 두 생성 파일을 쓴 뒤, 최신화 판정에 쓰는 자료를 돌려준다.

    비교 기준은 against(없으면 실행 전의 index.yaml)다. 경고 기준선은 baseline으로 준 앞선 보고의 기준선이고,
    없으면 실행 전 상태를 내려받지 않고 인덱싱했을 때의 warn: 줄이다. 새 경고는 기준선에 없던 warn: 줄이다.
    결정성은 쓴 뒤 내려받지 않고 한 번 더 인덱싱해 두 생성 파일의 내용이 같은지로 본다.
    """
    old_path = against or home / "index.yaml"
    old = read_index(old_path) if against or old_path.is_file() else {}
    if baseline:
        base_lines = read_baseline(baseline)
    else:
        try:
            base_lines = warn_lines(captured(home, meta, True)[1])
        except SyncError:
            base_lines = []  # 새로 더한 source처럼 clone이 아직 없으면 기준선 없이 모든 경고를 새 경고로 본다.
    (sources, routes, total), err = captured(home, meta, offline)
    sys.stderr.write(err)
    texts = outputs(sources, routes)
    write_outputs(home, texts)
    try:
        (again_sources, again_routes, _), _ = captured(home, meta, True)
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
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--home")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--against")
    parser.add_argument("--baseline")
    args = parser.parse_args()
    if (args.against or args.baseline) and not args.report:
        parser.error("--against 와 --baseline 은 --report 와 함께 쓴다")
    home = resolve_home(args.home)
    try:
        meta = load_meta(home)
        if args.report:
            against, baseline = (Path(a).expanduser().resolve() if a else None for a in (args.against, args.baseline))
            print(json.dumps(report(home, meta, args.offline, against, baseline), ensure_ascii=False, indent=2))
            return
        sources, routes, total = index_pass(home, meta, args.offline)
        write_outputs(home, outputs(sources, routes))
    except SyncError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"total: {total} skills")


if __name__ == "__main__":
    main()
