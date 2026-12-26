# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""등록하기 전의 clone을 검사해 악성 신호를 JSON으로 출력한다. 등록된 source는 sync.py가 검사한다.

git 객체를 읽으므로 작업 트리에 풀지 않은 커밋도 검사한다. --unpack이 없으면 아무것도 바꾸지 않는다.

사용법:
    uv run scan_clone.py <owner>/<repo> [--home <path>] [--commit <커밋>]            # 검사 (기본은 HEAD)
    uv run scan_clone.py <owner>/<repo> [--home <path>] --commit <커밋> --unpack     # 검토를 마친 커밋을 작업 트리에 풀기
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 공용 모듈을 import해도 플러그인 폴더에 __pycache__를 남기지 않는다.
# 스킬 폴더가 링크여도 플러그인의 scripts/를 찾도록 이 파일의 실제 위치에서 계산한다.
SCRIPTS = Path(os.path.realpath(__file__)).parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from common import git, git_error, git_ok, is_safe_clone_path, resolve_home, unpack  # noqa: E402
from meta_rules import is_source_id  # noqa: E402
from skill_scan import ScanError, scan_commit  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="등록하기 전의 clone에서 악성 신호를 찾는다.")
    ap.add_argument("clone", help="clone 경로. 상대 경로는 데이터 폴더 기준 (예: <owner>/<repo>)")
    ap.add_argument("--home", help="데이터 폴더. 생략하면 DESIGN_ROUTER_HOME, 그다음 ~/.design-router")
    ap.add_argument("--commit", default="HEAD", help="검사하거나 풀 커밋. 생략하면 HEAD")
    ap.add_argument("--unpack", action="store_true", help="검사하지 않고 --commit을 작업 트리에 푼다")
    args = ap.parse_args()
    if args.unpack and args.commit == "HEAD":
        ap.error("--unpack 은 검사한 커밋 id를 --commit 으로 지정해야 한다")

    if not is_source_id(args.clone):
        sys.exit("error: clone id 형식이 잘못됨. <owner>/<repo> 형식이어야 합니다.")
    home = resolve_home(args.home)
    clone_path = home / args.clone
    if not is_safe_clone_path(clone_path, home):
        sys.exit(f"error: {args.clone}: clone 경로 또는 git 메타데이터가 안전하지 않거나 데이터 폴더 밖임")
    clone = clone_path.resolve()
    try:
        commit = git("--git-dir=.git", "rev-parse", "--verify", f"{args.commit}^{{commit}}", cwd=clone)
        if args.unpack:
            try:
                unpack(clone, commit)
            except subprocess.CalledProcessError:
                # 풀다가 만 파일도 이 커밋의 파일로 기록해, 이전 커밋으로 되돌릴 때 git이 지우게 한다.
                git_ok("--git-dir=.git", "read-tree", commit, cwd=clone)
                raise
            out = {"clone": str(clone), "unpacked": commit}
        else:
            out = {"clone": str(clone), **scan_commit(clone, commit).as_dict()}
    except subprocess.CalledProcessError as e:
        sys.exit(f"error: {args.clone}: {git_error(e)}")
    except (ScanError, OSError) as e:
        sys.exit(f"error: {args.clone}: {e}")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
