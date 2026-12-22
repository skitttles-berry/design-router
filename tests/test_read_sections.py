"""규칙 문서 절 읽기: 절 범위, 코드 블록, 출력 순서와 원문 보존, 오류와 종료 코드, 실제 규칙 문서의 절."""

import re
import subprocess

from tests.helpers import PLUGIN, ScriptTestCase, write_files

SCRIPT = PLUGIN / "scripts" / "read_sections.py"
DOC = """\
# 문서

머리말

## 가

가 본문

### 가의 하위

하위 본문

## 나 (입력)

나 본문

# 다음 장

## 가

두 번째 가
"""
SECTION_GA = "## 가\n\n가 본문\n\n### 가의 하위\n\n하위 본문\n\n"
SECTION_SUB = "### 가의 하위\n\n하위 본문\n\n"
SECTION_NA = "## 나 (입력)\n\n나 본문\n\n"

# 두 스킬의 표가 쓰는 두 모양: | `문서` | "절", "절" | 과 `문서`의 "절", "절"
REF_RE = re.compile(r'`\.\./\.\./docs/([\w-]+\.md)`(?:의| \|) ("[^"\n]+"(?:, "[^"\n]+")*)')


class ReadSectionsTest(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.doc = self.tmp / "doc.md"
        self.doc.write_text(DOC, encoding="utf-8")

    def read(self, *args, code=0):
        r = self.run_script(SCRIPT, *args)
        self.assertEqual(r.code, code, r.err)
        self.assertNotIn("Traceback", r.err)
        return r

    def test_section_includes_subsections_and_stops_at_same_or_higher_level(self):
        self.assertEqual(self.read("--doc", self.doc, "가").out, f"=== doc.md :: 가 ===\n{SECTION_GA}")
        self.assertEqual(self.read("--doc", self.doc, "가의 하위").out, f"=== doc.md :: 가의 하위 ===\n{SECTION_SUB}")
        self.assertEqual(self.read("--doc", self.doc, "나 (입력)").out, f"=== doc.md :: 나 (입력) ===\n{SECTION_NA}")
        self.assertEqual(
            self.read("--doc", self.doc, "다음 장").out,
            "=== doc.md :: 다음 장 ===\n# 다음 장\n\n## 가\n\n두 번째 가\n")

    def test_hash_lines_in_code_blocks_are_not_headings(self):
        blocks = {
            "백틱": "```bash\n# 코드\n```\n",
            "물결": "~~~\n# 코드\n```\n# 코드\n~~~\n",
            "긴 울타리": "````md\n```\n# 코드\n```\n# 코드\n````\n",
            "닫는 울타리가 더 긺": "```\n# 코드\n`````\n",
            "언어 표기는 닫지 못함": "```\n```bash\n# 코드\n```\n",
            "들여쓴 울타리": "1. 항목\n\n   ```\n# 코드\n   ```\n",
        }
        text = "".join(f"## {title}\n\n{block}\n" for title, block in blocks.items())
        text += "## 문장 속 코드\n\n```한 줄``` 코드\n\n## 끝\n"
        self.doc.write_text(text, encoding="utf-8")
        expected = "".join(f"=== doc.md :: {title} ===\n## {title}\n\n{block}\n" for title, block in blocks.items())
        expected += "=== doc.md :: 문장 속 코드 ===\n## 문장 속 코드\n\n```한 줄``` 코드\n\n"
        self.assertEqual(self.read("--doc", self.doc, *blocks, "문장 속 코드").out, expected)
        r = self.read("--doc", self.doc, "코드", code=1)
        self.assertEqual(r.out, "")

    def test_several_documents_keep_the_given_order(self):
        other = self.tmp / "other.md"
        other.write_text("# 다른 문서\n\n본문\n", encoding="utf-8")
        r = self.read("--doc", self.doc, "나 (입력)", "가의 하위", "--doc", other, "--doc", self.doc, "가")
        self.assertEqual(r.out, (
            f"=== doc.md :: 나 (입력) ===\n{SECTION_NA}=== doc.md :: 가의 하위 ===\n{SECTION_SUB}"
            f"=== other.md ===\n# 다른 문서\n\n본문\n=== doc.md :: 가 ===\n{SECTION_GA}"))
        self.assertEqual(r.err, "")

    def test_missing_title_prints_found_sections_and_lists_headings(self):
        r = self.read("--doc", self.doc, "없는 절", "나 (입력)", "나", code=1)
        self.assertEqual(r.out, f"=== doc.md :: 나 (입력) ===\n{SECTION_NA}")
        lines = r.err.splitlines()
        self.assertEqual(lines[:2], [f'error: {self.doc}: 절 "없는 절" 없음', f'error: {self.doc}: 절 "나" 없음'])
        self.assertEqual(
            [ln.strip() for ln in lines[3:]], ["문서", "가", "가의 하위", "나 (입력)", "다음 장", "가"])

    def test_unreadable_documents_do_not_stop_the_others(self):
        write_files(self.tmp, {"bad.md": b"# \xff\xfe\n"})
        missing, folder, bad = self.tmp / "none.md", self.tmp, self.tmp / "bad.md"
        r = self.read("--doc", missing, "가", "--doc", folder, "--doc", bad, "가", "--doc", self.doc, "가", code=1)
        self.assertEqual(r.out, f"=== doc.md :: 가 ===\n{SECTION_GA}")
        lines = r.err.splitlines()
        self.assertEqual(len(lines), 3, r.err)
        self.assertEqual(lines[0], f"error: {missing}: 파일 없음")
        self.assertTrue(lines[1].startswith(f"error: {folder}: 읽을 수 없음"), lines[1])
        self.assertTrue(lines[2].startswith(f"error: {bad}: 읽을 수 없음"), lines[2])

    def test_usage_errors(self):
        for args in ([], ["가"], ["가", "--doc", self.doc], ["--doc"], ["--doc", self.doc, "--json"]):
            with self.subTest(args=args):
                r = self.read(*args, code=2)
                self.assertIn("usage: read_sections.py", r.err)
                self.assertEqual(r.out, "")

    def test_output_keeps_original_bytes(self):
        crlf = "# 가\r\n\r\n본문\u2028# 줄 안의 글자\r\n".encode("utf-8")
        write_files(self.tmp, {"crlf.md": crlf + "# 나\r\n끝".encode("utf-8")})
        # 로캘이 UTF-8이 아니어도 원문 바이트가 나와야 한다.
        p = subprocess.run(
            ["uv", "run", "--quiet", str(SCRIPT), "--doc", "crlf.md", "나", "가"],
            env={**self.env, "PYTHONIOENCODING": "ascii"}, cwd=self.tmp, capture_output=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, (
            "=== crlf.md :: 나 ===\n# 나\r\n끝\n=== crlf.md :: 가 ===\n".encode("utf-8") + crlf))

    def test_every_section_the_skills_point_to_can_be_read(self):
        for skill in ("managing-design-skills", "using-design-skills"):
            with self.subTest(skill=skill):
                text = (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
                rows = [ln for ln in text.splitlines() if ln.startswith("|") and "`../../docs/" in ln]
                self.assertTrue(rows)
                self.assertEqual([ln for ln in rows if not REF_RE.search(ln)], [])
                args, expected = [], []
                for name, titles in REF_RE.findall(text):
                    found = re.findall(r'"([^"]+)"', titles)
                    args += ["--doc", PLUGIN / "docs" / name, *found]
                    expected += [(name, title) for title in found]
                r = self.read(*args)
                self.assertEqual(r.err, "")
                self.assertEqual(re.findall(r"^=== (\S+) :: (.+) ===\n#+ (.+)$", r.out, re.M),
                                 [(name, title, title) for name, title in expected])
