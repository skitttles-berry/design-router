"""배포 source의 일부 clone(기록된 커밋, 필요한 폴더만)을 준비하는 공용 모듈이다. data_home.py의 ensure가 쓴다.

단독 실행용이 아니며 PEP 723 헤더가 없다. import 순서의 규칙은 common.py와 같다.
"""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from common import git, git_error, git_ok, warn

REF_RE = re.compile(r"\]\((\.\./[^)\s#?]+)|`(\.\./[^`\s]+)`")


def skill_refs(home: Path, source: str, path: str) -> list[str]:
    """SKILL.md가 링크나 코드 표기로 가리키는 스킬 폴더 밖 파일을 저장소 최상위 기준 경로로 돌려준다.

    확장자가 있는 파일만 따르고 폴더와 저장소 밖을 가리키는 참조는 버린다. 따라간 파일 속의 참조는 따르지 않는다.
    """
    try:
        text = (home / path / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rel_dir = os.path.relpath(path, source)
    refs = set()
    for match in REF_RE.finditer(text):
        target = os.path.normpath(os.path.join(rel_dir, match.group(1) or match.group(2)))
        if target != ".." and not target.startswith("../") and os.path.splitext(target)[1]:
            refs.add(Path(target).as_posix())
    return sorted(refs)


def reachable(url: str) -> bool:
    return git_ok("ls-remote", url, "HEAD")


def fetch_commit(repo: Path, commit: str) -> None:
    if not git_ok("cat-file", "-e", f"{commit}^{{commit}}", cwd=repo):
        git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit, cwd=repo)


def new_partial_clone(home: Path, dest: Path, url: str, commit: str, patterns: list[str]) -> None:
    """데이터 폴더 안 임시 폴더에 일부 clone을 만든 뒤 dest로 이름을 바꾼다."""
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-clone-", dir=home))
    try:
        git("clone", "-q", "--filter=blob:none", "--depth", "1", "--no-checkout", url, str(tmp / "c"))
        repo = tmp / "c"
        fetch_commit(repo, commit)
        git("sparse-checkout", "set", "--no-cone", *patterns, cwd=repo)
        git("checkout", "-q", "--detach", commit, cwd=repo)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(repo, dest)
        except OSError:
            # 다른 실행이 먼저 만들었으면 그 clone을 이어서 쓴다.
            if not (dest / ".git").exists():
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def prepare_clone(home: Path, sid: str, url: str, commit: str, paths: list[str]) -> str | None:
    """배포 source의 clone을 기록된 커밋과 필요한 경로로 맞춘다. 실패하면 건너뛸 이유를 돌려준다."""
    dest = home / sid
    patterns = sorted({f"/{p}" for p in paths})
    try:
        if not (dest / ".git").exists():
            new_partial_clone(home, dest, url, commit, patterns)
        if git_ok("config", "--bool", "core.sparseCheckout", cwd=dest) and \
                git("config", "--bool", "core.sparseCheckout", cwd=dest) == "true":
            missing = sorted(set(patterns) - set(git("sparse-checkout", "list", cwd=dest).splitlines()))
            if missing:
                git("sparse-checkout", "add", *missing, cwd=dest)
        if git("rev-parse", "HEAD", cwd=dest) != commit:
            fetch_commit(dest, commit)
            git("checkout", "-q", "--detach", commit, cwd=dest)
    except subprocess.CalledProcessError as e:
        warn(f"{sid}: {git_error(e)}")
        return "commit_unavailable" if reachable(url) else "network"
    except OSError as e:
        warn(f"{sid}: {e}")
        return "network"
    return None


def prepare_requested_sources(
    home: Path, wanted: dict[str, list[tuple[str, str, str, list[str]]]], urls: dict
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """source별 clone과 요청 스킬의 외부 참조를 준비한다."""
    failed = {}
    for source, requests in wanted.items():
        commit = requests[0][1]
        url = urls.get(source)
        if not url or not commit:
            failed[source] = "commit_unavailable"
            continue
        paths = [path for _, _, skill_path, extra_paths in requests for path in (skill_path, *extra_paths)]
        reason = prepare_clone(home, source, url, commit, paths)
        if reason:
            failed[source] = reason

    follow = {}
    for source, requests in wanted.items():
        if source in failed:
            continue
        by_skill = {}
        for sid, _, relative_path, _ in requests:
            path = str(Path(source) / relative_path)
            refs = [ref for ref in skill_refs(home, source, path) if not (home / source / ref).exists()]
            if refs:
                by_skill[sid] = refs
        if by_skill:
            follow[source] = by_skill

    for source, by_skill in follow.items():
        commit = wanted[source][0][1]
        prepare_clone(home, source, urls[source], commit, sorted({ref for refs in by_skill.values() for ref in refs}))

    followed = {}
    for source, by_skill in follow.items():
        for sid, refs in by_skill.items():
            followed[sid] = [ref for ref in refs if (home / source / ref).is_file()]
            for ref in refs:
                if ref not in followed[sid]:
                    warn(f"{sid}: SKILL.md가 가리키는 {ref} 을 받지 못했습니다")
    return failed, followed
