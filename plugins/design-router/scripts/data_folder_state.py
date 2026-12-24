"""데이터 폴더 잠금, 배포 사본 교체, 생성 파일 쌍의 기록과 복구를 맡는다."""

import fcntl
import json
import os
import shutil
import stat
import tempfile
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import NamedTuple

GENERATED_FILES = ("index.yaml", "routes.yaml")
TRANSACTION_MARKER = ".tmp-sync-transaction"
TRANSACTION_PREFIX = ".tmp-sync-"
DIST_DIR = ".distributed"
DIST_STAGE_PREFIX = ".tmp-dist-"
_HELD: dict[tuple[int, int], bool] = {}  # 이 프로세스가 잠근 폴더: 공유 잠금인가


def home_mode(home: Path) -> str:
    """배포 사본 .distributed/가 있으면 사용자 모드 "user", 없으면 작성자 모드 "author"다.

    잠금 아래에서 판정하고 중단된 교체를 되돌리므로, 다른 프로세스가 배포 사본을 교체하는 동안에도 작성자 모드로
    보지 않는다. 돌아온 뒤에는 잠금이 없다. 판정한 모드에 따라 .distributed/의 파일을 경로로 읽을 때는 그 사이에
    사본이 바뀌지 않도록 locked_home() 안에서 읽는다. 폴더가 없거나 읽기 전용일 때의 동작은 locked_home()과 같다.
    """
    with locked_home(home) as mode:
        return mode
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
