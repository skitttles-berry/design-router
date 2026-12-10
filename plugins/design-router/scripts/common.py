"""플러그인 스크립트 공용 함수: 데이터 폴더와 모드, SKILL.md 선택과 frontmatter, git 실행.

단독 실행용이 아니며 PEP 723 헤더가 없다. 부르는 스크립트가 sys.dont_write_bytecode를 켜고
이 폴더의 실제 경로를 sys.path 앞에 넣은 뒤 import하므로 플러그인 폴더에 __pycache__가 생기지 않는다.
"""

import os
import subprocess
from pathlib import Path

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
