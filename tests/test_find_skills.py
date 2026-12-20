"""find_skills.py: groups, search, show, 종료 코드, 사용자 모드."""

import shutil

from tests.helpers import (DATA_HOME, FIND_SKILLS, ScriptTestCase, copy_tree, init_repo, load_yaml, make_home, skill_md, sync,
                           write_yaml)

GROUPS = {"ui": ["ui", "web"], "motion": ["motion"], "general": ["general"]}
TABLE = ("| Command | Description |\n|---|---|\n| `polish` | Polish the UI. |\n"
         "| `craft` | Deprecated alias. |\n| `audit` | Audit things. |\n")
SOURCES = {
    "acme/alpha": {
        "skills/button/SKILL.md": skill_md("button", "Make buttons. Extra."),
        "skills/button/demo/preview.jpg": b"jpg",
        "skills/card/SKILL.md": skill_md("card", "Card layouts with Button slots."),
        "skills/polisher/SKILL.md": skill_md("polisher", "Polisher.", body=TABLE),
        "skills/quiet/SKILL.md": skill_md("quiet", "Quiet manual skill.", "disable-model-invocation: true"),
        # 요약은 첫 문장뿐이라 뒤 문장의 추천 관계는 search 결과를 바꾸지 않는다.
        "skills/shared/SKILL.md": skill_md("shared", "Alpha shared. Pair with `quiet` and `polisher`.",
                                           body="Set ALPHA_API_KEY first.\n"),
    },
    "beta/tools": {
        "skills/helper/SKILL.md": skill_md("helper", "General button helper."),
        "skills/shared/SKILL.md": skill_md("shared", "Shared tool."),
    },
    "gamma/move": {"skills/spin/SKILL.md": skill_md("spin", "Spin buttons around.")},
}
META = {
    "version": 1,
    "category_groups": GROUPS,
    "sources": [
        {"id": "acme/alpha", "url": "u", "include": ["skills/*/SKILL.md"], "category": "ui"},
        {"id": "beta/tools", "url": "u", "include": ["skills/*/SKILL.md"], "category": "general", "priority": 5},
        {"id": "gamma/move", "url": "u", "include": ["skills/*/SKILL.md"], "category": "motion"},
    ],
}
ALL_IDS = ["acme/alpha/button", "acme/alpha/card", "acme/alpha/polisher", "acme/alpha/quiet", "acme/alpha/shared",
           "beta/tools/helper", "beta/tools/shared", "gamma/move/spin"]


class FindSkillsCase(ScriptTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.home = cls.ctmp / "author"
        make_home(cls.home, META, SOURCES, cls.cenv)
        assert sync(cls.home, cls.cenv).code == 0
        # 사용자 모드: 배포 사본은 위 작성자 목록, 사용자 목록은 같은 id의 acme/alpha와 local/own이다.
        cls.user = cls.ctmp / "user"
        (cls.user / ".distributed").mkdir(parents=True)
        for name in ("meta.yaml", "index.yaml", "routes.yaml"):
            shutil.copyfile(cls.home / name, cls.user / ".distributed" / name)
        write_yaml(cls.user / "meta.yaml", {"version": 1, "category_groups": GROUPS, "sources": [
            {"id": "acme/alpha", "url": "u", "include": ["skills/*/SKILL.md"], "category": "ui"},
            {"id": "local/own", "url": "u", "include": ["skills/*/SKILL.md"], "category": "ui"},
        ]})
        init_repo(cls.user / "acme" / "alpha", {"skills/extra/SKILL.md": skill_md("extra", "Extra button.")}, cls.cenv)
        init_repo(cls.user / "local" / "own", {"skills/mine/SKILL.md": skill_md("mine", "My button.")}, cls.cenv)
        assert sync(cls.user, cls.cenv).code == 0

    def find(self, *args, home=None, json=True):
        return self.run_script(FIND_SKILLS, *args, "--home", home or self.home, *(["--json"] if json else []))


class GroupsTest(FindSkillsCase):
    def test_groups(self):
        r = self.find("groups")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["home"], data["mode"]), (str(self.home), "author"))
        self.assertEqual(data["groups"], [
            {"name": "ui", "categories": ["ui", "web"], "skills": 5},
            {"name": "motion", "categories": ["motion"], "skills": 1},
            {"name": "general", "categories": ["general"], "skills": 2},
        ])
        self.assertEqual((data["ungrouped"], data["total"]), (0, 8))
        human = self.find("groups", json=False).out
        self.assertIn("ui: 5 skills (ui, web)", human)
        self.assertIn("total: 8 skills", human)


