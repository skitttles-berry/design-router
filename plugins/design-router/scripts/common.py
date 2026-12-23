"""플러그인 스크립트 공용 함수: 데이터 폴더의 모드와 잠금, 목록 파일의 읽기와 쓰기, 배포 사본 교체, SKILL.md, git 실행.

단독 실행용이 아니며 PEP 723 헤더가 없다. 부르는 스크립트가 sys.dont_write_bytecode를 켜고
이 폴더의 실제 경로를 sys.path 앞에 넣은 뒤 import하므로 플러그인 폴더에 __pycache__가 생기지 않는다.
"""

import fcntl
import json
import os
import reprlib
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import yaml

from meta_rules import id_key, is_source_id
from overrides import Overrides, Settings, no_settings, parse_overrides, resolve_overrides

DEFAULT_HOME = "~/.design-router"
LIST_FILES = ("meta.yaml", "index.yaml", "routes.yaml")
OVERRIDES_FILE = "overrides.yaml"
INDEX_VERSION = 2
ROUTES_VERSION = 1


def resolve_home(arg: str | None) -> Path:
    """--home, DESIGN_ROUTER_HOME, ~/.design-router 순서로 데이터 폴더를 정하고 링크를 따라간 경로를 돌려준다."""
    home = arg or os.environ.get("DESIGN_ROUTER_HOME") or DEFAULT_HOME
    return Path(home).expanduser().resolve()


def home_mode(home: Path) -> str:
    """배포 사본 .distributed/가 있으면 사용자 모드 "user", 없으면 작성자 모드 "author"다.

    잠금 아래에서 판정하고 중단된 교체를 되돌리므로, 다른 프로세스가 배포 사본을 교체하는 동안에도 작성자 모드로
    보지 않는다. 돌아온 뒤에는 잠금이 없다. 판정한 모드에 따라 .distributed/의 파일을 경로로 읽을 때는 그 사이에
    사본이 바뀌지 않도록 locked_home() 안에서 읽는다. 폴더가 없거나 읽기 전용일 때의 동작은 locked_home()과 같다.
    """
    with locked_home(home) as mode:
        return mode


def warn(message: str) -> None:
    """안내를 stderr에 쓴다. 앞머리(warn: 등)는 부르는 스크립트가 붙인다."""
    print(message, file=sys.stderr)


@lru_cache(maxsize=None)
def _warn_once(message: str) -> None:
    """목록을 여러 번 읽는 명령에서도 같은 안내를 한 번만 쓴다."""
    warn(message)


class CloneLoader(yaml.SafeLoader):
    """clone의 YAML을 읽는다. <<로 합치는 표기는 몇 줄만으로 값을 끝없이 늘려 검사를 멈추게 할 수 있으므로 버린다."""

    def flatten_mapping(self, node):
        node.value = [(k, v) for k, v in node.value if k.tag != "tag:yaml.org,2002:merge"]
        super().flatten_mapping(node)


_SHORT = reprlib.Repr()
_SHORT.maxlevel, _SHORT.maxlist, _SHORT.maxdict, _SHORT.maxstring = 2, 20, 20, 200


def as_line(value) -> str:
    """clone의 YAML에서 읽은 값을 글로 바꾼다. 별칭으로 겹친 목록은 몇백 바이트로도 수백 MB로 펼쳐지므로 앞부분만 적는다."""
    return _SHORT.repr(value) if isinstance(value, (list, dict)) else str(value)


def parse_yaml(text: str, loader=yaml.SafeLoader):
    """YAML 원문을 해석한다. 해석하지 못하면 언제나 yaml.YAMLError나 ValueError를 낸다."""
    try:
        return yaml.load(text, loader)
    except (AttributeError, LookupError, RecursionError) as e:
        # PyYAML이 자신의 오류로 바꾸지 않는 경우다(태그에 맞지 않는 값, 지나치게 깊은 구조).
        raise ValueError(f"해석할 수 없는 값이 있음 ({type(e).__name__})") from None


