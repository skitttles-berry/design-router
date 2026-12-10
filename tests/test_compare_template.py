"""비교 페이지 틀(assets/compare.html): 위치, 외부 주소 없음, 데이터 표시, 금지 문자(USE-6, TEST-4)."""

import json
import re
import unittest

from tests.helpers import PLUGIN

TEMPLATE = PLUGIN / "skills" / "using-design-skills" / "assets" / "compare.html"
START, END = "<!-- DRAFTS-DATA START -->", "<!-- DRAFTS-DATA END -->"


class CompareTemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = TEMPLATE.read_text(encoding="utf-8")

    def test_no_external_urls(self):
        self.assertNotRegex(self.text, r"(?i)https?:")
        self.assertNotRegex(self.text, r"""(?i)\b(?:src|href)\s*=\s*["']?\s*//""")
        self.assertNotRegex(self.text, r"""(?i)url\(\s*["']?\s*//""")
        self.assertNotIn("@import", self.text)

    def test_data_block(self):
        self.assertEqual(self.text.count(START), 1)
        self.assertEqual(self.text.count(END), 1)
        block = self.text.split(START, 1)[1].split(END, 1)[0]
        m = re.fullmatch(r'\s*<script type="application/json" id="drafts-data">(.*)</script>\s*', block, re.S)
        self.assertIsNotNone(m)
        data = json.loads(m.group(1))
        self.assertTrue({"lang", "title", "labels", "drafts"} <= data.keys())
        self.assertTrue({"draft", "skills", "open", "noPreview", "badPath"} <= data["labels"].keys())
        for d in data["drafts"]:
            self.assertEqual(set(d), {"letter", "name", "concept", "skills", "kind", "path"})
            self.assertIn(d["kind"], {"screen", "image", "link"})

    def test_no_forbidden_characters(self):
        for ch in "\u2014\u2013\u00b7":
            self.assertNotIn(ch, self.text)


if __name__ == "__main__":
    unittest.main()
