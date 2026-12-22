"""플러그인 스크립트 공용 함수: 데이터 폴더와 모드, YAML 읽기, 합쳐진 등록 목록, SKILL.md 선택과 frontmatter, git 실행.

단독 실행용이 아니며 PEP 723 헤더가 없다. 부르는 스크립트가 sys.dont_write_bytecode를 켜고
이 폴더의 실제 경로를 sys.path 앞에 넣은 뒤 import하므로 플러그인 폴더에 __pycache__가 생기지 않는다.
"""

import fcntl
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import yaml

from meta_rules import id_key, is_source_id

DEFAULT_HOME = "~/.design-router"
LIST_FILES = ("meta.yaml", "index.yaml", "routes.yaml")
INDEX_VERSION = 2
ROUTES_VERSION = 1


def resolve_home(arg: str | None) -> Path:
    """--home, DESIGN_ROUTER_HOME, ~/.design-router 순서로 데이터 폴더를 정하고 링크를 따라간 경로를 돌려준다."""
    home = arg or os.environ.get("DESIGN_ROUTER_HOME") or DEFAULT_HOME
    return Path(home).expanduser().resolve()


def home_mode(home: Path) -> str:
    """배포 사본 .distributed/가 있으면 사용자 모드 "user", 없으면 작성자 모드 "author"다."""
    return "user" if (home / ".distributed").is_dir() else "author"


def warn(message: str) -> None:
    """안내를 stderr에 쓴다. 앞머리(warn: 등)는 부르는 스크립트가 붙인다."""
    print(message, file=sys.stderr)


@lru_cache(maxsize=None)
def _warn_once(message: str) -> None:
    """목록을 여러 번 읽는 명령에서도 같은 안내를 한 번만 쓴다."""
    warn(message)


