# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""데이터 폴더 meta.yaml의 sources를 clone/최신화하고 index.yaml과 routes.yaml을 다시 생성한다.

index.yaml에 기록된 커밋은 이미 받아들인 것으로 본다. 그와 다른 커밋은 어떤 실행이든 악성 신호를 검사한 뒤에만 작업 트리에
풀고 인덱싱한다. 정지 신호가 있으면 적용하지 않는다.

사용법:
    uv run sync.py                          # fetch, 검사 후 인덱싱
    uv run sync.py --offline                # fetch 없이 인덱싱만 (meta.yaml 수정 후 확인용)
    uv run sync.py --home <데이터 폴더>      # 데이터 폴더 지정
    uv run sync.py --source <owner>/<repo>  # 지정한 source만 fetch하고 나머지는 기존 clone으로 인덱싱 (여러 번 가능)
    uv run sync.py --keep-going             # 기존 clone의 fetch가 실패하면 그 clone으로 계속 (종료 코드 4)
    uv run sync.py --check [--source <id>]  # fetch와 검사만 하고 결과를 JSON으로 (새 커밋을 적용하지 않음)
    uv run sync.py --offline --accept <id>@<커밋>        # 앞서 받아 검토한 커밋을 적용 (여러 번 가능)
    uv run sync.py --offline --accept-stops <id>@<커밋>  # 정지 신호를 사용자가 승인한 커밋을 적용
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
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import yaml

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import (  # noqa: E402
    INDEX_VERSION, ROUTES_VERSION, CloneLoader, as_line, git, git_error, id_key, is_file_in, is_safe_clone_path,
    is_unknown_clone, is_usable_name, load_yaml, parse_frontmatter, parse_yaml, read_yaml, yaml_error_summary,
    NO_GIT_HOOKS, resolve_home, same_address, select_skill_files, unpack, warn as write_warning,
)
from data_folder_state import DIST_DIR, locked_home, read_generated, write_generated_pair  # noqa: E402
from meta_rules import meta_problem  # noqa: E402
from skill_scan import REVIEW, Scan, ScanError, has_commit, read_tree, scan_commit  # noqa: E402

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
COMMIT_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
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


class Rejected(SyncError):
    """새 커밋에 정지 신호가 있거나 검사를 끝내지 못해 적용하지 않음."""


class Accept(NamedTuple):
    """--accept, --accept-stops로 지정한 커밋. stops이면 사용자가 정지 신호를 승인한 것이다."""

    commit: str
    stops: bool


def warn(message: str) -> None:
    write_warning(f"warn: {message}")


# clone의 .git이 손상되었을 때 git이 상위 폴더의 저장소(데이터 폴더나 배포 저장소)를 찾아 그쪽을 바꾸지 않게 한다.
CLONE_GIT = "--git-dir=.git"


def run_git(home: Path, src: dict, op: str, *args: str) -> str:
    """clone 경로에서 git을 실행한다. 실패는 삼키지 않고 git 오류 원문의 핵심 줄을 담은 GitFailure로 올린다."""
    dest = home / src["id"]
    try:
        safe_options = (*NO_GIT_HOOKS, "-c", "core.fsmonitor=false")
        return git(*safe_options, op, *args) if op == "clone" else git(
            *safe_options, CLONE_GIT, f"--work-tree={dest.resolve()}", op, *args, cwd=dest
        )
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


def receive(home: Path, src: dict) -> str:
    """upstream의 커밋을 git 객체로만 받아 그 id를 돌려준다. 받은 내용은 작업 트리에 풀지 않는다."""
    dest = home / src["id"]
    branch = src.get("branch") or "main"
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        # "--"가 없으면 git이 -로 시작하는 url과 branch를 옵션(--upload-pack 등)으로 읽어 명령을 실행할 수 있다.
        run_git(home, src, "clone", "--depth", "1", "--no-checkout", "--branch", branch, "--", src["url"], str(dest))
        return run_git(home, src, "rev-parse", "HEAD")
    if not same_address(clone_origin(home, src), src["url"]):
        run_git(home, src, "config", "--replace-all", "remote.origin.url", src["url"])
    run_git(home, src, "fetch", "--depth", "1", "--", "origin", branch)
    # 검사한 커밋과 적용할 커밋이 같도록 이름(FETCH_HEAD)은 여기서 한 번만 읽고 이후에는 id를 쓴다.
    return run_git(home, src, "rev-parse", "--verify", "FETCH_HEAD^{commit}")


