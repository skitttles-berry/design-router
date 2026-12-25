"""find_skills.py: groups, search, show, 종료 코드, 사용자 모드, 끈 스킬과 우선순위 설정."""

import shutil

from tests.helpers import (DATA_HOME, FIND_SKILLS, ScriptTestCase, copy_tree, init_repo, load_yaml, make_home, skill_md, sync,
                           tree_files, write_yaml)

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
        {"id": "beta/tools", "url": "u", "include": ["skills/*/SKILL.md"], "category": "general", "priority": 5,
         "search_aliases": {"skills/helper/SKILL.md": ["knowledge base", "question answering"]}},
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
        # id에 걸린 button이 앞서고, 요약에만 걸린 나머지는 priority, 기본 순서다.
        self.assertEqual([s["id"] for s in data["skills"]],
                         ["acme/alpha/button", "beta/tools/helper", "acme/alpha/card", "gamma/move/spin"])
        self.assertTrue(all(s["score"] == 1 for s in data["skills"]))
        self.assertEqual(self.ids("--keyword", "button", "--keyword", "card"),
                         ["acme/alpha/card", "acme/alpha/button", "beta/tools/helper", "gamma/move/spin"])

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

    def test_search_aliases_from_meta_yaml(self):
        self.assertEqual(self.ids("--keyword", "knowledge"), ["beta/tools/helper"])
        self.assertEqual(self.ids("--keyword", "question answering"), ["beta/tools/helper"])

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


def write_list(home, skills):
    """작성자 모드 목록을 직접 쓴다. skills는 {이름: (index 항목에 더할 필드, routes 항목에 더할 필드)}이고 source는 a/kit이다."""
    write_yaml(home / "meta.yaml", {"version": 1, "category_groups": GROUPS, "sources": []})
    write_yaml(home / "index.yaml", {"version": 2, "sources": [{"id": "a/kit", "commit": "c", "priority": 0, "skills": [
        {"id": f"a/kit/{name}", "name": name, "path": f"a/kit/{name}", "invocation": "auto", "description": "", **detail}
        for name, (detail, _) in skills.items()]}]})
    write_yaml(home / "routes.yaml", {"version": 1, "skills": [
        {"id": f"a/kit/{name}", "summary": "", "invocation": "auto", "priority": 0, **route}
        for name, (_, route) in skills.items()]})


