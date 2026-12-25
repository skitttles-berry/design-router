"""테스트 공용 도구: 격리된 실행 환경, 스크립트 실행, 로컬 git 저장소와 데이터 폴더 fixture.

플러그인 스크립트는 하위 프로세스로만 실행한다. 순수 함수를 직접 시험할 때도 run_module로 바이트코드 쓰기를 끈
하위 프로세스에서 import한다. 이 테스트 프로세스에서 import하면 플러그인 폴더에 __pycache__가 생긴다.
"""

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "design-router"
SYNC = PLUGIN / "scripts" / "sync.py"
DATA_HOME = PLUGIN / "scripts" / "data_home.py"
FIND_SKILLS = PLUGIN / "skills" / "using-design-skills" / "scripts" / "find_skills.py"
REGISTRY_STATUS = PLUGIN / "skills" / "managing-design-skills" / "scripts" / "registry_status.py"
INSPECT_CLONE = PLUGIN / "skills" / "managing-design-skills" / "scripts" / "inspect_clone.py"
SCAN_CLONE = PLUGIN / "skills" / "managing-design-skills" / "scripts" / "scan_clone.py"

GIT_NAME, GIT_EMAIL = "Test User", "test@example.invalid"

INDEX_SKILL_KEYS = [
    "id", "name", "path", "category", "group", "invocation", "description", "short_description",
    "default_prompt", "argument_hint", "keywords", "subcommands", "mentions_keys", "see_also", "preview", "demo_prompt",
]
ROUTE_KEYS = ["id", "category", "group", "summary", "invocation", "priority", "mentions_keys", "subcommands"]


@dataclass
class Result:
    code: int
    out: str
    err: str

    def json(self):
        return json.loads(self.out)

    def warnings(self) -> list[str]:
        return [ln for ln in self.err.splitlines() if ln.startswith("warn:")]


def new_temp_dir(register) -> Path:
    """임시 폴더를 만들고 정리 함수를 register(addCleanup 또는 addClassCleanup)에 맡긴다."""
    td = tempfile.TemporaryDirectory(prefix="dr-test-")
    register(td.cleanup)
    # macOS의 /var는 /private/var로 가는 링크라서 스크립트가 출력하는 실제 경로와 맞춘다.
    return Path(td.name).resolve()


def make_env(tmp: Path, **overrides) -> dict:
    """사용자의 git 설정, 데이터 폴더, 네트워크에 기대지 않는 하위 프로세스 환경을 만든다.

    DESIGN_ROUTER_HOME, DESIGN_ROUTER_DIST는 기본으로 tmp 안의 없는 경로를 가리킨다. overrides로 바꾼다.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "DESIGN_ROUTER_"))}
    gitconfig = tmp / "_gitconfig"
    if not gitconfig.exists():
        gitconfig.write_text("", encoding="utf-8")
    env.update({
        "DESIGN_ROUTER_HOME": str(tmp / "_unset_home"),
        "DESIGN_ROUTER_DIST": str(tmp / "_unset_dist"),
        "GIT_CONFIG_GLOBAL": str(gitconfig),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": GIT_NAME,
        "GIT_AUTHOR_EMAIL": GIT_EMAIL,
        "GIT_COMMITTER_NAME": GIT_NAME,
        "GIT_COMMITTER_EMAIL": GIT_EMAIL,
        "UV_OFFLINE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    env.update({k: str(v) for k, v in overrides.items()})
    return env


def run_script(script: Path, *args, env: dict, cwd: Path | None = None, timeout: int = 120,
               input_text: str | None = None) -> Result:
    p = subprocess.run(
        ["uv", "run", "--quiet", str(script), *map(str, args)],
        env=env, cwd=cwd or tempfile.gettempdir(),
        capture_output=True, text=True, timeout=timeout, input=input_text,
    )
    return Result(p.returncode, p.stdout, p.stderr)


def run_module(folder: Path, code: str, *, env: dict) -> Result:
    """folder를 import 경로에 넣은 하위 프로세스에서 code를 실행한다. 결과는 code가 표준 출력에 쓴다."""
    p = subprocess.run(
        [sys.executable, "-B", "-c", code], env={**env, "PYTHONPATH": str(folder)},
        cwd=tempfile.gettempdir(), capture_output=True, text=True, timeout=60,
    )
    return Result(p.returncode, p.stdout, p.stderr)


def git(cwd: Path, *args, env: dict) -> str:
    return subprocess.run(
        ["git", *map(str, args)], cwd=cwd, env=env, check=True, capture_output=True, text=True,
    ).stdout.strip()


def write_files(root: Path, files: dict) -> None:
    """상대 경로: 내용(str 또는 bytes) 표를 쓴다. 내용이 None이면 그 파일을 지운다."""
    for rel, content in files.items():
        path = root / rel
        if content is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")


def init_repo(path: Path, files: dict, env: dict, branch: str = "main") -> str:
    """로컬 git 저장소를 만들고 files를 첫 커밋으로 넣는다. 커밋 SHA를 돌려준다."""
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", branch, env=env)
    return commit_files(path, files, env, "init")


def commit_files(path: Path, files: dict, env: dict, message: str = "update") -> str:
    write_files(path, files)
    git(path, "add", "-A", env=env)
    git(path, "commit", "-q", "--allow-empty", "-m", message, env=env)
    return git(path, "rev-parse", "HEAD", env=env)


def skill_md(name: str | None = None, description: str | None = None, extra: str = "", body: str = "") -> str:
    lines = ["---"]
    if name is not None:
        lines.append(f"name: {name}")
    if description is not None:
        lines.append(f"description: {description}")
    if extra:
        lines.append(extra.rstrip("\n"))
    lines.append("---")
    return "\n".join(lines) + "\n" + body


def load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def write_yaml(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def make_home(home: Path, meta, sources: dict, env: dict) -> dict[str, str]:
    """작성자 모드 데이터 폴더를 만든다. meta는 dict 또는 원문 문자열, sources는 {source id: files}다.

    clone은 home/<id>에 바로 만든 로컬 저장소다(--offline sync만 쓴다). source id별 HEAD를 돌려준다.
    """
    home.mkdir(parents=True, exist_ok=True)
    if isinstance(meta, str):
        (home / "meta.yaml").write_text(meta, encoding="utf-8")
    else:
        write_yaml(home / "meta.yaml", meta)
    return {sid: init_repo(home / sid, files, env) for sid, files in sources.items()}


def sync(home: Path, env: dict) -> Result:
    return run_script(SYNC, "--offline", "--home", home, env=env)


def copy_tree(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst, symlinks=True)
    return dst


def tree_files(root: Path) -> list[str]:
    """root 아래 파일의 상대 경로를 정렬해 돌려준다. .git 폴더는 건너뛴다."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        out += [Path(dirpath, f).relative_to(root).as_posix() for f in filenames]
    return sorted(out)