def read_yaml(path: Path):
    """YAML 파일을 읽는다. 읽기, 인코딩, 해석 오류를 올려 부르는 쪽이 안내를 정하게 한다."""
    return parse_yaml(path.read_text(encoding="utf-8"))


def is_file_in(path: Path, root: Path) -> bool:
    """path가 실제 경로가 root 안인 파일인지 본다. clone의 링크가 clone 밖 파일을 가리키면 거짓이다."""
    return path.is_file() and path.resolve().is_relative_to(root.resolve())


def load_yaml(path: Path, loader=yaml.SafeLoader) -> dict | None:
    """YAML 파일을 읽어 딕셔너리를 돌려준다. 없거나 읽을 수 없으면 None이다."""
    try:
        data = parse_yaml(path.read_text(encoding="utf-8"), loader)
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
    overrides: Overrides  # 사용자 설정. 작성자 모드이거나 설정 파일이 없으면 빈 값이다.
    disabled: frozenset  # 꺼진 등록 스킬의 id_key. source를 꺼서 꺼진 스킬도 든다. 꺼진 스킬을 뺀 목록에도 남는다.


GENERATED_FILES = ("index.yaml", "routes.yaml")
TRANSACTION_MARKER = ".tmp-sync-transaction"
TRANSACTION_PREFIX = ".tmp-sync-"
DIST_DIR = ".distributed"
DIST_STAGE_PREFIX = ".tmp-dist-"
_HELD: dict[tuple[int, int], bool] = {}  # 이 프로세스가 잠근 폴더: 공유 잠금인가


@contextmanager
def _locked(folder: Path, shared: bool = False):
    """목록 폴더를 잠근다. 같은 프로세스가 이미 잠근 폴더이면 다시 잠그지 않고 바깥 잠금을 그대로 쓴다.

    flock은 같은 프로세스라도 따로 연 descriptor끼리 서로 막으므로, 겹쳐 잠그면 끝나지 않는다.
    """
    fd = os.open(folder, os.O_RDONLY)
    key = None
    try:
        info = os.fstat(fd)
        inode = (info.st_dev, info.st_ino)
        if inode not in _HELD:
            fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
            key, _HELD[inode] = inode, shared
        elif _HELD[inode] and not shared:
            raise RuntimeError(f"복구하지 않는 잠금 안에서는 복구하거나 기록할 수 없음 ({folder})")
        yield
    finally:
        _HELD.pop(key, None)
        os.close(fd)


def _dist_backup(home: Path) -> Path | None:
    """배포 사본이 없고 교체용 임시 폴더에 이전 사본 old가 남아 있으면 그 임시 폴더를 돌려준다.

    이름을 바꾸는 두 단계 사이에서 멈춘 폴더에는 새 사본 new도 남아 있다. 교체를 마치고 지우지 못한 폴더에도 old가
    있을 수 있으므로 new가 있는 쪽, 그다음 늦게 바뀐 쪽을 고른다.
    """
    if os.path.lexists(home / DIST_DIR):
        return None
    try:
        stages = [d for d in home.iterdir() if d.name.startswith(DIST_STAGE_PREFIX) and not d.is_symlink()
                  and (d / "old").is_dir() and not (d / "old").is_symlink()]
        return max(stages, key=lambda d: ((d / "new").is_dir(), d.stat().st_mtime_ns, d.name), default=None)
    except OSError:
        return None


def _recover_dist(home: Path) -> None:
    """중단된 교체의 이전 사본을 되돌린다. 잠금 안에서만 부른다. .distributed가 있으면 아무것도 하지 않는다."""
    stage = _dist_backup(home)
    if stage:
        os.rename(stage / "old", home / DIST_DIR)
        shutil.rmtree(stage, ignore_errors=True)