def unpack_source(home: Path, src: dict, commit: str) -> None:
    dest = home / src["id"]
    try:
        unpack(dest, commit)
    except subprocess.CalledProcessError as e:
        raise GitFailure(src, "reset", dest, git_error(e)) from None
    except OSError as e:
        raise GitFailure(src, "reset", dest, str(e)) from None


def restore_recorded(home: Path, src: dict, commit: str | None) -> str | None:
    """clone을 index.yaml에 기록된 커밋으로 맞추고 그 커밋을 돌려준다. 기록이 없거나 그 커밋을 받을 수 없으면 None이다.

    최신화가 어디에서 끝나더라도 clone이 이미 받아들인 상태에 있게 한다. 기록만 있고 clone이 없던 컴퓨터도 같은 상태가 된다.
    """
    if not commit:
        return None
    if not has_commit(home / src["id"], commit):
        try:
            run_git(home, src, "fetch", "--depth", "1", "--", "origin", commit)
        except GitFailure:
            return None
    unpack_source(home, src, commit)
    return commit


def apply_plan(home: Path, plan: list[tuple[dict, str]], recorded: dict[str, str]) -> None:
    """검사를 마친 커밋을 작업 트리에 푼다. 하나라도 실패하면 받아들인 상태로 모두 되돌린 뒤 그 실패를 올린다."""
    for i, (src, commit) in enumerate(plan):
        try:
            unpack_source(home, src, commit)
        except GitFailure:
            for done, new in plan[:i + 1]:
                old = recorded.get(id_key(done["id"]))
                if old and has_commit(home / done["id"], old):
                    try:
                        # 풀다가 만 파일도 새 커밋의 파일로 알아보고 지우게 한다.
                        run_git(home, done, "read-tree", new)
                        unpack_source(home, done, old)
                    except GitFailure:
                        pass  # 다음 실행이 작업 트리를 다시 맞춘다.
            raise


def examine(home: Path, src: dict, commit: str, base: str | None) -> Scan:
    """받아들인 커밋(base)과 다른 파일을 검사한다. base가 clone에 없으면 모든 파일을 검사한다."""
    dest = home / src["id"]
    try:
        return scan_commit(dest, commit, base if base and has_commit(dest, base) else None)
    except (ScanError, OSError) as e:
        raise Rejected(f"{src['id']}: 커밋 {commit} 의 악성 신호 검사를 끝내지 못해 적용하지 않음 ({dest}): {e}") from None


def require_no_stops(src: dict, scan: Scan) -> None:
    if scan.stops:
        listed = ", ".join(f"{f.rule} {f.path}" + (f":{f.line}" if f.line else "") for f in scan.stops[:5])
        more = f" 외 {len(scan.stops) - 5}건" if len(scan.stops) > 5 else ""
        raise Rejected(f"{src['id']}: 커밋 {scan.commit} 에 악성으로 의심되는 정지 신호 {len(scan.stops)}건이 있어 적용하지 않음: {listed}{more}")