class Dist:
    """로컬 배포 원본. <root>/dist 저장소의 main 브랜치에 repo/meta.yaml, index.yaml, routes.yaml을 둔다.

    source마다 <root>/upstream/<id>에 upstream 저장소를 만들고 dist/repo/<id>로 clone한 뒤 sync로 인덱스를 만든다.
    """

    def __init__(self, root: Path, env: dict, category_groups: dict):
        self.root, self.env = root, env
        self.path = root / "dist"
        self.upstream = root / "upstream"
        self.meta = {"version": 1, "category_groups": category_groups, "sources": []}
        init_repo(self.path, {".gitignore": "/repo/*/\n"}, env)
        git(self.path, "config", "uploadpack.allowFilter", "true", env=env)

    @property
    def home(self) -> Path:
        return self.path / "repo"

    def add_source(self, sid: str, files: dict, **fields) -> str:
        """upstream 저장소를 만들어 배포 목록에 넣는다(publish 전까지 커밋하지 않음). upstream HEAD를 돌려준다."""
        up = self.upstream / sid
        commit = init_repo(up, files, self.env)
        git(up, "config", "uploadpack.allowFilter", "true", env=self.env)
        (self.home / sid).parent.mkdir(parents=True, exist_ok=True)
        git(self.root, "clone", "-q", up.as_uri(), self.home / sid, env=self.env)
        self.meta["sources"].append({"id": sid, "url": up.as_uri(), "branch": "main", **fields})
        return commit

    def copy(self, root: Path, env: dict) -> "Dist":
        """배포 원본 저장소를 root/dist로 복사한다. 새로 더하는 source의 upstream은 root/upstream에 만든다."""
        new = object.__new__(Dist)
        new.root, new.env = root, env
        new.path = copy_tree(self.path, root / "dist")
        new.upstream = root / "upstream"
        new.meta = copy.deepcopy(self.meta)
        return new

    def publish(self, message: str = "publish") -> str:
        write_yaml(self.home / "meta.yaml", self.meta)
        r = sync(self.home, self.env)
        if r.code:
            raise AssertionError(f"dist sync 실패: {r.err}")
        git(self.path, "add", "repo/meta.yaml", "repo/index.yaml", "repo/routes.yaml", env=self.env)
        git(self.path, "commit", "-q", "--allow-empty", "-m", message, env=self.env)
        return self.head()

    def head(self) -> str:
        return git(self.path, "rev-parse", "HEAD", env=self.env)

    def show(self, commit: str, name: str) -> bytes:
        return subprocess.run(
            ["git", "show", f"{commit}:repo/{name}"], cwd=self.path, env=self.env, check=True, capture_output=True,
        ).stdout


class ScriptTestCase(unittest.TestCase):
    """테스트마다 self.tmp, self.env를, 클래스마다 cls.ctmp, cls.cenv를 준다. 하위 클래스는 super()를 부른다."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ctmp = new_temp_dir(cls.addClassCleanup)
        cls.cenv = make_env(cls.ctmp)

    def setUp(self):
        super().setUp()
        self.tmp = new_temp_dir(self.addCleanup)
        self.env = make_env(self.tmp)

    def run_script(self, script: Path, *args, env: dict | None = None) -> Result:
        return run_script(script, *args, env=env or self.env)