@contextmanager
def locked_home(home: Path, recover: bool = True):
    """데이터 폴더를 잠그고 그 안에서 판정한 모드("user" 또는 "author")를 준다.

    with 안에서는 다른 프로세스가 .distributed/를 교체하거나 생성 파일을 기록하지 않는다. .distributed/의 파일 여러
    개를 경로로 읽거나, 읽은 뒤 고쳐 쓰는(checked_at 등) 일은 이 안에서 해야 한 사본의 상태가 된다. 들어올 때
    중단된 배포 사본 교체를 되돌린다. 생성 파일 쌍의 복구는 read_generated()와 write_generated_pair()가 한다.

    - 같은 프로세스에서 겹쳐 써도 된다. 이 모듈의 다른 함수도 안에서 부를 수 있다. 스레드에서 나누어 쓰지 않는다.
    - 안에서 플러그인 스크립트를 하위 프로세스로 실행하지 않는다. 자식이 이 잠금을 기다려 끝나지 않는다. 다른
      명령을 오래 막지 않도록 네트워크를 쓰는 일도 하지 않는다.
    - 폴더가 없거나, 열 수 없거나, 잠글 수 없으면 오류를 내지 않고 잠금 없이 지금 보이는 상태로 판정한다. 읽기 전용
      폴더는 잠글 수 있다. 되돌릴 이전 사본이 있는데 되돌리지 못한 폴더도 "user"다. 이때 .distributed/는 없으므로
      목록을 읽으면 ListError가 난다.
    - recover=False는 점검용이다. 진행 중인 기록을 기다리는 공유 잠금만 쓰고 아무것도 되돌리지 않는다. 안에서는
      recover=False로 읽는 함수와 pending_index_write(), pending_dist_swap()만 부른다. 복구하거나 기록하는 함수를
      부르면 RuntimeError다. 중단된 교체의 이전 사본이 남아 있으면 모드는 "user"다.
    """
    with ExitStack() as stack:
        try:
            stack.enter_context(_locked(home, shared=not recover))
            if recover:
                _recover_dist(home)
        except OSError:
            pass
        yield "user" if (home / DIST_DIR).is_dir() or _dist_backup(home) else "author"


def swap_dist(home: Path, write: Callable[[Path], None]) -> None:
    """사용자 모드의 배포 사본 .distributed/를 새 사본으로 통째로 교체한다.

    write(새 폴더 경로)가 그 폴더를 만들고 새 사본의 파일을 모두 쓴다. 이 호출은 잠금 밖에서 실행한다. 그 뒤 잠금
    안에서 중단된 교체를 되돌리고 이름을 두 번 바꾼다. 다른 프로세스는 교체 전이나 후의 사본만 본다.

    write가 낸 예외와 OSError(.distributed/가 없으면 FileNotFoundError)를 그대로 올린다. 실패하거나 Ctrl-C로 멈추면
    이전 사본이 그대로 남는다. 프로세스가 강제로 종료되거나 되돌리기까지 실패해 .distributed/가 없으면, 이전 사본이
    .tmp-dist-<임의>/old에 남고 다음에 locked_home()이나 home_mode()를 쓰는 명령이 되돌린다.
    """
    current = home / DIST_DIR
    stage = Path(tempfile.mkdtemp(prefix=DIST_STAGE_PREFIX, dir=home))
    new, old = stage / "new", stage / "old"
    try:
        write(new)
        with _locked(home):
            _recover_dist(home)
            try:
                os.rename(current, old)
                os.rename(new, current)
            except BaseException:
                if old.is_dir() and not os.path.lexists(current):
                    os.rename(old, current)
                raise
    finally:
        # 되돌리지 못한 이전 사본은 하나뿐인 사본이므로 지우지 않는다.
        if os.path.lexists(current) or not old.is_dir():
            shutil.rmtree(stage, ignore_errors=True)


