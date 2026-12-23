# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""규칙 문서의 절을 제목으로 골라 원문 그대로 출력한다(읽기 전용).

사용법:
    uv run read_sections.py --doc <문서 경로> ["<절 제목>"...] [--doc <문서 경로> ["<절 제목>"...]]...

제목이 없으면 문서 전체를 출력한다. 절의 범위는 docs/contracts.md의 "문서 참조 표기"를 따른다.
"""

import argparse
import re
import sys
from pathlib import Path

# 백틱 울타리의 언어 표기에는 백틱이 올 수 없다. 한 줄 안에서 닫는 코드 표기를 울타리로 보지 않게 한다.
FENCE_RE = re.compile(r"\s*(`{3,}(?=[^`]*$)|~{3,})")
HEADING_RE = re.compile(r"(#{1,6}) +(.+?)\s*$")


def headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """코드 블록 밖의 제목을 (줄 위치, 수준, 제목)으로 돌려준다."""
    found, fence = [], ""
    for i, line in enumerate(lines):
        if fence:
            # 닫는 울타리는 여는 울타리와 같은 문자로만 이루어지고 길이가 같거나 더 길다.
            mark = line.strip()
            if mark.startswith(fence) and not mark.strip(fence[0]):
                fence = ""
        elif m := FENCE_RE.match(line):
            fence = m.group(1)
        elif m := HEADING_RE.match(line):
            found.append((i, len(m.group(1)), m.group(2)))
    return found


def section(lines: list[str], heads: list[tuple[int, int, str]], title: str) -> str | None:
    """제목이 같은 첫 절의 원문을 돌려준다. 없으면 None."""
    for n, (start, level, name) in enumerate(heads):
        if name == title:
            end = next((i for i, other, _ in heads[n + 1:] if other <= level), None)
            return "".join(lines[start:end])
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="규칙 문서의 절을 제목으로 골라 원문 그대로 출력한다(읽기 전용).")
    parser.add_argument("--doc", action="append", nargs="+", required=True, metavar=("문서", "제목"),
                        help="문서 경로와 읽을 절 제목. 제목이 없으면 문서 전체. 여러 번 줄 수 있다")
    blocks, errors = [], []
    for doc, *titles in parser.parse_args().doc:
        path = Path(doc)
        try:
            # 줄바꿈 문자를 바꾸지 않아야 원문을 그대로 출력할 수 있다.
            with path.open(encoding="utf-8", newline="\n") as file:
                lines = file.readlines()
        except FileNotFoundError:
            errors.append(f"error: {doc}: 파일 없음")
            continue
        except (OSError, UnicodeDecodeError) as e:
            errors.append(f"error: {doc}: 읽을 수 없음 ({getattr(e, 'strerror', None) or e})")
            continue
        if not titles:
            blocks.append((path.name, "".join(lines)))
            continue
        heads = headings(lines)
        texts = [(title, section(lines, heads, title)) for title in titles]
        blocks += [(f"{path.name} :: {title}", text) for title, text in texts if text is not None]
        if missing := [title for title, text in texts if text is None]:
            errors += [f'error: {doc}: 절 "{title}" 없음' for title in missing]
            errors += [f"{doc}의 제목 목록:", *(f"  {name}" for _, _, name in heads)]

    out = ""
    for label, text in blocks:
        if out and not out.endswith("\n"):
            out += "\n"
        out += f"=== {label} ===\n{text}"
    # 로캘의 문자 인코딩과 관계없이 원문 바이트를 낸다.
    sys.stdout.buffer.write(out.encode("utf-8"))
    for line in errors:
        print(line, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