def check_clone(home: Path, src: dict) -> None:
    """내려받지 않는 source의 clone이 있는지, 주소가 meta.yaml과 같은지 확인한다."""
    dest = home / src["id"]
    if not dest.is_dir():
        raise SyncError(f"{src['id']}: clone 없음 ({dest}), --offline 없이 실행하면 내려받음")
    origin = clone_origin(home, src)
    if origin and not same_address(origin, src["url"]):
        warn(f"{src['id']}: clone 의 origin 이 meta.yaml 의 url 과 다름, "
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
    name = as_line(fm["name"])
    if is_usable_name(name):
        return name
    warn(f"{f.relative_to(home)}: name 형식이 올바르지 않아 스킬 폴더 이름 사용")
    return f.parent.name


def committed_files(home: Path, src: dict) -> Callable[[Path], bool]:
    """실제 경로가 clone의 커밋에 있는 파일인지 보는 함수를 만든다.

    커밋에 없는 파일(직접 만든 파일, 중단된 적용이 남긴 파일, 서브모듈 안의 파일)은 검사하지 않았으므로 읽지 않는다.
    macOS는 이름의 대소문자와 유니코드 표기를 구분하지 않으므로 맞춘 이름으로 비교한다.
    """
    clone = (home / src["id"]).resolve()

    def folded(path: str) -> str:
        return unicodedata.normalize("NFC", path).lower()

    try:
        names = {folded(path) for path in read_tree(clone, "HEAD")}
    except ScanError as e:
        raise SyncError(f"{src['id']}: 커밋의 파일 목록을 읽을 수 없음 ({clone}): {e}") from None

    def committed(path: Path) -> bool:
        return is_file_in(path, clone) and folded(path.resolve().relative_to(clone).as_posix()) in names

    return committed


def openai_meta(skill_dir: Path, committed: Callable[[Path], bool]) -> tuple[dict, dict]:
    path = skill_dir / "agents" / "openai.yaml"
    data = committed(path) and load_yaml(path, CloneLoader) or {}
    iface, policy = data.get("interface"), data.get("policy")
    return (iface if isinstance(iface, dict) else {}), (policy if isinstance(policy, dict) else {})


def invocation(fm: dict, policy: dict) -> str:
    # fallback 파서는 값을 문자열로 돌려주므로 truthy 대신 문자열로 비교한다.
    if as_line(fm.get("disable-model-invocation")).lower() == "true":
        return "manual"
    if as_line(policy.get("allow_implicit_invocation")).lower() == "false":
        return "manual"
    return "auto"


def category(src: dict, rel_dir: str) -> str | None:
    i = src.get("category_from_path")
    if i is not None:
        parts = rel_dir.split("/")
        return parts[i] if i < len(parts) else None
    return src.get("category")


def manifest_keywords(path: Path, committed: Callable[[Path], bool]) -> list[str] | None:
    """매니페스트의 keywords를 정규화해 돌려준다. 커밋에 없거나, 읽을 수 없거나, 문자열이 든 목록이 아니면 None이다."""
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace")) if committed(path) else None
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


def keywords(clone: Path, skill_dir: Path, committed: Callable[[Path], bool]) -> list[str]:
    """스킬 폴더에서 clone 루트까지 올라가며 유효한 keywords를 가진 가장 가까운 매니페스트의 값을 돌려준다."""
    for folder in (skill_dir, *skill_dir.parents):
        for tool in (".claude-plugin", ".codex-plugin"):
            found = manifest_keywords(folder / tool / "plugin.json", committed)
            if found is not None:
                return found
        if folder == clone:
            break
    return []


def skill_keywords(src: dict, clone: Path, skill_file: Path, committed: Callable[[Path], bool]) -> list[str]:
    """매니페스트 키워드 뒤에 지정 스킬의 검색어를 겹치지 않게 더한다."""
    found = {value.lower(): value for value in keywords(clone, skill_file.parent, committed)}
    aliases = (src.get("search_aliases") or {}).get(skill_file.relative_to(clone).as_posix(), [])
    for raw in aliases:
        value = " ".join(raw.split())
        if value:
            found.setdefault(value.lower(), value)
    return list(found.values())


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


def mentions_keys(skill_dir: Path, committed: Callable[[Path], bool]) -> list[str]:
    keys = set()
    for dirpath, dirnames, filenames in os.walk(skill_dir):
        # 자체 SKILL.md를 가진 하위 디렉토리는 별도 스킬로 인덱싱되므로 건너뛴다.
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in ("node_modules", "test", "tests") and not committed(Path(dirpath, d) / "SKILL.md")
        )
        for name in sorted(filenames):
            f = Path(dirpath, name)
            if f.suffix in KEY_EXTS and committed(f):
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
    return as_line(value) if value not in (None, "") else None


def demo_file(home: Path, skill_dir: Path, name: str, committed: Callable[[Path], bool]) -> str | None:
    # MengTo 일부 스킬은 demo/ 대신 스킬 디렉토리 바로 아래에 미리보기 파일을 둔다.
    for p in (skill_dir / "demo" / name, skill_dir / name):
        if committed(p):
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


def skill_entry(home: Path, src: dict, f: Path, groups: dict[str, str], committed: Callable[[Path], bool]) -> dict:
    clone = home / src["id"]
    text = read_skill_md(home, f)
    fm = parse_frontmatter(text)
    name = skill_name(home, f, fm)
    desc = " ".join(as_line(fm.get("description") or "").split())
    if not desc:
        warn(f"{f.relative_to(home)}: description 없음")
    cat = category(src, str(f.parent.relative_to(clone)))
    if not cat:
        warn(f"{f.relative_to(home)}: 분야 없음")
    iface, policy = openai_meta(f.parent, committed)
    return {
        "id": f"{src['id']}/{name}",
        "name": name,
        "path": str(f.parent.relative_to(home)),
        "category": optional(cat),
        "group": groups.get(cat) if cat else None,
        "invocation": invocation(fm, policy),
        "description": desc,
        "short_description": optional(iface.get("short_description")),
        "default_prompt": optional(iface.get("default_prompt")),
        "argument_hint": optional(fm.get("argument-hint")),
        "keywords": skill_keywords(src, clone, f, committed),
        "subcommands": subcommands(text),
        "mentions_keys": mentions_keys(f.parent, committed),
        "see_also": [],  # source의 스킬 이름을 모두 알아야 하므로 index()가 채운다.
        "preview": demo_file(home, f.parent, "preview.jpg", committed),
        "demo_prompt": demo_file(home, f.parent, "PROMPT.md", committed),
    }