def read_yaml(path: Path):
    """YAML 파일을 읽는다. 읽기, 인코딩, YAML 오류는 그대로 올려 부르는 쪽이 안내를 정하게 한다."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_yaml(path: Path) -> dict | None:
    """YAML 파일을 읽어 딕셔너리를 돌려준다. 없거나 읽을 수 없으면 None이다."""
    try:
        data = read_yaml(path)
    except (OSError, ValueError, yaml.YAMLError):
        return None
    return data if isinstance(data, dict) else None


def is_unknown_clone(folder: Path, known: set[str]) -> bool:
    """<owner>/<repo> 폴더가 known(id_key로 맞춘 source id)에 없는 clone인지 본다.

    .git, .distributed 같은 점 폴더는 clone이 아니다.
    """
    owner, name = folder.parent.name, folder.name
    return not owner.startswith(".") and not name.startswith(".") and id_key(f"{owner}/{name}") not in known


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


GENERATED_FILES = ("index.yaml", "routes.yaml")
TRANSACTION_MARKER = ".tmp-sync-transaction"
TRANSACTION_PREFIX = ".tmp-sync-"


@contextmanager
def _locked_generated(folder: Path):
    """지원 reader와 writer가 같은 목록 폴더에서 순차적으로 실행되도록 잠근다."""
    fd = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


def _cleanup_staging(stage: Path) -> list[str]:
    if not stage.exists() and not stage.is_symlink():
        return []
    try:
        if stage.is_symlink() or not stage.is_dir():
            stage.unlink(missing_ok=True)
        else:
            shutil.rmtree(stage)
    except OSError as e:
        return [f"{stage}: {' '.join(str(e).split())}"]
    return []


def _inspect_target(target: Path, inodes: set[tuple[int, int]]) -> tuple[bool, str | None]:
    """생성 파일의 실제 대상을 확인해 (파일이 있는가, 문제)를 돌려준다. 문제가 없으면 None이다.

    일반 파일이어야 하고, 앞서 확인한 대상(inodes에 모은다)과 같은 파일이면 안 된다.
    """
    try:
        info = target.stat()
    except FileNotFoundError:
        return False, None
    if not stat.S_ISREG(info.st_mode):
        return True, "일반 파일이 아님"
    inode = (info.st_dev, info.st_ino)
    if inode in inodes:
        return True, "같은 파일을 가리킴"
    inodes.add(inode)
    return True, None


def _restore_generated(folder: Path, stage: Path) -> None:
    try:
        manifest = json.loads((stage / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise OSError(f"복구 기록을 읽을 수 없음 ({stage}): {e}") from None
    if not isinstance(manifest, dict) or set(manifest) != set(GENERATED_FILES):
        raise OSError(f"복구 기록의 파일 목록이 올바르지 않음 ({stage})")

    entries = []
    targets = set()
    inodes = set()
    for name in GENERATED_FILES:
        item = manifest[name]
        if not isinstance(item, dict) or not isinstance(item.get("target"), str) or type(item.get("exists")) is not bool:
            raise OSError(f"복구 기록이 올바르지 않음 ({stage / 'manifest.json'})")
        try:
            target = (folder / name).resolve()
        except RuntimeError as e:
            raise OSError(f"복구 대상 경로를 확인할 수 없음 ({folder / name}): {e}") from None
        if item["target"] != str(target) or target in targets:
            raise OSError(f"복구 대상 경로가 바뀌었거나 중복됨 ({folder / name})")
        targets.add(target)
        _, problem = _inspect_target(target, inodes)
        if problem:
            raise OSError(f"복구 대상이 {problem} ({target})")
        entries.append((name, target, item["exists"]))

    failures = []
    for name, target, existed in entries:
        backup = stage / f"{name}.bak"
        try:
            if existed:
                if backup.is_symlink() or not backup.is_file():
                    raise OSError(f"복구 사본이 없음 ({backup})")
                shutil.copyfile(backup, target)
            else:
                target.unlink(missing_ok=True)
        except OSError as e:
            failures.append(f"{target}: {' '.join(str(e).split())}")
    if failures:
        raise OSError(f"복구 실패 ({'; '.join(failures)}), 이전 파일 사본: {stage}")


def _recover_generated(folder: Path) -> None:
    marker = folder / TRANSACTION_MARKER
    if marker.is_symlink():
        raise OSError(f"복구 기록이 일반 파일이 아님 ({marker})")
    if marker.exists():
        try:
            state, stage_name = marker.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError) as e:
            raise OSError(f"복구 기록을 읽을 수 없음 ({marker}): {e}") from None
        if (
            state not in ("pending", "committed")
            or Path(stage_name).name != stage_name
            or stage_name == TRANSACTION_MARKER
            or not stage_name.startswith(TRANSACTION_PREFIX)
        ):
            raise OSError(f"복구 기록이 올바르지 않음 ({marker})")
        stage = folder / stage_name
        if stage.is_symlink() or (state == "pending" and not stage.is_dir()):
            raise OSError(f"복구 자료가 없음 ({stage})")
        if state == "pending":
            _restore_generated(folder, stage)
        marker.unlink()
        _cleanup_staging(stage)


def read_generated(folder: Path, names: tuple[str, ...]) -> dict[str, str | None]:
    """생성 파일을 한 디렉터리 snapshot에서 읽고 sync 기록을 복구한다."""
    if not names or any(name not in GENERATED_FILES for name in names):
        raise ValueError("생성 파일은 index.yaml과 routes.yaml만 읽을 수 있습니다.")
    with _locked_generated(folder) as fd:
        # .distributed는 data_home가 디렉터리 이름 변경으로 게시하므로 열린 디렉터리를 그대로 읽는다.
        if folder.name != ".distributed":
            _recover_generated(folder)
        data = {}
        for name in names:
            try:
                file_fd = os.open(name, os.O_RDONLY, dir_fd=fd)
            except FileNotFoundError:
                data[name] = None
            else:
                with os.fdopen(file_fd, "r", encoding="utf-8") as source:
                    data[name] = source.read()
        return data


def write_generated_pair(folder: Path, texts: dict[str, str]) -> str | None:
    """두 생성 파일을 함께 기록하고, 실패하면 기존 파일 쌍을 복구한다."""
    if set(texts) != set(GENERATED_FILES):
        raise OSError("생성 파일은 index.yaml과 routes.yaml을 함께 기록해야 합니다.")
    current = folder
    with _locked_generated(folder):
        _recover_generated(folder)
        marker = folder / TRANSACTION_MARKER
        if marker.exists():
            raise OSError(f"이전 index.yaml, routes.yaml 복구 기록을 정리하지 못함 ({marker})")
        # shortcut: pending 게시 전 종료된 폴더는 남으며, 소유권 확인 기준을 추가할 때 정리한다.
        stage = Path(tempfile.mkdtemp(prefix=TRANSACTION_PREFIX, dir=folder))
        targets, present, paths, inodes = {}, {}, set(), set()
        try:
            for name in GENERATED_FILES:
                current = folder / name
                try:
                    target = current.resolve()
                except RuntimeError as e:
                    raise OSError(str(e)) from e
                if target in paths:
                    raise OSError(f"생성 파일이 같은 경로를 가리킴: {target}")
                paths.add(target)
                present[name], problem = _inspect_target(target, inodes)
                if problem:
                    raise OSError(f"생성 파일이 {problem}: {target}")
                if present[name]:
                    shutil.copyfile(target, stage / f"{name}.bak")
                    fd = os.open(target, os.O_WRONLY)
                    os.close(fd)
                targets[name] = target
                (stage / name).write_text(texts[name], encoding="utf-8")
            manifest = {
                name: {"target": str(targets[name]), "exists": present[name]}
                for name in GENERATED_FILES
            }
            (stage / "manifest.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
            pending = stage / "marker.pending"
            pending.write_text(f"pending\n{stage.name}\n", encoding="utf-8")
            os.replace(pending, marker)
        except OSError as e:
            failures = _cleanup_staging(stage)
            detail = f"인덱스 기록 준비 실패 ({current}): {' '.join(str(e).split())}"
            if failures:
                detail += f"; 임시 파일 정리 실패 ({'; '.join(failures)})"
            raise OSError(detail) from None

        try:
            for name in GENERATED_FILES:
                current = targets[name]
                shutil.copyfile(stage / name, current)
            committed = stage / "marker.committed"
            committed.write_text(f"committed\n{stage.name}\n", encoding="utf-8")
            os.replace(committed, marker)
        except OSError as e:
            try:
                _recover_generated(folder)
            except OSError as restore_error:
                raise OSError(
                    f"인덱스 기록 실패 ({current}): {' '.join(str(e).split())}; "
                    f"{' '.join(str(restore_error).split())}"
                ) from None
            raise OSError(f"인덱스 기록 실패 ({current}): {' '.join(str(e).split())}") from None

        try:
            marker.unlink()
        except OSError as e:
            return f"임시 파일을 지우지 못함 ({stage}): {' '.join(str(e).split())}"
        failures = _cleanup_staging(stage)
        return f"임시 파일 정리 실패: {'; '.join(failures)}" if failures else None


def read_list(folder: Path, mode: str) -> tuple[dict, dict, dict]:
    """목록 파일을 읽고 index.yaml과 routes.yaml을 같은 generation에서 돌려준다."""
    try:
        generated = read_generated(folder, ("index.yaml", "routes.yaml"))
    except (OSError, ValueError) as e:
        path = Path(e.filename) if isinstance(e, OSError) and e.filename else folder / "index.yaml"
        raise ListError(path, mode, f"{type(e).__name__}: {e}") from e
    loaded = []
    for name in LIST_FILES:
        path = folder / name
        try:
            text = path.read_text(encoding="utf-8") if name == "meta.yaml" else generated[name]
            if text is None:
                raise FileNotFoundError(path)
            data = yaml.safe_load(text)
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
    id가 source id의 규칙(meta_rules.is_source_id)에 맞지 않는 source는 스킬과 함께 빼고 stderr에 warn: 한 줄을 쓴다.
    """
    mode = home_mode(home)
    lists = [("distributed", home / ".distributed"), ("local", home)] if mode == "user" else [("distributed", home)]
    meta, sources, routes = {}, [], []
    seen_sources, seen_skills, seen_routes = set(), set(), set()
    for registry, folder in lists:
        list_meta, index, list_routes = read_list(folder, mode)
        if registry == "distributed":
            meta = list_meta
        kept = []
        for src in index.get("sources") or []:
            value = src.get("id")
            if not is_source_id(value):
                shown = value if isinstance(value, str) and value and value.isprintable() else repr(value)
                _warn_once(f"warn: {folder / 'index.yaml'}: source id {shown} 형식이 잘못되어 제외")
                continue
            source_id = id_key(value)
            if source_id in seen_sources:
                continue
            seen_sources.add(source_id)
            skills = []
            for sk in src.get("skills") or []:
                skill_id = id_key(str(sk.get("id")))
                if skill_id not in seen_skills:
                    seen_skills.add(skill_id)
                    skills.append(sk)
            kept.append({**src, "skills": skills})
        sources += [(registry, s) for s in kept]
        ids = {id_key(str(sk.get("id"))) for s in kept for sk in s.get("skills") or []}
        for route in list_routes.get("skills") or []:
            route_id = id_key(str(route.get("id")))
            if route_id not in seen_routes and route_id in ids:
                seen_routes.add(route_id)
                routes.append((registry, route))
    return Registry(mode, meta, sources, routes)


