"""common의 작은 규칙: BOM으로 시작하는 frontmatter, 쓸 수 있는 스킬 이름, 저장소 주소 비교."""

import json

from tests.helpers import PLUGIN, ScriptTestCase, run_module


class CommonRulesTest(ScriptTestCase):
    def call(self, function, args):
        code = (f"import json\nfrom common import {function}\n"
                f"print(json.dumps([{function}(*a) for a in json.loads({json.dumps(args)!r})]))")
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual(r.code, 0, r.err)
        return json.loads(r.out)

    def test_frontmatter_with_bom(self):
        text = "---\nname: foo\ndescription: Foo.\n---\nbody\n"
        broken = "---\nname: foo\ndescription: a: b: c\n---\n"
        self.assertEqual(self.call("parse_frontmatter", [["\ufeff" + text], [text], ["\ufeff" + broken], ["\ufeffbody"]]), [
            {"name": "foo", "description": "Foo."}, {"name": "foo", "description": "Foo."},
            {"name": "foo", "description": "a: b: c"}, {}])

    def test_frontmatter_with_unloadable_value(self):
        """PyYAML이 YAMLError가 아닌 예외를 내는 값이 있어도 나머지 필드를 읽는다."""
        for value in ("2026-13-45", "!!bool maybe", "!!int ''", "!!timestamp foo"):
            with self.subTest(value):
                found, = self.call("parse_frontmatter", [[f"---\nname: foo\ndate: {value}\n---\n"]])
                self.assertEqual((found["name"], sorted(found)), ("foo", ["date", "name"]))

    def test_unparsable_yaml_is_a_value_or_yaml_error(self):
        texts = ["a: [", "a: 2026-13-45", "a: !!bool x", "a: !!int ''", "a: !!timestamp foo", "[" * 5000]
        code = f"""
import yaml
from common import parse_yaml
for text in {texts!r}:
    try:
        print("loaded", parse_yaml(text))
    except (ValueError, yaml.YAMLError):
        pass
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.out), (0, ""), r.err)

    def test_usable_names(self):
        good = ["foo", "Foo Bar", "ui.kit", "...", "한국어", "a:b"]
        bad = ["", ".", "..", "a/b", "/a", "a\\b", " a", "a ", "a\n", "a\tb", "a\x00b", "a\x7fb", "a\x85b", "\u3000a"]
        self.assertEqual(self.call("is_usable_name", [[n] for n in good]), [True] * len(good))
        self.assertEqual(self.call("is_usable_name", [[n] for n in bad]), [False] * len(bad))

    def test_same_address(self):
        url = "https://github.com/a/b"
        same = [[url, url + ".git"], [url + "/", url], [url + ".git/", url], ["/tmp/x/", "/tmp/x"]]
        other = [[url, "https://github.com/A/b"], [url, "git@github.com:a/b.git"], [url, "http://github.com/a/b"],
                 [url, url + "?x"], [url, " " + url], [url, url + "git"]]
        self.assertEqual(self.call("same_address", same), [True] * len(same))
        self.assertEqual(self.call("same_address", other), [False] * len(other))
