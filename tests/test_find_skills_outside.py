"""find_skills.py search: --group과 --keyword를 함께 줄 때의 그룹 밖 후보(outside_matched, outside)."""

import shutil

from tests.helpers import FIND_SKILLS, ScriptTestCase, init_repo, make_home, skill_md, sync, write_yaml

GROUPS = {"ui": ["ui"], "motion": ["motion"], "brand": ["brand"], "general": ["general"]}
TABLE = "| Command | Description |\n|---|---|\n| `wobble` | Wobble things. |\n| `calm` | Calm down. |\n"
MANY = {f"skills/m{i:02d}/SKILL.md": skill_md(f"m{i:02d}", f"Zap motion {i}.") for i in range(1, 13)}
MANY["skills/m12/SKILL.md"] = skill_md("m12", "Zap motion with spark.")
SOURCES = {
    "acme/ui": {
        "skills/button/SKILL.md": skill_md("button", "Zap buttons."),
        "skills/plain/SKILL.md": skill_md("plain", "Plain ui."),
    },
    "gen/tools": {"skills/helper/SKILL.md": skill_md("helper", "Zap helper odd.")},
    "move/many": MANY,
    "brand/kit": {
        "skills/logo/SKILL.md": skill_md("logo", "Zap logo."),
        "skills/quiet/SKILL.md": skill_md("quiet", "Zap quiet manual.", "disable-model-invocation: true"),
    },
    "loose/misc": {"skills/odd/SKILL.md": skill_md("odd", "Zap odd.", body=TABLE)},
}
META = {
    "version": 1,
    "category_groups": GROUPS,
    "sources": [
        {"id": "acme/ui", "url": "u", "include": ["skills/*/SKILL.md"], "category": "ui"},
        {"id": "gen/tools", "url": "u", "include": ["skills/*/SKILL.md"], "category": "general", "priority": 5},
        {"id": "move/many", "url": "u", "include": ["skills/*/SKILL.md"], "category": "motion"},
        {"id": "brand/kit", "url": "u", "include": ["skills/*/SKILL.md"], "category": "brand", "priority": 3},
        {"id": "loose/misc", "url": "u", "include": ["skills/*/SKILL.md"], "category": "misc"},
    ],
}
MOTION = [f"move/many/m{i:02d}" for i in range(1, 13)]