def well_formed(value):
    """UTF-8로 쓸 수 없는 문자열을 고친다. YAML과 JSON의 \\ud83c\\udfa8 표기는 짝을 맞추고, 짝이 없는 것은 대체 문자로 바꾼다."""
    if isinstance(value, str):
        return value.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if isinstance(value, list):
        return [well_formed(v) for v in value]
    return {k: well_formed(v) for k, v in value.items()} if isinstance(value, dict) else value


def index(home: Path, src: dict, groups: dict[str, str]) -> list[dict]:
    clone = home / src["id"]
    found, problems = select_skill_files(clone, src["include"], src.get("exclude") or [])
    committed = committed_files(home, src)
    files = [f for f in found if committed(f)]
    problems += [f"커밋에 없는 파일이라 건너뜀: {f.relative_to(clone)}" for f in found if f not in files]
    indexed_paths = {f.relative_to(clone).as_posix() for f in files}
    if any(path not in indexed_paths for path in (src.get("search_aliases") or {})):
        problems.append("search_aliases 경로가 인덱싱 대상에 없음")
    for problem in problems:
        warn(f"{src['id']}: {problem}")
    skills = [skill_entry(home, src, f, groups, committed) for f in files]
    ids: dict[str, str] = {}
    for s in skills:
        ids.setdefault(s["name"].lower(), s["id"])  # 같은 name이 여럿이면 먼저 나온 스킬을 가리킨다.
    for s in skills:
        s["see_also"] = see_also(s["description"], s["name"], ids)
    return [{k: well_formed(v) for k, v in s.items() if v not in (None, [])} for s in skills]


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


def prepare(home: Path, meta: dict, targets: set[str], keep_going: bool = False, accepts: dict[str, Accept] | None = None,
            trusted: dict[str, str] | None = None, check: bool = False,
            linked_source_root: Path | None = None) -> tuple[list[dict], list[str]]:
    """source마다 적용할 커밋을 정해 검사하고, 거부할 것이 없을 때만 작업 트리에 푼다.

    targets(id_key로 맞춘 source id)에 있는 source만 내려받는다. index.yaml에 기록된 커밋과 trusted의 커밋은 이미
    받아들인 것이므로 다시 검사하지 않는다. keep_going이면 새 커밋을 받지 못했거나 적용할 수 없는 source를 받아들인 상태로
    두고 이어 간다. check이면 새 커밋을 적용하지 않는다. (check의 검사 결과, 최신화하지 못한 id)를 돌려준다.
    """
    recorded = recorded_commits(home, home / "index.yaml")
    plan, scans, failed = [], [], []
    for src in meta.get("sources") or []:
        sid, key = src["id"], id_key(src["id"])
        dest = home / sid
        if not is_safe_clone_path(dest, home):
            linked = linked_source_root / sid if linked_source_root else None
            try:
                allowed_link = (linked is not None and linked_source_root is not None and dest.is_symlink()
                                and dest.resolve() == linked.resolve()
                                and is_safe_clone_path(linked, linked_source_root))
            except (OSError, RuntimeError):
                allowed_link = False
            if not allowed_link:
                raise SyncError(f"{sid}: clone 경로 또는 git 메타데이터가 안전하지 않아 사용하지 않음 ({dest})")
        base = recorded.get(key)
        accept = (accepts or {}).get(key)
        if key in targets:
            existing = (dest / ".git").exists()
            try:
                commit = receive(home, src)
            except GitFailure as e:
                if not (keep_going and existing):
                    raise
                warn(f"{sid}: git fetch 실패, 기존 clone 으로 계속 ({dest}): {e.detail}")
                failed.append(sid)
                commit = None
            base = restore_recorded(home, src, base)
            commit = commit or base or run_git(home, src, "rev-parse", "HEAD")
        elif check:
            continue
        else:
            check_clone(home, src)
            head = run_git(home, src, "rev-parse", "HEAD")
            commit = accept.commit if accept else head
            # 커밋만 되돌리고 파일은 남긴 경우 등 작업 트리가 HEAD와 다르면 다시 푼다. 검사한 것은 커밋의 내용이다.
            if commit == head == base and not run_git(home, src, "status", "--porcelain", "--untracked-files=no"):
                continue
            if not has_commit(dest, commit):
                raise SyncError(f"{sid}: 커밋 {commit} 이 clone 에 없음 ({dest}), --check 로 먼저 받아야 함")
        if commit not in (base, (trusted or {}).get(key)):
            try:
                scan = examine(home, src, commit, base)
                if check:
                    scans.append({"id": sid, **scan.as_dict()})
                elif not (accept and accept.stops):
                    require_no_stops(src, scan)
            except Rejected as e:
                # 내려받지 않는 source의 clone은 받아들인 상태로 맞춰 두지 않았으므로 이어 가면 막은 내용을 인덱싱한다.
                if not (keep_going and base and key in targets):
                    raise
                warn(f"{e}, 이전 상태로 계속")
                failed.append(sid)
                continue
            leads = sum(f.level == REVIEW for f in scan.findings)
            if leads and not accept and not check:
                warn(f"{sid}: 에이전트의 검토를 거치지 않은 커밋 {commit[:7]} 을 적용함, 검토 단서 {leads}건")
        if not check:
            plan.append((src, commit))
    apply_plan(home, plan, recorded)
    return scans, failed


