"""사용자 목록 meta.yaml을 줄 단위로 고치는 공용 모듈이다. 주석과 서식을 지키려고 YAML로 다시 쓰지 않는다.

단독 실행용이 아니며 PEP 723 헤더가 없다. import 순서의 규칙은 common.py와 같다.
"""

import yaml

from common import id_key


def _top_blocks(lines: list[str]) -> dict[str, tuple[int, int]]:
    """최상위 키마다 (시작 줄, 끝 줄 다음)을 돌려준다. 블록 끝의 빈 줄과 주석 줄은 다음 블록 몫으로 둔다."""
    starts = [(i, ln.split(":", 1)[0]) for i, ln in enumerate(lines)
              if ln[:1].isalpha() and ":" in ln and not ln.startswith("#")]
    blocks = {}
    for n, (i, key) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        while end > i + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
            end -= 1
        blocks[key] = (i, end)
    return blocks


def _drop_sources(lines: list[str], a: int, b: int, drop: set[str]) -> bool:
    """sources 블록 lines[a:b]에서 id(소문자)가 drop에 있는 항목을 바로 위 주석 줄과 함께 제자리에서 뺀다.

    뺀 항목이 있으면 참을 돌려준다.
    """
    dashes = [i for i in range(a + 1, b) if lines[i].lstrip().startswith("- ")]
    indent = len(lines[dashes[0]]) - len(lines[dashes[0]].lstrip()) if dashes else 0
    items = [i for i in dashes if len(lines[i]) - len(lines[i].lstrip()) == indent]
    cut: set[int] = set()
    for n, i in enumerate(items):
        end = items[n + 1] if n + 1 < len(items) else b
        while end > i + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
            end -= 1
        item = yaml.safe_load("".join(lines[i:end])) or [{}]
        if id_key(str((item[0] or {}).get("id"))) not in drop:
            continue
        start = i
        while start > a + 1 and lines[start - 1].lstrip().startswith("#"):
            start -= 1
        if start > a + 1 and not lines[start - 1].strip():
            start -= 1
        cut.update(range(start, end))
    if not cut:
        return False
    kept = [ln for k, ln in enumerate(lines[a + 1:b], a + 1) if k not in cut]
    while kept and not kept[0].strip():
        kept.pop(0)
    if not any(ln.lstrip().startswith("- ") for ln in kept):
        kept = []
        lines[a] = "sources: []\n"
    lines[a + 1:b] = kept
    return True


def edit_meta_text(text: str, dist_text: str, drop: set[str]) -> str:
    """사용자 목록 meta.yaml 원문을 줄 단위로 고친다. 주석과 서식은 그대로 둔다.

    category_groups 블록은 배포 사본 원문으로 바꾸고, id(소문자)가 drop에 있는 source 항목을 바로 위 주석 줄과 함께 뺀다.
    """
    lines = text.splitlines(keepends=True)
    dist_lines = dist_text.splitlines(keepends=True)
    blocks, dist_blocks = _top_blocks(lines), _top_blocks(dist_lines)
    if "sources" in blocks and blocks["sources"][1] > blocks["sources"][0] + 1:
        if _drop_sources(lines, *blocks["sources"], drop):
            blocks = _top_blocks(lines)
    if "category_groups" in dist_blocks:
        da, db = dist_blocks["category_groups"]
        new_block = dist_lines[da:db]
        if "category_groups" in blocks:
            a, b = blocks["category_groups"]
            lines[a:b] = new_block
        else:
            lines += ["\n", *new_block]
    return "".join(lines)