class SearchTest(FindSkillsCase):
    def ids(self, *args, home=None):
        r = self.find("search", *args, home=home)
        self.assertEqual(r.code, 0, r.err)
        return [s["id"] for s in r.json()["skills"]]

    def test_default_order(self):
        data = self.find("search").json()
        self.assertEqual([s["id"] for s in data["skills"]], ALL_IDS)
        self.assertEqual((data["matched"], data["shown"]), (8, 8))
        self.assertEqual(data["query"], {"groups": [], "keywords": [], "limit": 30})
        self.assertEqual(data["skills"][0]["registry"], "distributed")

    def test_group_filter_includes_general(self):
        self.assertEqual(self.ids("--group", "ui"), ALL_IDS[:7])
        self.assertEqual(self.ids("--group", "motion"), ["beta/tools/helper", "beta/tools/shared", "gamma/move/spin"])

    def test_keyword_score_priority_order(self):
        data = self.find("search", "--keyword", "BUTTON").json()
        self.assertEqual(data["query"]["keywords"], ["button"])
        self.assertEqual([s["id"] for s in data["skills"]],
                         ["beta/tools/helper", "acme/alpha/button", "acme/alpha/card", "gamma/move/spin"])
        self.assertTrue(all(s["score"] == 1 for s in data["skills"]))
        self.assertEqual(self.ids("--keyword", "button", "--keyword", "card"),
                         ["acme/alpha/card", "beta/tools/helper", "acme/alpha/button", "gamma/move/spin"])

    def test_keyword_fields(self):
        self.assertEqual(self.ids("--keyword", "motion"), ["gamma/move/spin"])
        self.assertEqual(self.ids("--keyword", "beta/tools"), ["beta/tools/helper", "beta/tools/shared"])
        data = self.find("search", "--keyword", "audit").json()
        self.assertEqual([s["id"] for s in data["skills"]], ["acme/alpha/polisher"])
        self.assertEqual(data["skills"][0]["subcommands"], [
            {"name": "polish", "summary": "Polish the UI.", "matched": False},
            {"name": "audit", "summary": "Audit things.", "matched": True},
        ])
        self.assertEqual(self.ids("--keyword", "craft"), [])

    def test_limit(self):
        data = self.find("search", "--keyword", "button", "--limit", "2").json()
        self.assertEqual((data["matched"], data["shown"], len(data["skills"])), (4, 2, 2))
        human = self.find("search", "--keyword", "button", "--limit", "2", json=False).out
        self.assertIn("결과: 전체 4건 중 2건 표시 (--limit 2)", human)
        self.assertEqual(self.find("search", "--limit", "0").code, 2)

    def test_human_markers(self):
        out = self.find("search", "--keyword", "audit", json=False).out
        self.assertIn("하위 명령: polish, audit*", out)
        out = self.find("search", "--keyword", "quiet", json=False).out
        self.assertIn("- acme/alpha/quiet [", out)
        self.assertIn(" manual]", out)
        self.assertEqual(self.find("search", "--keyword", "quiet").json()["skills"][0]["invocation"], "manual")

    def test_unknown_group(self):
        r = self.find("search", "--group", "nope")
        self.assertEqual(r.code, 2)
        self.assertIn("nope", r.err)
        self.assertIn("ui, motion, general", r.err)

    def test_user_mode(self):
        data = self.find("search", home=self.user).json()
        self.assertEqual(data["mode"], "user")
        self.assertEqual([(s["id"], s["registry"]) for s in data["skills"]],
                         [(i, "distributed") for i in ALL_IDS] + [("local/own/mine", "local")])
        out = self.find("search", "--keyword", "mine", home=self.user, json=False).out
        self.assertIn(" local]", out)
        groups = self.find("groups", home=self.user).json()
        self.assertEqual((groups["mode"], groups["total"], groups["groups"][0]["skills"]), ("user", 9, 6))