def index_sources(home: Path, meta: dict) -> tuple[list[dict], list[dict], int]:
    """clone의 지금 내용을 인덱싱해 (index 항목, routes 항목, 고유 스킬 id 수)를 돌려준다. clone을 바꾸지 않는다."""
    seen: dict[str, str] = {}
    names: dict[str, str] = {}
    groups = group_map(meta)
    ungrouped: set[str] = set()
    sources, routes = [], []
    for src in meta.get("sources") or []:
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
    return sources, routes, len(seen)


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
        raise SyncError(f"meta.yaml 을 읽을 수 없음 ({path}): {yaml_error_summary(e)}") from None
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


def index_pass(home: Path, meta: dict) -> tuple[list[dict], list[dict], int]:
    result = index_sources(home, meta)
    dist = distributed_meta(home)
    warn_group_mismatch(meta, dist)
    warn_unknown_clones(home, meta, dist)
    return result


def captured(step, *args) -> tuple[tuple, str]:
    """step의 stdout은 버리고 stderr는 모아 (결과, stderr 원문)으로 돌려준다."""
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        result = step(*args)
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
    except OSError as e:
        raise SyncError(f"비교할 인덱스를 읽을 수 없음 ({path}): {type(e).__name__}: {e}") from None
    except (ValueError, yaml.YAMLError) as e:
        raise SyncError(f"비교할 인덱스를 읽을 수 없음 ({path}): {yaml_error_summary(e)}") from None
    if not isinstance(data, dict):
        raise SyncError(f"비교할 인덱스의 최상위가 매핑이 아님 ({path})")
    return data


def recorded_commits(home: Path, path: Path) -> dict[str, str]:
    """인덱스에 기록된 source별 커밋을 id_key 표기로 돌려준다. 이미 검사를 거쳐 받아들인 커밋이다.

    파일이 없거나 읽을 수 없으면 기록이 없는 것으로 보고 모두 검사하게 한다. 손상된 인덱스를 다시 만드는 실행을 막지 않는다.
    """
    try:
        sources = read_index(path, home, missing_ok=True).get("sources")
    except SyncError:
        return {}
    return {id_key(s["id"]): str(s.get("commit")) for s in (sources if isinstance(sources, list) else [])
            if isinstance(s, dict) and isinstance(s.get("id"), str) and COMMIT_RE.fullmatch(str(s.get("commit")))}


def parse_accepts(meta: dict, accept: list[str] | None, accept_stops: list[str] | None) -> dict[str, Accept]:
    known = {id_key(s["id"]) for s in meta.get("sources") or []}
    accepts = {}
    for option, values, stops in (("--accept", accept, False), ("--accept-stops", accept_stops, True)):
        for value in values or []:
            sid, _, commit = value.rpartition("@")
            if id_key(sid) not in known or not COMMIT_RE.fullmatch(commit):
                raise SyncError(f"{option} {value} 는 meta.yaml 에 있는 <id>@<커밋 id 전체> 가 아님")
            accepts[id_key(sid)] = Accept(commit, stops)
    return accepts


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


