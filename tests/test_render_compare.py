"""시안 비교 페이지 생성: 틀 보존, JSON 인코딩, 기존 파일 보호, 비교 페이지만 바꾸는 --overwrite."""

import json
import re

from tests.helpers import PLUGIN, ScriptTestCase, run_module, run_script, tree_files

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

    def render(self, script=SCRIPT, *options):
        return run_script(script, self.drafts, *options, env=self.env, input_text=json.dumps(self.data))

    def installed(self, template):
        """틀을 바꾼 설치본을 만들어 스크립트 경로를 돌려준다."""
        skill = self.tmp / "installed-skill"
        (skill / "assets").mkdir(parents=True)
        (skill / "scripts").mkdir()
        script = skill / "scripts" / SCRIPT.name
        script.write_bytes(SCRIPT.read_bytes())
        (skill / "assets" / TEMPLATE.name).write_bytes(template)
        return script

    def title(self):
        match = re.search(DATA, self.page.read_bytes(), re.S)
        assert match is not None
        return json.loads(match[2])["title"]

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
        template = TEMPLATE.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        result = self.render(self.installed(template))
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

    def test_overwrite_replaces_generated_page(self):
        # 표지와 같은 글자가 데이터에 있어도 데이터 영역의 표지는 하나씩이다.
        self.data["drafts"][0]["concept"] = "<!-- DRAFTS-DATA START --> </script> <!-- DRAFTS-DATA END -->"
        self.assertEqual(self.render(SCRIPT, "--overwrite").code, 0)
        self.page.chmod(0o640)
        self.data["title"] = "Second"
        files = tree_files(self.drafts)
        result = self.render(SCRIPT, "--overwrite")
        self.assertEqual((result.code, result.out.strip()), (0, str(self.page)), result.err)
        self.assertEqual(self.title(), "Second")
        self.assertEqual(self.page.stat().st_mode & 0o777, 0o640)
        self.assertEqual(tree_files(self.drafts), files)
        page = self.page.read_bytes()
        self.page.unlink()
        self.assertEqual(self.render().code, 0)
        self.assertEqual(self.page.read_bytes(), page)

    def test_overwrite_accepts_other_line_endings(self):
        crlf = self.installed(TEMPLATE.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(self.render(crlf).code, 0)
        for title, script in (("LF", SCRIPT), ("CRLF", crlf)):
            self.data["title"] = title
            result = self.render(script, "--overwrite")
            self.assertEqual((result.code, self.title()), (0, title), result.err)

    def test_overwrite_refuses_anything_but_generated_page(self):
        self.assertEqual(self.render().code, 0)
        page = self.page.read_bytes()
        start, end = b"<!-- DRAFTS-DATA START -->", b"<!-- DRAFTS-DATA END -->"
        for name, content in {
            "other page": b"<!doctype html><title>mine</title>", "empty": b"", "not text": b"\xff\xfe\x00",
            "no start": page.replace(start, b""), "no end": page.replace(end, b""),
            "two data areas": page + page[page.index(start):page.index(end) + len(end)],
        }.items():
            with self.subTest(name):
                self.page.write_bytes(content)
                result = self.render(SCRIPT, "--overwrite")
                self.assertEqual((result.code, result.out), (1, ""))
                self.assertEqual(result.err, "비교 페이지를 만들지 못했습니다: 기존 파일이 이 스크립트가 만든 비교 페이지가 "
                                             f"아니어서 덮어쓰지 않습니다: {self.page}\n")
                self.assertEqual(self.page.read_bytes(), content)

    def test_overwrite_refuses_link_and_folder(self):
        self.assertEqual(self.render().code, 0)
        real = self.tmp / "real.html"
        self.page.rename(real)
        page = real.read_bytes()
        for target in (real, self.tmp / "gone.html"):
            self.page.symlink_to(target)
            self.assertEqual(self.render(SCRIPT, "--overwrite").code, 1)
            self.assertEqual(self.page.readlink(), target)
            self.page.unlink()
        self.assertEqual(real.read_bytes(), page)
        self.assertFalse((self.tmp / "gone.html").exists())
        self.page.mkdir()
        self.assertEqual(self.render(SCRIPT, "--overwrite").code, 1)
        self.assertEqual(list(self.page.iterdir()), [])

    def test_failed_overwrite_keeps_old_page(self):
        self.assertEqual(self.render().code, 0)
        page, files = self.page.read_bytes(), tree_files(self.drafts)
        good = json.dumps(self.data)
        self.data["drafts"][0]["path"] = "a/missing.html"
        self.assertEqual(self.render(SCRIPT, "--overwrite").code, 1)
        self.assertEqual(self.page.read_bytes(), page)
        for broken in ("os.replace", "shutil.copymode"):
            with self.subTest(broken):
                r = run_module(SCRIPT.parent, f"""
import io, os, shutil, sys
import render_compare
def fail(*args):
    raise OSError("disk full")
{broken} = fail
sys.argv = ["render_compare.py", {str(self.drafts)!r}, "--overwrite"]
sys.stdin = io.TextIOWrapper(io.BytesIO({good.encode()!r}))
sys.exit(render_compare.main())
""", env=self.env)
                self.assertEqual((r.code, r.out, r.err), (1, "", "비교 페이지를 만들지 못했습니다: disk full\n"))
                self.assertEqual(self.page.read_bytes(), page)
                self.assertEqual(tree_files(self.drafts), files)
