"""시안 비교 페이지 생성: 틀 보존, JSON 인코딩, 기존 파일 보호."""

import json
import re

from tests.helpers import PLUGIN, ScriptTestCase, run_script

SKILL = PLUGIN / "skills" / "using-design-skills"
SCRIPT = SKILL / "scripts" / "render_compare.py"
TEMPLATE = SKILL / "assets" / "compare.html"
DATA = rb'(<script type="application/json" id="drafts-data">\r?\n)(.*?)(\r?\n</script>)'


class RenderCompareTest(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.drafts = self.tmp / "two drafts"
        self.drafts.mkdir()
        self.data = {"lang": "en", "title": "Compare </ScRiPt><b>text</b>", "drafts": []}
        for letter in ("a", "b"):
            path = f"{letter}/demo #1.html"
            (self.drafts / letter).mkdir()
            (self.drafts / path).write_text("<p>Draft</p>", encoding="utf-8")
            self.data["drafts"].append({
                "letter": letter, "name": letter, "concept": "A draft",
                "skills": ["style: example/fixture/visual"], "kind": "screen", "path": path,
            })
        self.page = self.drafts / "index.html"

    def render(self, script=SCRIPT):
        return run_script(script, self.drafts, env=self.env, input_text=json.dumps(self.data))

    def test_installed_script_only_changes_json_and_preserves_existing_page(self):
        install = self.tmp / "plugin cache"
        install.symlink_to(PLUGIN, target_is_directory=True)
        first = self.render(install / SCRIPT.relative_to(PLUGIN))
        self.assertEqual(first.code, 0, first.err)
        self.assertEqual(first.out.strip(), str(self.page))
        page = self.page.read_bytes()
        match = re.search(DATA, page, re.S)
        assert match is not None
        data = json.loads(match[2])
        self.assertEqual(data["title"], self.data["title"])
        self.assertNotIn(b"<", match[2])
        self.assertEqual([draft["path"] for draft in data["drafts"]],
                         ["a/demo%20%231.html", "b/demo%20%231.html"])
        self.assertEqual(re.sub(DATA, rb"\1\3", page, flags=re.S),
                         re.sub(DATA, rb"\1\3", TEMPLATE.read_bytes(), flags=re.S))
        self.data["title"] = "Do not overwrite"
        self.assertEqual(self.render().code, 1)
        self.assertEqual(self.page.read_bytes(), page)

    def test_crlf_template_keeps_its_line_endings(self):
        skill = self.tmp / "installed-skill"
        (skill / "assets").mkdir(parents=True)
        (skill / "scripts").mkdir()
        script = skill / "scripts" / SCRIPT.name
        script.write_bytes(SCRIPT.read_bytes())
        template = TEMPLATE.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        (skill / "assets" / TEMPLATE.name).write_bytes(template)
        result = self.render(script)
        self.assertEqual(result.code, 0, result.err)
        page = self.page.read_bytes()
        self.assertNotIn(b"\n", page.replace(b"\r\n", b""))
        self.assertEqual(re.sub(DATA, rb"\1\3", page, flags=re.S),
                         re.sub(DATA, rb"\1\3", template, flags=re.S))

    def test_outside_or_missing_draft_does_not_create_page(self):
        outside = self.tmp / "outside.html"
        outside.write_text("outside", encoding="utf-8")
        (self.drafts / "a" / "linked.html").symlink_to(outside)
        for path in ("../outside.html", "a/linked.html", "a/missing.html"):
            with self.subTest(path=path):
                self.data["drafts"][0]["path"] = path
                result = self.render()
                self.assertEqual(result.code, 1)
                self.assertIn(path, result.err)
                self.assertFalse(self.page.exists())