class SearchFieldsTest(ScriptTestCase):
    """index.yaml에서 찾는 자리(description, keywords, 하위 명령의 description)와 걸린 자리의 강도."""

    def search(self, *keywords, groups=()):
        args = [a for k in keywords for a in ("--keyword", k)] + [a for g in groups for a in ("--group", g)]
        r = self.run_script(FIND_SKILLS, "search", *args, "--home", self.tmp / "home", "--json")
        self.assertEqual(r.code, 0, r.err)
        return r.json()

    def names(self, *keywords, key="skills", groups=()):
        return [s["id"].rsplit("/", 1)[1] for s in self.search(*keywords, groups=groups)[key]]

    def test_description_keywords_and_subcommand_description(self):
        tail = "Long text. " * 20 + "Adjusts kerning."
        write_list(self.tmp / "home", {
            "one": ({"description": "First. Then draws Wireframes and 한글 조판."}, {"summary": "First."}),
            "two": ({"keywords": ["Landing Page", "히어로 섹션"]}, {}),
            "three": ({"subcommands": [{"name": "tune", "description": tail},
                                       {"name": "old", "description": "Deprecated alias of zebra."}]},
                      {"subcommands": [{"name": "tune", "summary": tail[:199] + "…"}]}),
            "four": ({}, {}),  # 선택 필드가 없던 때의 항목
        })
        for keyword, found in (("wireframes", ["one"]), ("조판", ["one"]), ("landing page", ["two"]), ("LANDING", ["two"]),
                               ("히어로", ["two"]), ("kerning", ["three"]), ("zebra", []), ("deprecated", []), ("old", [])):
            with self.subTest(keyword):
                self.assertEqual(self.names(keyword), found)
        self.assertEqual(self.search("kerning")["skills"][0]["subcommands"],
                         [{"name": "tune", "summary": tail[:199] + "…", "matched": True}])
        self.assertEqual(self.search("one")["skills"][0], {
            "id": "a/kit/one", "group": None, "category": None, "invocation": "auto", "priority": 0, "summary": "First.",
            "score": 1, "mentions_keys": [], "subcommands": [], "registry": "distributed"})

    def test_strength_order(self):
        sub = {"name": "nova", "description": "x"}
        write_list(self.tmp / "home", {
            "desc": ({"description": "A nova."}, {"priority": 9}),
            "subdesc": ({"subcommands": [{"name": "s", "description": "nova"}]},
                        {"priority": 9, "subcommands": [{"name": "s", "summary": "s"}]}),
            "summary": ({}, {"summary": "Nova."}),
            "keywords": ({"keywords": ["nova"]}, {"priority": 1}),
            "category": ({}, {"category": "nova", "priority": 1}),
            "subname": ({"subcommands": [sub]}, {"subcommands": [{"name": "nova", "summary": "x"}]}),
            "subsummary": ({"subcommands": [{"name": "s", "description": "nova"}]},
                           {"subcommands": [{"name": "s", "summary": "nova"}]}),
            "nova": ({}, {"priority": -5}),
        })
        data = self.search("nova")
        self.assertEqual([s["id"].rsplit("/", 1)[1] for s in data["skills"]],
                         ["nova", "category", "summary", "subname", "subsummary", "desc", "subdesc", "keywords"])
        self.assertEqual({s["score"] for s in data["skills"]}, {1})
        self.assertEqual(self.search("nova"), data)

    def test_strength_is_strongest_place_summed_per_keyword(self):
        write_list(self.tmp / "home", {
            "alpha-all": ({"description": "Alpha beta."}, {"summary": "Alpha."}),  # 3 + 1
            "tie": ({}, {"summary": "Alpha.", "category": "beta", "priority": 1}),  # 2 + 2
            "alpha-two": ({"description": "alpha"}, {"summary": "beta", "priority": -1}),  # 3 + 2
            "weak": ({"description": "Alpha.", "keywords": ["beta"]}, {"priority": 9}),  # 1 + 1
            "alpha": ({}, {"priority": 9}),  # 3, 키워드 하나
        })
        self.assertEqual(self.names("alpha", "beta"), ["alpha-two", "tie", "alpha-all", "weak", "alpha"])
        self.assertEqual([s["score"] for s in self.search("alpha", "beta")["skills"]], [2, 2, 2, 2, 1])

    def test_outside_uses_same_fields_and_order(self):
        write_list(self.tmp / "home", {
            "in": ({"description": "nova"}, {"group": "ui"}),
            "out-desc": ({"description": "nova"}, {"group": "motion", "priority": 5}),
            "out-key": ({"keywords": ["nova"]}, {}),
            "out-gone": ({"subcommands": [{"name": "old", "description": "Deprecated nova."}]}, {"group": "motion"}),
        })
        self.assertEqual(self.names("nova", groups=["ui"]), ["in"])
        self.assertEqual(self.names("nova", key="outside", groups=["ui"]), ["out-desc", "out-key"])
        self.assertEqual(self.search("nova", groups=["ui"])["outside_matched"], 2)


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