class ShowTest(FindSkillsCase):
    def test_duplicate_ids_use_first_skill_for_search_show_and_ensure(self):
        for template, sid, name, total in (
            (self.home, "acme/alpha/button", "button", 8),
            (self.user, "local/own/mine", "mine", 9),
        ):
            with self.subTest(sid=sid):
                home = copy_tree(template, self.tmp / name)
                index = load_yaml(home / "index.yaml")
                src = next(s for s in index["sources"] if s["id"] == sid.rsplit("/", 1)[0])
                original = next(s for s in src["skills"] if s["id"] == sid)
                original["subcommands"] = [{"name": "first", "description": "First command."}]
                duplicate = {**original, "id": sid.upper(), "path": "wrong/path",
                             "description": "Second skill.",
                             "subcommands": [{"name": "second", "description": "Second command."}]}
                src["skills"].append(duplicate)
                write_yaml(home / "index.yaml", index)
                routes = load_yaml(home / "routes.yaml")
                route = next(s for s in routes["skills"] if s["id"] == sid)
                route["subcommands"] = [{"name": "first", "summary": "First command."}]
                routes["skills"].append({**route, "id": sid.upper(), "summary": "superseded-only",
                                          "subcommands": [{"name": "second", "summary": "Second command."}]})
                write_yaml(home / "routes.yaml", routes)

                shown = self.find("show", name, home=home)
                self.assertEqual(shown.code, 0, shown.err)
                skill = shown.json()["skills"][0]
                self.assertEqual(skill["id"], sid)
                self.assertEqual(skill["subcommands"][0]["routable"], True)
                self.assertEqual(skill["skill_dir"], str(home / original["path"]))
                by_id = self.find("show", sid.upper(), home=home)
                self.assertEqual(by_id.code, 0, by_id.err)
                self.assertEqual(by_id.json()["skills"][0]["skill_dir"], skill["skill_dir"])
                ensured = self.run_script(DATA_HOME, "ensure", sid, "--home", home, "--json")
                self.assertEqual(ensured.code, 0, ensured.err)
                self.assertEqual(ensured.json()["ready"][0]["skill_dir"], skill["skill_dir"])
                self.assertEqual(self.find("search", "--keyword", "superseded-only", home=home).json()["matched"], 0)
                self.assertEqual(self.find("groups", home=home).json()["total"], total)

    def test_by_id_case_insensitive(self):
        r = self.find("show", "ACME/Alpha/BUTTON")
        self.assertEqual(r.code, 0, r.err)
        s = r.json()["skills"][0]
        skill_dir = self.home / "acme" / "alpha" / "skills" / "button"
        self.assertEqual((s["id"], s["source"], s["registry"]), ("acme/alpha/button", "acme/alpha", "distributed"))
        self.assertEqual((s["skill_dir"], s["skill_md"]), (str(skill_dir), str(skill_dir / "SKILL.md")))
        self.assertIs(s["skill_md_exists"], True)
        self.assertEqual(s["preview"], str(skill_dir / "demo" / "preview.jpg"))
        self.assertIsNone(s["demo_prompt"])
        self.assertEqual(s["description"], "Make buttons. Extra.")
        self.assertEqual(r.json()["not_found"], [])
        self.assertEqual(r.json()["mode"], "author")

    def test_by_unique_name(self):
        r = self.find("show", "Spin")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.json()["skills"][0]["id"], "gamma/move/spin")

    def test_ambiguous_and_not_found(self):
        r = self.find("show", "shared", "nothing", "card")
        self.assertEqual(r.code, 1)
        data = r.json()
        self.assertEqual([s["id"] for s in data["skills"]], ["acme/alpha/card"])
        self.assertEqual([(n["query"], n["candidates"]) for n in data["not_found"]], [
            ("shared", ["acme/alpha/shared", "beta/tools/shared"]), ("nothing", []),
        ])
        out = self.find("show", "shared", json=False).out
        self.assertIn("acme/alpha/shared", out)
        self.assertIn("beta/tools/shared", out)

    def test_routable(self):
        s = self.find("show", "acme/alpha/polisher").json()["skills"][0]
        self.assertEqual([(c["name"], c["routable"]) for c in s["subcommands"]],
                         [("polish", True), ("craft", False), ("audit", True)])
        self.assertEqual(s["subcommands"][1]["description"], "Deprecated alias.")

    def test_see_also(self):
        data = self.find("show", "acme/alpha/shared", "acme/alpha/button").json()
        self.assertEqual([s["see_also"] for s in data["skills"]], [["acme/alpha/quiet", "acme/alpha/polisher"], []])
        lines = self.find("show", "acme/alpha/shared", json=False).out.splitlines()
        at = lines.index("mentions_keys: ALPHA_API_KEY")
        self.assertEqual(lines[at + 1], "see_also: acme/alpha/quiet, acme/alpha/polisher")
        self.assertNotIn("see_also", self.find("show", "acme/alpha/button", json=False).out)
        # 추천 관계는 show에만 나온다.
        for args in (["groups"], ["search"], ["search", "--keyword", "shared"]):
            for as_json in (True, False):
                self.assertNotIn("see_also", self.find(*args, json=as_json).out)

    def test_see_also_missing_in_old_index(self):
        home = copy_tree(self.home, self.tmp / "home")
        index = load_yaml(home / "index.yaml")
        for src in index["sources"]:
            for sk in src["skills"]:
                sk.pop("see_also", None)
        write_yaml(home / "index.yaml", index)
        r = self.find("show", "acme/alpha/shared", home=home)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.json()["skills"][0]["see_also"], [])
        out = self.find("show", "acme/alpha/shared", home=home, json=False).out
        self.assertIn("mentions_keys: ALPHA_API_KEY", out)
        self.assertNotIn("see_also", out)

    def test_clone_missing(self):
        home = copy_tree(self.home, self.tmp / "home")
        shutil.rmtree(home / "gamma")
        r = self.find("show", "gamma/move/spin", home=home)
        self.assertEqual(r.code, 0, r.err)
        s = r.json()["skills"][0]
        self.assertIs(s["skill_md_exists"], False)
        self.assertEqual(s["skill_md"], str(home / "gamma" / "move" / "skills" / "spin" / "SKILL.md"))

    def test_user_mode(self):
        data = self.find("show", "local/own/mine", "acme/alpha/button", "acme/alpha/extra", home=self.user).json()
        found = {s["id"]: s for s in data["skills"]}
        self.assertEqual(found["local/own/mine"]["registry"], "local")
        self.assertIs(found["local/own/mine"]["skill_md_exists"], True)
        # 같은 source id는 배포 사본이 이기므로 사용자 목록의 acme/alpha/extra는 보이지 않는다.
        self.assertEqual(found["acme/alpha/button"]["registry"], "distributed")
        self.assertIs(found["acme/alpha/button"]["skill_md_exists"], False)
        self.assertEqual([(n["query"], n["candidates"]) for n in data["not_found"]], [("acme/alpha/extra", [])])


class ErrorsTest(FindSkillsCase):
    def test_missing_folder(self):
        for cmd in ("groups", "search"):
            self.assertEqual(self.find(cmd, home=self.tmp / "none").code, 3)
        self.assertEqual(self.find("show", "x", home=self.tmp / "none").code, 3)

    def test_missing_list_file(self):
        home = copy_tree(self.home, self.tmp / "home")
        (home / "routes.yaml").unlink()
        self.assertEqual(self.find("search", home=home).code, 3)
        user = copy_tree(self.user, self.tmp / "user")
        (user / ".distributed" / "index.yaml").unlink()
        self.assertEqual(self.find("groups", home=user).code, 3)
        user2 = copy_tree(self.user, self.tmp / "user2")
        (user2 / "meta.yaml").unlink()
        self.assertEqual(self.find("search", home=user2).code, 3)

    def test_home_from_env(self):
        env = dict(self.env, DESIGN_ROUTER_HOME=str(self.home))
        r = self.run_script(FIND_SKILLS, "groups", "--json", env=env)
        self.assertEqual(r.json()["home"], str(self.home))
