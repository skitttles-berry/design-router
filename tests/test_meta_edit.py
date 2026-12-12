"""data_home.edit_meta_text: 사용자 목록 meta.yaml 줄 편집(중복 source 빼기, category_groups 맞춤, 주석 보존)."""

import json

from tests.helpers import PLUGIN, ScriptTestCase, run_module

DIST = "version: 1\ncategory_groups:\n  ui:\n    - web\nsources:\n  - id: d/x\n"
GROUPS = "category_groups:\n  ui:\n    - web\n"


class EditMetaTextTest(ScriptTestCase):
    def edit(self, text, drop, dist=DIST):
        code = ("import json, data_home\n"
                f"print(json.dumps(data_home.edit_meta_text({text!r}, {dist!r}, {set(drop)!r})))")
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertFalse(list(PLUGIN.rglob("__pycache__")))
        return json.loads(r.out)

    def test_drops_item_with_its_comment_and_keeps_others(self):
        text = ("# 머리 주석\nversion: 1\ncategory_groups: {}\nsources:\n"
                "  # keep 주석\n  - id: own/keep  # 줄 끝 주석\n    url: u\n"
                "\n  # dup 주석\n  - id: Dist/Dup\n    url: u\n"
                "\n  - id: own/last\n    url: u\n# 끝 주석\n")
        self.assertEqual(self.edit(text, {"dist/dup"}), (
            "# 머리 주석\nversion: 1\n" + GROUPS + "sources:\n"
            "  # keep 주석\n  - id: own/keep  # 줄 끝 주석\n    url: u\n"
            "\n  - id: own/last\n    url: u\n# 끝 주석\n"))

    def test_dropping_last_item_leaves_empty_list(self):
        text = "version: 1\n" + GROUPS + "sources:\n  # 주석\n  - id: d/x\n    url: u\n"
        self.assertEqual(self.edit(text, {"d/x"}), "version: 1\n" + GROUPS + "sources: []\n")

    def test_no_match_changes_only_groups(self):
        text = "version: 1\ncategory_groups:\n  old: []\nsources:\n  - id: own/a\n"
        self.assertEqual(self.edit(text, {"d/x"}), "version: 1\n" + GROUPS + "sources:\n  - id: own/a\n")

    def test_missing_groups_block_is_appended(self):
        self.assertEqual(self.edit("version: 1\nsources: []\n", set()), "version: 1\nsources: []\n\n" + GROUPS)

    def test_dist_without_groups_keeps_local_groups(self):
        text = "version: 1\ncategory_groups:\n  own: []\nsources: []\n"
        self.assertEqual(self.edit(text, set(), dist="version: 1\nsources: []\n"), text)