class OverridesTest(FindSkillsCase):
    """overrides.yaml로 끈 스킬과 바꾼 우선순위."""

    def home_with(self, text, template=None):
        home = copy_tree(template or self.user, self.tmp / "home")
        (home / "overrides.yaml").write_text("version: 1\n" + text, encoding="utf-8")
        return home

    def show(self, home, *args, code):
        r = self.find("show", *args, home=home)
        self.assertEqual((r.code, r.err), (code, ""))
        return r.json()

    def test_disabled_skills_are_gone_from_groups_and_search(self):
        home = self.home_with("disable: [beta/tools, ACME/alpha/Button]\n")
        groups = self.find("groups", home=home).json()
        self.assertEqual({g["name"]: g["skills"] for g in groups["groups"]}, {"ui": 5, "motion": 1, "general": 0})
        self.assertEqual((groups["total"], groups["ungrouped"]), (6, 0))
        off = {"beta/tools/helper", "beta/tools/shared", "acme/alpha/button"}
        self.assertEqual([s["id"] for s in self.find("search", home=home).json()["skills"]],
                         [i for i in ALL_IDS if i not in off] + ["local/own/mine"])
        data = self.find("search", "--group", "motion", "--keyword", "button", home=home).json()
        self.assertEqual([s["id"] for s in data["skills"]], ["gamma/move/spin"])
        self.assertEqual(([s["id"] for s in data["outside"]], data["outside_matched"]),
                         (["acme/alpha/card", "local/own/mine"], 2))

    def test_show_disabled(self):
        home = self.home_with("disable: [beta/tools, acme/alpha/polisher]\n")
        data = self.show(home, "ACME/Alpha/Polisher", "helper", "nothing", "acme/alpha/shared", code=1)
        self.assertEqual(data["not_found"], [
            {"query": "ACME/Alpha/Polisher", "candidates": [], "disabled": True},
            {"query": "helper", "candidates": [], "disabled": True},
            {"query": "nothing", "candidates": []},
        ])
        self.assertEqual([(s["id"], s["see_also"]) for s in data["skills"]], [("acme/alpha/shared", ["acme/alpha/quiet"])])
        # 이름이 켜진 스킬 하나와 끈 스킬 하나에 걸리면 켜진 스킬이다.
        data = self.show(home, "shared", code=0)
        self.assertEqual(([s["id"] for s in data["skills"]], data["not_found"]), (["acme/alpha/shared"], []))
        out = self.find("show", "helper", "nothing", home=home, json=False).out.splitlines()
        self.assertIn("[찾지 못함] helper: 사용자 설정에서 꺼진 스킬입니다. --include-disabled 를 주면 조회합니다", out)
        self.assertIn("[찾지 못함] nothing", out)

    def test_show_name_of_several_disabled_skills(self):
        home = self.home_with("disable: [beta/tools/shared, acme/alpha/shared]\n")
        self.assertEqual(self.show(home, "shared", code=1)["not_found"], [{"query": "shared", "candidates": []}])
        self.assertEqual(self.show(home, "shared", "--include-disabled", code=1)["not_found"],
                         [{"query": "shared", "candidates": ["acme/alpha/shared", "beta/tools/shared"]}])

    def test_show_ambiguous_name_lists_only_enabled_candidates(self):
        home = copy_tree(self.user, self.tmp / "dup")
        for name in ("index.yaml", "routes.yaml"):
            path = home / name
            path.write_text(path.read_text(encoding="utf-8").replace("local/own/mine", "local/own/shared")
                            .replace("name: mine", "name: shared"), encoding="utf-8")
        home = self.home_with("disable: [beta/tools/shared]\n", home)
        self.assertEqual(self.show(home, "shared", code=1)["not_found"],
                         [{"query": "shared", "candidates": ["acme/alpha/shared", "local/own/shared"]}])

    def test_include_disabled(self):
        home = self.home_with("disable: [beta/tools, acme/alpha/polisher, acme/alpha/shared]\n")
        data = self.show(home, "helper", "acme/alpha/polisher", "acme/alpha/shared", "acme/alpha/card", "--include-disabled",
                         code=0)
        plain = self.show(self.user, "helper", "acme/alpha/polisher", "acme/alpha/shared", "acme/alpha/card", code=0)
        for s in (*data["skills"], *plain["skills"]):
            for key in ("skill_dir", "skill_md", "preview"):
                s.pop(key)
        # 함께 조회해도 추천 관계에는 끈 스킬이 들어가지 않는다.
        plain["skills"][2]["see_also"] = ["acme/alpha/quiet"]
        self.assertEqual((data["skills"], data["not_found"]), (plain["skills"], []))
        for cmd in ("groups", "search"):
            self.assertEqual(self.find(cmd, "--include-disabled", home=home).code, 2)

    def test_priority(self):
        home = self.home_with("priority: {acme/alpha: 7, acme/alpha/CARD: 9, beta/tools: 0}\n")
        data = self.find("search", "--keyword", "button", home=home).json()
        self.assertEqual([(s["id"], s["priority"]) for s in data["skills"]], [
            ("acme/alpha/button", 7), ("acme/alpha/card", 9), ("beta/tools/helper", 0), ("gamma/move/spin", 0),
            ("local/own/mine", 0)])
        shown = self.show(home, "card", "button", "helper", "spin", code=0)
        self.assertEqual([s["priority"] for s in shown["skills"]], [9, 7, 0, 0])
        self.assertEqual([s["priority"] for s in self.show(self.user, "card", "helper", code=0)["skills"]], [0, 5])

    def test_author_mode_ignores_settings(self):
        home = self.home_with("disable: [acme/alpha]\npriority: {beta/tools: 0}\n", self.home)
        self.assertEqual(self.find("groups", home=home).json()["total"], 8)
        self.assertEqual([s["priority"] for s in self.show(home, "button", "helper", code=0)["skills"]], [0, 5])


class ReadOnlyTest(FindSkillsCase):
    def test_writes_nothing_except_recovery(self):
        home = copy_tree(self.user, self.tmp / "home")

        def files():
            return {f: (home / f).read_bytes() for f in tree_files(home)}
        before = files()
        commands = (["groups"], ["search", "--keyword", "button"], ["show", "button"])
        expected = [self.find(*args, home=home).out for args in commands]
        self.assertEqual(files(), before)
        for args, out in zip(commands, expected):
            # 배포 사본 교체가 두 이름 바꾸기 사이에서 멈춘 상태
            (home / ".tmp-dist-stop").mkdir()
            (home / ".distributed").rename(home / ".tmp-dist-stop" / "old")
            r = self.find(*args, home=home)
            self.assertEqual((r.code, r.out), (0, out), r.err)
            self.assertEqual(files(), before)
            self.assertFalse((home / ".tmp-dist-stop").exists())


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