class Pending(NamedTuple):
    """끝나지 않은 작업 하나. 점검 명령이 보고한다."""

    state: str  # "pending"(다음 명령이 이전 상태로 되돌림), "committed"(기록은 끝났고 정리만 남음), "invalid"(되돌릴 수 없음)
    paths: tuple[Path, ...]  # 이 작업이 데이터 폴더에 남긴 항목. 다른 임시 항목과 구분할 때 쓴다.
    detail: str  # 상태를 설명하는 한 줄. 경로가 들어 있다.


def pending_dist_swap(home: Path) -> Pending | None:
    """중단된 배포 사본 교체를 되돌리지 않고 알아낸다. 없으면 None이고, 있으면 state는 "pending"이다.

    paths는 다음 명령이 되돌릴 이전 사본이 든 임시 폴더 하나다. 진행 중인 교체는 끝나기를 기다린다.
    .distributed/가 있으면 남은 .tmp-dist-* 폴더는 중단된 교체로 보지 않는다. 폴더가 없어도 오류를 내지 않는다.
    """
    with locked_home(home, recover=False):
        stage = _dist_backup(home)
    if stage is None:
        return None
    return Pending("pending", (stage,), f"배포 사본 교체가 중단되어 {home / DIST_DIR} 가 없고 이전 사본이 {stage / 'old'} 에 남아 있음")


def pending_index_write(home: Path) -> Pending | None:
    """데이터 폴더의 끝나지 않은 index.yaml, routes.yaml 기록을 복구하지 않고 알아낸다. 없으면 None이다.

    state가 "invalid"이면 복구 기록이 깨졌거나 복구 자료가 없어 목록을 읽는 명령이 오류로 끝난다. 진행 중인 기록은
    끝나기를 기다린다. 폴더가 없어도 오류를 내지 않는다.
    """
    marker = home / TRANSACTION_MARKER
    with locked_home(home, recover=False):
        try:
            found = _read_marker(home)
        except OSError as e:
            return Pending("invalid", (marker,), " ".join(str(e).split()))
        if found is None:
            return None
        state, stage = found
        paths = (marker, stage) if stage.exists() else (marker,)
    rest = "이전 파일로 되돌려야 함" if state == "pending" else "새 파일은 모두 기록했고 임시 파일 정리가 남음"
    return Pending(state, paths, f"index.yaml, routes.yaml 기록이 중단되어 {rest} ({marker})")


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


def _read_marker(folder: Path) -> tuple[str, Path] | None:
    """생성 파일 쌍의 복구 기록에서 (상태, 임시 폴더)를 읽는다. 기록이 없으면 None, 쓸 수 없으면 OSError다."""
    marker = folder / TRANSACTION_MARKER
    if marker.is_symlink():
        raise OSError(f"복구 기록이 일반 파일이 아님 ({marker})")
    if not marker.exists():
        return None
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
    return state, stage


def _recover_generated(folder: Path) -> None:
    found = _read_marker(folder)
    if found:
        state, stage = found
        if state == "pending":
            _restore_generated(folder, stage)
        (folder / TRANSACTION_MARKER).unlink()
        _cleanup_staging(stage)


def read_generated(folder: Path, names: tuple[str, ...], recover: bool = True) -> dict[str, str | None]:
    """생성 파일을 같은 generation에서 읽는다. 없는 파일은 None이다.

    folder는 데이터 폴더이거나 그 안의 .distributed다. 데이터 폴더이면 끝나지 않은 sync 기록을, .distributed이면
    중단된 교체를 먼저 복구한다. recover=False는 점검용이며 복구하지 않고 읽는다. 이때 부르는 쪽은
    pending_index_write()와 pending_dist_swap()이 None인지 먼저 확인한다.
    """
    if not names or any(name not in GENERATED_FILES for name in names):
        raise ValueError("생성 파일은 index.yaml과 routes.yaml만 읽을 수 있습니다.")
    is_dist = folder.name == DIST_DIR
    with locked_home(folder.parent, recover) if is_dist else _locked(folder, shared=not recover):
        if recover and not is_dist:
            _recover_generated(folder)
        fd = os.open(folder, os.O_RDONLY)
        try:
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
        finally:
            os.close(fd)


