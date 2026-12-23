# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""표준 입력의 JSON으로 시안 폴더에 비교 페이지를 만든다."""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "compare.html"
START = b'<!-- DRAFTS-DATA START -->\n<script type="application/json" id="drafts-data">\n'
END = b"\n</script>\n<!-- DRAFTS-DATA END -->"


def is_compare_page(page: Path) -> bool:
    """링크나 폴더가 아닌 파일에 데이터 영역의 시작과 끝 표지가 각각 한 번 있는지 본다."""
    if page.is_symlink() or not page.is_file():
        return False
    html = page.read_bytes().replace(b"\r\n", b"\n")
    return html.count(START) == 1 and html.count(END) == 1


def replace_page(page: Path, html: bytes) -> None:
    """같은 폴더의 임시 파일에 다 쓴 뒤 이름을 바꾼다. 실패하면 기존 페이지가 그대로 남는다."""
    fd, temp = tempfile.mkstemp(prefix=".tmp-compare-", dir=page.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(html)
        shutil.copymode(page, temp)
        os.replace(temp, page)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def render(folder: Path, data: object, overwrite: bool) -> Path:
    if not isinstance(data, dict) or not all(
        isinstance(data.get(key), str) and data[key] for key in ("lang", "title")
    ):
        raise ValueError("lang과 title이 필요합니다.")
    drafts = data.get("drafts")
    if not isinstance(drafts, list) or len(drafts) < 2:
        raise ValueError("비교할 시안이 둘 이상이어야 합니다.")
    for draft in drafts:
        if (
            not isinstance(draft, dict)
            or not all(isinstance(draft.get(key), str) for key in ("letter", "name", "concept", "path"))
            or draft.get("kind") not in ("screen", "image", "link")
            or not isinstance(draft.get("skills"), list)
            or not all(isinstance(skill, str) for skill in draft["skills"])
        ):
            raise ValueError("시안에 letter, name, concept, path, kind, skills를 올바르게 적어야 합니다.")
        raw = draft["path"]
        path = PurePosixPath(raw)
        target = (folder / path).resolve()
        if path.is_absolute() or ".." in path.parts or "\\" in raw or (
            not target.is_relative_to(folder) or not target.is_file() or target == folder / "index.html"
        ):
            raise ValueError(f"시안 폴더 안의 파일 경로가 아닙니다: {raw!r}")
        draft["path"] = quote(path.as_posix(), safe="/")

    template = TEMPLATE.read_bytes()
    newline = b"\r\n" if b"\r\n" in template else b"\n"
    start_marker, end_marker = (marker.replace(b"\n", newline) for marker in (START, END))
    prefix, start, rest = template.partition(start_marker)
    _, end, suffix = rest.partition(end_marker)
    if not (start and end) or template.count(start_marker) != 1 or template.count(end_marker) != 1:
        raise ValueError("비교 틀의 데이터 영역을 찾을 수 없습니다.")
    # JSON 문자열이 HTML의 script 요소를 닫지 못하게 한다.
    payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).replace("<", "\\u003c")
    html = prefix + start + payload.encode("utf-8").replace(b"\n", newline) + end + suffix
    page = folder / "index.html"
    if overwrite and os.path.lexists(page):
        if not is_compare_page(page):
            raise ValueError(f"기존 파일이 이 스크립트가 만든 비교 페이지가 아니어서 덮어쓰지 않습니다: {page}")
        replace_page(page, html)
    else:
        with page.open("xb") as output:
            output.write(html)
    return page


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft_dir", type=Path)
    parser.add_argument("--overwrite", action="store_true", help="기존 index.html이 비교 페이지이면 새로 만들어 바꾼다")
    args = parser.parse_args()
    try:
        print(render(args.draft_dir.resolve(), json.load(sys.stdin.buffer), args.overwrite))
    except (OSError, RuntimeError, ValueError) as error:
        print(f"비교 페이지를 만들지 못했습니다: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
