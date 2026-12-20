"""플러그인 스크립트 공용 함수: 데이터 폴더와 모드, 합쳐진 등록 목록, SKILL.md 선택과 frontmatter, git 실행.

단독 실행용이 아니며 PEP 723 헤더가 없다. 부르는 스크립트가 sys.dont_write_bytecode를 켜고
이 폴더의 실제 경로를 sys.path 앞에 넣은 뒤 import하므로 플러그인 폴더에 __pycache__가 생기지 않는다.
"""

import os
import subprocess
from pathlib import Path
from typing import NamedTuple

import yaml

DEFAULT_HOME = "~/.design-router"
LIST_FILES = ("meta.yaml", "index.yaml", "routes.yaml")
INDEX_VERSION = 2
ROUTES_VERSION = 1


def resolve_home(arg: str | None) -> Path:
    """--home, DESIGN_ROUTER_HOME, ~/.design-router 순서로 데이터 폴더를 정하고 링크를 따라간 경로를 돌려준다."""
    home = arg or os.environ.get("DESIGN_ROUTER_HOME") or DEFAULT_HOME
    return Path(home).expanduser().resolve()


def is_user_mode(home: Path) -> bool:
    return (home / ".distributed").is_dir()


class ListError(Exception):
    """목록 파일 하나를 읽을 수 없다. 읽으려던 경로와 데이터 폴더 모드를 담는다."""

    def __init__(self, path: Path, mode: str, detail: str):
        super().__init__(f"{path} 을 읽을 수 없습니다 ({detail})")
        self.path, self.mode = path, mode


class Registry(NamedTuple):
    mode: str  # "author" 또는 "user"
    meta: dict  # 그룹 대응과 source 주소를 읽는 meta. 사용자 모드에서는 배포 사본의 meta다.
    sources: list  # [(목록 종류, index source)]. 목록 종류는 "distributed" 또는 "local"이다.
    routes: list  # [(목록 종류, routes 항목)]


def read_list(folder: Path, mode: str) -> tuple[dict, dict, dict]:
    """folder의 meta.yaml, index.yaml, routes.yaml을 읽는다. 하나라도 읽을 수 없으면 ListError다."""
    loaded = []
    for name in LIST_FILES:
        path = folder / name
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("최상위가 매핑이 아님")
        except (OSError, ValueError, yaml.YAMLError) as e:
            raise ListError(path, mode, f"{type(e).__name__}: {e}") from e
        loaded.append(data)
    return loaded[0], loaded[1], loaded[2]


def load_registry(home: Path) -> Registry:
    """데이터 폴더의 목록을 모드에 맞게 합쳐 돌려준다.

    사용자 모드에서는 배포 사본 뒤에 사용자 목록을 잇는다. 같은 source나 스킬 id는 앞의 것만 남긴다.
    id는 대소문자를 무시하고 비교한다. routes 항목은 남은 source의 스킬만 남긴다.
    """
    user = is_user_mode(home)
    mode = "user" if user else "author"
    lists = [("distributed", home / ".distributed"), ("local", home)] if user else [("distributed", home)]
    meta, sources, routes = {}, [], []
    seen_sources, seen_skills, seen_routes = set(), set(), set()
    for registry, folder in lists:
        list_meta, index, list_routes = read_list(folder, mode)
        if registry == "distributed":
            meta = list_meta
        kept = []
        for src in index.get("sources") or []:
            source_id = str(src.get("id")).lower()
            if source_id in seen_sources:
                continue
            seen_sources.add(source_id)
            skills = []
            for sk in src.get("skills") or []:
                skill_id = str(sk.get("id")).lower()
                if skill_id not in seen_skills:
                    seen_skills.add(skill_id)
                    skills.append(sk)
            kept.append({**src, "skills": skills})
        sources += [(registry, s) for s in kept]
        ids = {str(sk.get("id")).lower() for s in kept for sk in s.get("skills") or []}
        for route in list_routes.get("skills") or []:
            route_id = str(route.get("id")).lower()
            if route_id not in seen_routes and route_id in ids:
                seen_routes.add(route_id)
                routes.append((registry, route))
    return Registry(mode, meta, sources, routes)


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


def select_skill_files(root: Path, includes, excludes) -> tuple[list[Path], list[str]]:
    """include glob 합집합에서 exclude glob 합집합을 뺀 SKILL.md를 정렬해 고른다. 경고 문구 목록도 돌려준다."""
    included = {p for pattern in includes for p in root.glob(pattern)}
    excluded = set()
    problems = []
    for pattern in excludes:
        hits = set(root.glob(pattern))
        if not hits:
            problems.append(f"exclude {pattern} 에 맞는 파일 없음")
        excluded |= hits
    files = sorted(included - excluded)
    if not files:
        problems.append("include 에 맞는 SKILL.md 없음")
    return files, problems


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def git_error(e: subprocess.CalledProcessError) -> str:
    """git 오류 출력에서 fatal:, error: 줄을 한 줄로 모은다. 없으면 마지막 줄을 쓴다."""
    lines = (e.stderr or "").strip().splitlines()
    fatal = [line for line in lines if line.startswith(("fatal:", "error:"))]
    return " ".join(fatal or lines[-1:]) or str(e)


def git_ok(*args: str, cwd: Path | None = None) -> bool:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True).returncode == 0