def write_generated_pair(folder: Path, texts: dict[str, str]) -> str | None:
    """두 생성 파일을 함께 기록하고, 실패하면 기존 파일 쌍을 복구한다."""
    if set(texts) != set(GENERATED_FILES):
        raise OSError("생성 파일은 index.yaml과 routes.yaml을 함께 기록해야 합니다.")
    current = folder
    with _locked(folder):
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


def _list_texts(folder: Path, recover: bool) -> dict[str, str | Exception | None] | Exception:
    """목록 세 파일의 원문을 읽는다. 읽지 못한 이유는 _parse_list가 파일 순서대로 알리도록 값으로 담는다."""
    try:
        texts = read_generated(folder, GENERATED_FILES, recover)
    except (OSError, ValueError) as e:
        return e
    try:
        texts["meta.yaml"] = (folder / "meta.yaml").read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        texts["meta.yaml"] = e
    return texts


def _parse_list(folder: Path, mode: str, texts) -> tuple[dict, dict, dict]:
    if isinstance(texts, Exception):
        path = Path(texts.filename) if isinstance(texts, OSError) and texts.filename else folder / "index.yaml"
        raise ListError(path, mode, f"{type(texts).__name__}: {texts}") from texts
    loaded = []
    for name in LIST_FILES:
        path, text = folder / name, texts[name]
        try:
            if isinstance(text, Exception):
                raise text
            if text is None:
                raise FileNotFoundError(path)
            data = parse_yaml(text)
            if not isinstance(data, dict):
                raise ValueError("최상위가 매핑이 아님")
        except (OSError, ValueError, yaml.YAMLError) as e:
            raise ListError(path, mode, f"{type(e).__name__}: {e}") from e
        loaded.append(data)
    return loaded[0], loaded[1], loaded[2]


def read_list(folder: Path, mode: str, recover: bool = True) -> tuple[dict, dict, dict]:
    """목록 폴더(데이터 폴더나 그 안의 .distributed)의 meta, index, routes를 해석해 돌려준다.

    세 파일은 한 잠금 안에서 읽는다. 읽을 수 없는 첫 파일의 경로와 mode를 담은 ListError를 낸다. mode는 오류에 담을
    값일 뿐 동작을 바꾸지 않는다. recover=False의 조건은 read_generated()와 같다.
    """
    with locked_home(folder.parent if folder.name == DIST_DIR else folder, recover):
        texts = _list_texts(folder, recover)
    return _parse_list(folder, mode, texts)


