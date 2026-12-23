"""문서 약속: 스킬 폴더와 플러그인 docs/에서 절 제목으로 가리킨 절이 대상 문서에 있고, CLAUDE.md와 AGENTS.md가 같고,
라우터가 시작할 때 읽는 분량이 상한 안에 있다.

표기는 contracts.md의 "문서 참조 표기"를 따른다: `<문서 경로>`의 "<절 제목>"(, "<절 제목>")*
"""

import re
import unittest
from pathlib import Path

from tests.helpers import PLUGIN, ROOT

DOCS = PLUGIN / "docs"
SKILLS = PLUGIN / "skills"
FENCE_RE = re.compile(r"^\s*(```|~~~)")
HEADING_RE = re.compile(r"^#{1,6} +(.+?)\s*$")
# 백틱 안의 .md 경로 바로 뒤에 `의 "`가 와야 참조로 본다. 경로에 공백이 없으므로 자리 표시 예시는 걸리지 않는다.
REF_RE = re.compile(r'`([^`\s]+\.md)`의 "([^"\n]+)"((?:, "[^"\n]+")*)')
MORE_RE = re.compile(r'"([^"\n]+)"')
START_LIMIT = 38_000  # 라우터가 시작할 때 읽는 분량의 상한(글자 수). 정의는 결정 기록 0038에 있다.
PLACEHOLDERS = {"<skill>": "skill", "<스킬 폴더>": "skill", "<플러그인>": "plugin"}


def outside_fences(text):
    """코드 블록 밖의 (줄 번호, 줄)을 돌려준다."""
    fenced = False
    for no, line in enumerate(text.splitlines(), 1):
        if FENCE_RE.match(line):
            fenced = not fenced
        elif not fenced:
            yield no, line


def headings(path):
    return {m.group(1) for _, line in outside_fences(path.read_text(encoding="utf-8")) if (m := HEADING_RE.match(line))}


def section(path, title):
    """제목 줄부터 수준이 같거나 더 높은 다음 제목 줄 전까지의 원문을 돌려준다."""
    text = path.read_text(encoding="utf-8")
    heads = [(no, line) for no, line in outside_fences(text) if HEADING_RE.match(line)]
    start, level = next((no, len(line) - len(line.lstrip("#"))) for no, line in heads if HEADING_RE.match(line).group(1) == title)
    end = next((no for no, line in heads if no > start and len(line) - len(line.lstrip("#")) <= level), None)
    return "".join(text.splitlines(keepends=True)[start - 1:end and end - 1])


def skill_dir(path):
    rel = path.relative_to(PLUGIN).parts
    return SKILLS / rel[1] if rel[0] == "skills" and len(rel) > 2 else None


def resolve(src, ref):
    """참조 경로를 실제 파일로 바꾼다. 찾지 못하면 None."""
    sdir = skill_dir(src)
    head, _, rest = ref.partition("/")
    if head in PLACEHOLDERS:
        base = sdir if PLACEHOLDERS[head] == "skill" else PLUGIN
        cands = [base / rest] if base else []
    else:
        cands = [src.parent / ref] + ([sdir / ref] if sdir else []) + ([DOCS / ref] if "/" not in ref else [])
    return next((c.resolve() for c in cands if c.is_file()), None)


def references(path):
    for no, line in outside_fences(path.read_text(encoding="utf-8")):
        for m in REF_RE.finditer(line):
            for title in [m.group(2)] + MORE_RE.findall(m.group(3)):
                yield no, m.group(1), title


def scanned_files():
    return sorted(p for d in (SKILLS, DOCS) for p in d.rglob("*.md"))


class DocReferenceTest(unittest.TestCase):
    def test_referenced_headings_exist(self):
        failures, count = [], 0
        for src in scanned_files():
            for no, ref, title in references(src):
                count += 1
                target = resolve(src, ref)
                if target is None:
                    failures.append(f"{src.relative_to(ROOT)}:{no}: 문서를 찾지 못함 `{ref}`")
                elif title not in headings(target):
                    failures.append(f"{src.relative_to(ROOT)}:{no}: `{ref}`에 제목 \"{title}\" 없음")
        self.assertGreater(count, 0)
        self.assertEqual(failures, [], "\n" + "\n".join(failures))

    def test_router_start_reading_limit(self):
        router = SKILLS / "using-design-skills"
        skill = router / "SKILL.md"
        always = {no for no, line in outside_fences(skill.read_text(encoding="utf-8")) if "(항상)" in line}
        parts = [section(resolve(skill, ref), title) for no, ref, title in references(skill) if no in always]
        self.assertGreaterEqual(len(parts), 8)
        parts += [p.read_text(encoding="utf-8") for p in (
            skill, router / "references" / "draft-flow.md", router / "references" / "running-skills.md")]
        self.assertLessEqual(sum(map(len, parts)), START_LIMIT)

    def test_parser_self_check(self):
        line = 'x `../../docs/business-rules.md`의 "수집 규칙", "분야 결정" 1번, `SKILL.md` "a", `<문서 경로>`의 "<절 제목>"'
        found = [(m.group(1), m.group(2), MORE_RE.findall(m.group(3))) for m in REF_RE.finditer(line)]
        self.assertEqual(found, [("../../docs/business-rules.md", "수집 규칙", ["분야 결정"])])
        text = "# A\n```\n# 코드\n```\n## B (c)\n"
        self.assertEqual(
            {m.group(1) for _, l in outside_fences(text) if (m := HEADING_RE.match(l))}, {"A", "B (c)"})
        ref_md = SKILLS / "managing-design-skills" / "references" / "add.md"
        self.assertEqual(resolve(ref_md, "SKILL.md"), (SKILLS / "managing-design-skills" / "SKILL.md").resolve())
        self.assertEqual(resolve(ref_md, "<skill>/../../docs/contracts.md"), (DOCS / "contracts.md").resolve())
        self.assertEqual(resolve(DOCS / "security.md", "contracts.md"), (DOCS / "contracts.md").resolve())
        self.assertIsNone(resolve(DOCS / "security.md", "<모름>/x.md"))

    def test_claude_md_equals_agents_md(self):
        self.assertEqual((ROOT / "CLAUDE.md").read_bytes(), (ROOT / "AGENTS.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