def parse_frontmatter(text: str) -> dict:
    """SKILL.md 앞머리의 frontmatter를 읽는다. BOM으로 시작하는 파일도 읽으며, 없으면 빈 딕셔너리다."""
    text = text.removeprefix("\ufeff")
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


def is_usable_name(name: str) -> bool:
    """frontmatter의 name을 스킬 이름(skill id의 마지막 부분)으로 쓸 수 있는지 본다.

    /, \\, 제어 문자가 있거나, 앞뒤에 공백이 있거나, 빈 문자열, ".", ".."이면 거짓이다. 부르는 쪽은 거짓이면
    스킬 폴더 이름을 쓴다. name이 없거나 빈 값인 SKILL.md는 원래 폴더 이름을 쓰므로, 안내를 내는 쪽은 그 경우를
    먼저 가른 뒤 str로 바꾼 값을 넘긴다.
    """
    return (name not in ("", ".", "..") and name == name.strip()
            and not any(c in "/\\" or unicodedata.category(c) == "Cc" for c in name))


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


def same_address(a: str, b: str) -> bool:
    """두 저장소 주소가 같은지 본다. 끝의 /와 .git만 빼고 비교하며, 대소문자나 프로토콜의 차이는 다른 주소로 본다."""
    def trimmed(url: str) -> str:
        return url.rstrip("/").removesuffix(".git").rstrip("/")
    return trimmed(a) == trimmed(b)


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