def read_overrides(home: Path, mode: str) -> Settings:
    """사용자 모드 데이터 폴더의 overrides.yaml을 읽는다. 예외를 내지 않는다.

    작성자 모드이면 파일을 열지 않는다. 작성자 모드이거나 파일이 없으면 빈 설정이다. 파일을 읽을 수 없거나 형식이
    틀리면 problem에 이유를 담은 빈 설정을 돌려주고, stderr에 warn: 한 줄을 프로세스마다 한 번만 쓴다.
    등록 목록 없이 usage_log나 problem만 필요할 때 부른다. 등록 목록을 읽는 쪽은 Registry.overrides를 쓴다.
    """
    path = home / OVERRIDES_FILE
    if mode != "user" or not os.path.lexists(path):
        return no_settings()
    try:
        settings = parse_overrides(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        settings = no_settings(f"파일을 읽을 수 없음 ({type(e).__name__}: {getattr(e, 'strerror', None) or e})")
    if settings.problem:
        _warn_once(f"warn: {OVERRIDES_FILE} 을 적용하지 않음 ({path}): {settings.problem}")
    return settings


def load_registry(home: Path, *, include_disabled: bool = False, recover: bool = True) -> Registry:
    """데이터 폴더의 목록을 모드에 맞게 합치고 사용자 설정을 적용해 돌려준다.

    사용자 모드에서는 배포 사본 뒤에 사용자 목록을 잇는다. 같은 source나 스킬 id는 앞의 것만 남긴다.
    id는 대소문자를 무시하고 비교한다. routes 항목은 남은 source의 스킬만 남긴다.
    id가 source id의 규칙(meta_rules.is_source_id)에 맞지 않는 source는 스킬과 함께 빼고 stderr에 warn: 한 줄을 쓴다.
    모드 판정과 모든 목록 파일의 읽기는 한 잠금 안에서 한다. 읽을 수 없는 파일이 있으면 ListError를 낸다.
    recover=False의 조건은 read_generated()와 같다.

    사용자 모드에서는 overrides.yaml을 적용한다(read_overrides). 파일은 바꾸지 않고 돌려주는 값만 바뀐다.
    - 우선순위: 설정에 있는 source의 priority, 스킬과 그 routes 항목의 priority를 설정 값으로 대신한다. 스킬 지정이
      source 지정보다 먼저다. sources[]의 모든 스킬에는 적용할 우선순위를 담은 priority 키를 더한다(index.yaml에는
      없는 키이며, 설정이 없으면 source의 priority와 같다). 스킬 하나의 우선순위는 source가 아니라 이 키에서 읽는다.
    - 끄기: 기본은 drop_disabled()로 꺼진 스킬을 뺀 목록이다. include_disabled=True이면 꺼진 스킬도 남긴다. 어느
      쪽이든 disabled에 꺼진 스킬의 id_key가 들어 있다. 두 목록이 모두 필요하면 include_disabled=True로 한 번 읽고
      그 결과를 drop_disabled()에 넘긴다.
    """
    with locked_home(home, recover) as mode:
        lists = [("distributed", home / DIST_DIR), ("local", home)] if mode == "user" else [("distributed", home)]
        texts = [_list_texts(folder, recover) for _, folder in lists]
    meta, sources, routes = {}, [], []
    seen_sources, seen_skills, seen_routes = set(), set(), set()
    for (registry, folder), found in zip(lists, texts):
        list_meta, index, list_routes = _parse_list(folder, mode, found)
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
    overrides = resolve_overrides(read_overrides(home, mode), [s["id"] for _, s in sources], seen_skills)
    reg = _apply_overrides(Registry(mode, meta, sources, routes, overrides, frozenset()))
    return reg if include_disabled else drop_disabled(reg)


def _apply_overrides(reg: Registry) -> Registry:
    """우선순위를 바꾸고 꺼진 스킬을 표시한다. 스킬은 아직 빼지 않는다."""
    priority = {id_key(i): value for i, value in reg.overrides.priority.items()}
    off_sources = {id_key(i) for i in reg.overrides.disabled_sources}
    off_skills = {id_key(i) for i in reg.overrides.disabled_skills}
    sources, changed, disabled = [], {}, set()
    for registry, src in reg.sources:
        source_id = id_key(src["id"])
        if source_id in priority:
            src = {**src, "priority": priority[source_id]}
        skills = []
        for sk in src["skills"]:
            key = id_key(str(sk.get("id")))
            value = priority.get(key, src.get("priority", 0))
            skills.append({**sk, "priority": value})
            if key in priority or source_id in priority:
                changed[key] = value
            if source_id in off_sources or key in off_skills:
                disabled.add(key)
        sources.append((registry, {**src, "skills": skills}))
    routes = []
    for registry, route in reg.routes:
        key = id_key(str(route.get("id")))
        routes.append((registry, {**route, "priority": changed[key]} if key in changed else route))
    return reg._replace(sources=sources, routes=routes, disabled=frozenset(disabled))


def drop_disabled(reg: Registry) -> Registry:
    """load_registry()가 돌려준 목록에서 꺼진 스킬을 뺀 새 목록을 돌려준다. 받은 값은 바꾸지 않는다.

    꺼진 source는 항목째 빼고, 꺼진 스킬은 sources[]의 skills, routes, 남은 스킬의 see_also에서 뺀다. overrides와
    disabled는 그대로 남긴다.
    """
    def on(value) -> bool:
        return id_key(str(value)) not in reg.disabled

    def kept(sk: dict) -> dict:
        return {**sk, "see_also": [i for i in sk["see_also"] if on(i)]} if sk.get("see_also") else sk

    off_sources = {id_key(i) for i in reg.overrides.disabled_sources}
    sources = [(registry, {**src, "skills": [kept(sk) for sk in src["skills"] if on(sk.get("id"))]})
               for registry, src in reg.sources if id_key(src["id"]) not in off_sources]
    return reg._replace(sources=sources, routes=[(registry, r) for registry, r in reg.routes if on(r.get("id"))])


def parse_frontmatter(text: str) -> dict:
    """SKILL.md 앞머리의 frontmatter를 읽는다. BOM으로 시작하는 파일도 읽으며, 없으면 빈 딕셔너리다."""
    text = text.removeprefix("\ufeff")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        data = parse_yaml(text[3:end], CloneLoader)
    except (ValueError, yaml.YAMLError):
        # 따옴표 없는 콜론 등으로 YAML이 깨졌거나 PyYAML이 바꾸지 못하는 값(없는 날짜 등)이 있는 frontmatter:
        # key: value 한 줄씩 읽는다.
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
    """include glob 합집합에서 exclude glob 합집합을 뺀 SKILL.md를 정렬해 고른다. 경고 문구 목록도 돌려준다.

    폴더, 다른 이름의 파일, 깨진 링크, 실제 경로가 root 밖인 파일은 어느 glob에도 걸리지 않은 것으로 본다.
    """
    def skill_files(pattern: str) -> set[Path]:
        try:
            return {p for p in root.glob(pattern) if p.name == "SKILL.md" and is_file_in(p, root)}
        except (IndexError, ValueError, NotImplementedError):  # pathlib이 받지 않는 glob(".", "**foo" 등). 예외는 버전마다 다르다.
            return set()

    included = {p for pattern in includes for p in skill_files(pattern)}
    excluded = set()
    problems = []
    for pattern in excludes:
        hits = skill_files(pattern)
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


REMOTE_CHECK_TIMEOUT = 30  # 초. 원격 확인(ls-remote)
LIST_FETCH_TIMEOUT = 120  # 초. 배포 목록 받기
CLONE_FETCH_TIMEOUT = 300  # 초. clone 받기
GIT_STOP_GRACE = 2  # 초. git이 잠금 파일을 정리하도록 SIGTERM 뒤 SIGKILL까지 기다리는 시간


class GitTimeout(subprocess.CalledProcessError):
    """git이 제한 시간 안에 끝나지 않아 중단했다. str()과 git_error()는 "시간 초과: ..." 한 줄이다.

    CalledProcessError이므로 git 실패를 처리하는 기존 except 절에 그대로 걸린다. 시간 초과만 다르게 다루려면 이
    예외를 먼저 잡는다.
    """

    def __init__(self, cmd: list[str], seconds: float):
        super().__init__(-signal.SIGTERM, cmd)
        self.seconds = seconds

    def __str__(self) -> str:
        # 주소에는 인증 값이 들어 있을 수 있으므로 하위 명령 이름만 적는다.
        return f"시간 초과: git {self.cmd[1]} 가 {self.seconds}초 안에 끝나지 않아 중단함"


def _stop_group(process: subprocess.Popen) -> None:
    """git과 그 자식(git-remote-https, ssh 등)을 모두 끝낸다. 자식이 남으면 물려받은 출력을 계속 잡고 있다."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(GIT_STOP_GRACE)
    except (OSError, subprocess.TimeoutExpired):
        pass
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass


def _run_git(args: tuple[str, ...], cwd: Path | None, timeout: float | None, text: bool) -> subprocess.CompletedProcess:
    cmd = ["git", *args]
    if timeout is None:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=text)
    # 새 세션으로 실행해야 자식까지 한 그룹으로 끝낼 수 있다. 터미널의 Ctrl-C는 직접 받지 못하므로 여기서 끝낸다.
    with subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=text,
                          start_new_session=True) as process:
        try:
            out, err = process.communicate(timeout=timeout)
        except BaseException as e:
            if process.returncode is None:
                _stop_group(process)
            if isinstance(e, subprocess.TimeoutExpired):
                raise GitTimeout(cmd, timeout) from None
            raise
    return subprocess.CompletedProcess(cmd, process.returncode, out, err)


def git(*args: str, cwd: Path | None = None, timeout: float | None = None) -> str:
    """git을 실행해 앞뒤 공백을 뺀 stdout을 돌려준다. 실패하면 CalledProcessError, git이나 cwd가 없으면 OSError다.

    timeout(초)을 주면 그 안에 끝나지 않은 git과 자식 프로세스를 모두 끝내고 GitTimeout을 낸다. 이때 git은 터미널과
    분리된 세션에서 실행되므로 암호를 묻지 못하고 바로 실패한다. 주지 않으면 끝날 때까지 기다린다.
    """
    done = _run_git(args, cwd, timeout, text=True)
    done.check_returncode()
    return done.stdout.strip()


def ignore_attributes(clone: Path) -> None:
    """clone을 풀 때 저장소의 .gitattributes가 파일 내용을 바꾸지 못하게 한다.

    줄바꿈, 인코딩, filter(LFS 포함) 변환을 끄지 않으면 검사한 내용과 작업 트리의 내용이 달라질 수 있다.
    .git/info/attributes는 저장소 안의 어떤 속성 파일보다 우선한다.
    """
    info = clone / ".git" / "info"
    info.mkdir(exist_ok=True)
    (info / "attributes").write_text("* -text !eol !filter !ident !working-tree-encoding\n", encoding="utf-8")
    # git은 파일의 시각과 크기가 index의 기록과 같으면 다시 쓰지 않으므로, 앞서 .gitattributes를 적용해 풀어 둔 내용이 남는다.
    # index의 시각을 과거로 돌려 모든 파일의 내용을 비교하게 한다.
    index = clone / ".git" / "index"
    if index.exists():
        os.utime(index, (1, 1))


def unpack(clone: Path, commit: str) -> None:
    """clone의 HEAD와 추적 파일을 commit의 내용 그대로 맞춘다. 로컬 변경은 버린다."""
    ignore_attributes(clone)
    # .git이 손상된 clone에서 git이 상위 폴더의 저장소를 바꾸지 않게 한다. fsmonitor가 켜져 있으면 git이 파일의 내용을 비교하지 않는다.
    git("--git-dir=.git", "-c", "core.fsmonitor=false", "reset", "--hard", commit, cwd=clone)


def git_error(e: subprocess.CalledProcessError) -> str:
    """git 오류 출력에서 fatal:, error: 줄을 한 줄로 모은다. 없으면 마지막 줄을 쓴다. GitTimeout은 시간 초과 문구다."""
    lines = (e.stderr or "").strip().splitlines()
    fatal = [line for line in lines if line.startswith(("fatal:", "error:"))]
    return " ".join(fatal or lines[-1:]) or str(e)


def git_ok(*args: str, cwd: Path | None = None, timeout: float | None = None) -> bool:
    """git이 종료 코드 0으로 끝났는지 본다. timeout을 넘기면 git()과 같이 모두 끝내고 거짓이다."""
    try:
        return _run_git(args, cwd, timeout, text=False).returncode == 0
    except GitTimeout:
        return False