def index_current(home: Path, meta: dict) -> tuple[list[dict], list[dict], int]:
    for src in meta.get("sources") or []:
        check_clone(home, src)
    return index_pass(home, meta)


def report(home: Path, meta: dict, targets: set[str], keep_going: bool, accepts: dict[str, Accept], against: Path | None,
           baseline: Path | None) -> dict:
    """인덱싱하고 두 생성 파일을 쓴 뒤, 최신화 판정에 쓰는 자료를 돌려준다.

    비교 기준은 against(없으면 실행 전의 index.yaml)다. against에 기록된 커밋도 이미 받아들인 커밋으로 본다. 경고 기준선은 baseline으로 준 앞선 보고의 기준선이고,
    없으면 실행 전 상태를 내려받지 않고 인덱싱했을 때의 warn: 줄이다. 새 경고는 기준선에 없던 warn: 줄이다.
    결정성은 쓴 뒤 내려받지 않고 한 번 더 인덱싱해 두 생성 파일의 내용이 같은지로 본다.
    """
    old_path = against or home / "index.yaml"
    old = read_index(old_path, home, missing_ok=against is None)
    if baseline:
        base_lines = read_baseline(baseline)
    else:
        try:
            base_lines = warn_lines(captured(index_current, home, meta)[1])
        except SyncError:
            base_lines = []  # 새로 더한 source처럼 clone이 아직 없으면 기준선 없이 모든 경고를 새 경고로 본다.
        # 풀지 않은 clone에는 파일이 없어 모든 include와 exclude에 경고가 난다. 실행 전의 상태가 아니므로 기준선에 넣지 않는다.
        bare = tuple(f"warn: {s['id']}: " for s in meta.get("sources") or [] if not (home / s["id"] / ".git" / "index").exists())
        base_lines = [line for line in base_lines if not line.startswith(bare)]
    trusted = recorded_commits(home, against) if against else {}
    (_, failed), err = captured(prepare, home, meta, targets, keep_going, accepts, trusted)
    (sources, routes, total), index_err = captured(index_pass, home, meta)
    err += index_err
    sys.stderr.write(err)
    texts = outputs(sources, routes)
    write_outputs(home, texts)
    try:
        (again_sources, again_routes, _), _ = captured(index_pass, home, meta)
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
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--accept", action="append")
    parser.add_argument("--accept-stops", action="append")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--against")
    parser.add_argument("--baseline")
    parser.add_argument("--linked-source-root", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if (args.against or args.baseline) and not args.report:
        parser.error("--against 와 --baseline 은 --report 와 함께 쓴다")
    if args.source and args.offline:
        parser.error("--source 는 --offline 과 함께 쓸 수 없다")
    if args.check and (args.offline or args.report):
        parser.error("--check 는 --offline, --report 와 함께 쓸 수 없다")
    if (args.accept or args.accept_stops) and not args.offline:
        parser.error("--accept 와 --accept-stops 는 --offline 과 함께 쓴다")
    if args.linked_source_root and (not args.offline or args.check or args.report):
        parser.error("--linked-source-root 은 내부 임시 동기화에서만 사용한다")
    home = resolve_home(args.home)
    linked_source_root = Path(args.linked_source_root).expanduser().resolve() if args.linked_source_root else None
    try:
        meta = load_meta(home)
        targets = download_targets(home, meta, args.offline, args.source)
        accepts = parse_accepts(meta, args.accept, args.accept_stops)
        if args.check:
            scans, failed = prepare(home, meta, targets, args.keep_going, check=True,
                                    linked_source_root=linked_source_root)
            print(json.dumps({"sources": scans, "failed_sources": failed}, ensure_ascii=False, indent=2))
        elif args.report:
            against, baseline = (Path(a).expanduser().resolve() if a else None for a in (args.against, args.baseline))
            data = report(home, meta, targets, args.keep_going, accepts, against, baseline)
            failed = data["failed_sources"]
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            _, failed = prepare(home, meta, targets, args.keep_going, accepts,
                                linked_source_root=linked_source_root)
            sources, routes, total = index_pass(home, meta)
            write_outputs(home, outputs(sources, routes))
            print(f"total: {total} skills")
    except SyncError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    if failed:
        sys.exit(4)  # 나머지는 끝냈지만 최신화하지 못한 source가 있다(--keep-going).


if __name__ == "__main__":
    main()