class OutsideCase(ScriptTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.home = cls.ctmp / "author"
        make_home(cls.home, META, SOURCES, cls.cenv)
        assert sync(cls.home, cls.cenv).code == 0
        cls.user = cls.ctmp / "user"
        (cls.user / ".distributed").mkdir(parents=True)
        for name in ("meta.yaml", "index.yaml", "routes.yaml"):
            shutil.copyfile(cls.home / name, cls.user / ".distributed" / name)
        write_yaml(cls.user / "meta.yaml", {"version": 1, "category_groups": GROUPS, "sources": [
            {"id": "local/own", "url": "u", "include": ["skills/*/SKILL.md"], "category": "motion"},
        ]})
        init_repo(cls.user / "local" / "own", {"skills/mine/SKILL.md": skill_md("mine", "My zap mine.")}, cls.cenv)
        assert sync(cls.user, cls.cenv).code == 0

    def search(self, *args, home=None, json=True):
        r = self.run_script(FIND_SKILLS, "search", *args, "--home", home or self.home, *(["--json"] if json else []))
        self.assertEqual(r.code, 0, r.err)
        return r.json() if json else r.out

    def test_group_and_keyword(self):
        data = self.search("--group", "ui", "--keyword", "zap")
        self.assertEqual([s["id"] for s in data["skills"]], ["gen/tools/helper", "acme/ui/button"])
        self.assertEqual((data["matched"], data["shown"]), (2, 2))
        self.assertEqual(data["outside_matched"], 15)
        self.assertEqual([s["id"] for s in data["outside"]],
                         ["brand/kit/logo", "brand/kit/quiet"] + MOTION[:8])
        self.assertEqual(list(data["outside"][0]), list(data["skills"][0]))
        self.assertEqual(data["outside"][0]["registry"], "distributed")
        self.assertEqual(data["outside"][1]["invocation"], "manual")
        self.assertEqual(list(data)[-2:], ["outside_matched", "outside"])

    def test_score_order(self):
        data = self.search("--group", "ui", "--keyword", "zap", "--keyword", "spark")
        self.assertEqual([(s["id"], s["score"]) for s in data["outside"][:3]],
                         [("move/many/m12", 2), ("brand/kit/logo", 1), ("brand/kit/quiet", 1)])
        self.assertEqual(len(data["outside"]), 10)

    def test_limit_does_not_cap_outside(self):
        data = self.search("--group", "ui", "--keyword", "zap", "--limit", "1")
        self.assertEqual((data["shown"], data["outside_matched"], len(data["outside"])), (1, 15, 10))

    def test_group_only_or_keyword_only(self):
        for args in (("--group", "ui"), ("--keyword", "zap"), ()):
            data = self.search(*args)
            self.assertEqual((data["outside_matched"], data["outside"]), (0, []), args)

    def test_ungrouped_and_subcommands(self):
        data = self.search("--group", "ui", "--keyword", "wobble")
        self.assertEqual(data["skills"], [])
        self.assertEqual(data["outside_matched"], 1)
        odd = data["outside"][0]
        self.assertEqual((odd["id"], odd["group"], odd["category"]), ("loose/misc/odd", None, "misc"))
        self.assertEqual(odd["subcommands"], [
            {"name": "wobble", "summary": "Wobble things.", "matched": True},
            {"name": "calm", "summary": "Calm down.", "matched": False},
        ])

    def test_multiple_groups_and_general_excluded(self):
        data = self.search("--group", "ui", "--group", "motion", "--keyword", "zap")
        self.assertEqual(data["matched"], 14)
        self.assertEqual([s["id"] for s in data["outside"]], ["brand/kit/logo", "brand/kit/quiet", "loose/misc/odd"])
        data = self.search("--group", "brand", "--keyword", "odd")
        self.assertEqual([s["id"] for s in data["skills"]], ["gen/tools/helper"])
        self.assertEqual([s["id"] for s in data["outside"]], ["loose/misc/odd"])

    def test_human(self):
        out = self.search("--group", "ui", "--keyword", "zap", json=False)
        head, _, tail = out.partition("그룹 밖 후보: 전체 15건 중 10건 표시\n")
        self.assertIn("- acme/ui/button [", head)
        self.assertNotIn("brand/kit", head)
        self.assertTrue(tail.startswith("- brand/kit/logo [group=brand category=brand priority=3 score=1]\n"), tail)
        self.assertIn("- brand/kit/quiet [group=brand category=brand priority=3 score=1 manual]", tail)
        out = self.search("--group", "ui", "--group", "motion", "--keyword", "zap", json=False)
        self.assertIn("\n그룹 밖 후보: 3건\n", out)
        out = self.search("--group", "ui", "--keyword", "wobble", json=False)
        self.assertIn("그룹 밖 후보: 1건\n- loose/misc/odd [group=- category=misc priority=0 score=1]\n", out)
        self.assertIn("  하위 명령: wobble*, calm", out)
        for args in (("--group", "ui", "--keyword", "plain"), ("--keyword", "zap"), ("--group", "ui")):
            self.assertNotIn("그룹 밖 후보", self.search(*args, json=False), args)

    def test_user_mode(self):
        data = self.search("--group", "ui", "--keyword", "mine", home=self.user)
        self.assertEqual(data["mode"], "user")
        self.assertEqual([(s["id"], s["registry"]) for s in data["outside"]], [("local/own/mine", "local")])
        data = self.search("--group", "ui", "--keyword", "odd", home=self.user)
        self.assertEqual([(s["id"], s["registry"]) for s in data["outside"]], [("loose/misc/odd", "distributed")])
        out = self.search("--group", "ui", "--keyword", "mine", home=self.user, json=False)
        self.assertIn("그룹 밖 후보: 1건\n- local/own/mine [group=motion category=motion priority=0 score=1 local]", out)
