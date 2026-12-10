"""플러그인 정의 파일과 마켓플레이스: 이름, 설명, 저장소 주소 일치, version 없음, Codex 표시 정보."""

import json
import unittest

from tests.helpers import PLUGIN, ROOT

CLAUDE = PLUGIN / ".claude-plugin" / "plugin.json"
CODEX = PLUGIN / ".codex-plugin" / "plugin.json"
MARKET = ROOT / ".claude-plugin" / "marketplace.json"
SKILL_NAMES = ("$design-router:using-design-skills", "$design-router:managing-design-skills")
FORBIDDEN = ("\u2014", "\u2013", "\u00b7")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def strings(value):
    """JSON 값 안의 모든 문자열을 돌려준다."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.claude, self.codex, self.market = load(CLAUDE), load(CODEX), load(MARKET)

    def test_same_name_description_url(self):
        self.assertEqual(self.claude["name"], self.codex["name"])
        self.assertEqual(self.claude["description"], self.codex["description"])
        url = self.codex["interface"]["websiteURL"]
        self.assertEqual(self.claude["homepage"], url)
        self.assertEqual(self.claude["repository"], url)

    def test_no_version(self):
        self.assertNotIn("version", self.claude)
        self.assertNotIn("version", self.codex)

    def test_marketplace_entry_description(self):
        entry = next(p for p in self.market["plugins"] if p["name"] == self.claude["name"])
        self.assertEqual(entry["description"], self.claude["description"])
        self.assertTrue(self.market["metadata"]["description"])

    def test_codex_interface(self):
        interface = self.codex["interface"]
        self.assertTrue(interface["displayName"].strip())
        self.assertTrue(interface["shortDescription"].strip())
        prompts = interface["defaultPrompt"]
        self.assertIsInstance(prompts, list)
        self.assertTrue(1 <= len(prompts) <= 3, prompts)
        for prompt in prompts:
            self.assertIsInstance(prompt, str)
            self.assertLessEqual(len(prompt), 128, prompt)
            self.assertTrue(any(name in prompt for name in SKILL_NAMES), prompt)

    def test_no_forbidden_characters(self):
        for data in (self.claude, self.codex, self.market):
            for text in strings(data):
                for ch in FORBIDDEN:
                    self.assertNotIn(ch, text, text)


if __name__ == "__main__":
    unittest.main()
