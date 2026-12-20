"""sync.py: 추출 규칙 경계 사례, 실행 결과, 경고 계약."""

import json
import re

from tests.helpers import (
    INDEX_SKILL_KEYS, ROUTE_KEYS, SYNC, ScriptTestCase, commit_files, load_yaml, make_home, skill_md, sync, write_yaml,
)

X200, W201 = "x" * 200, "w" * 201
Y201, Z200 = "y" * 201, "z" * 200

TABLE = f"""# Commands

| Command | Description |
|---|---|
| `polish [target]` | Polish the UI. |
| `craft` | Deprecated alias for polish. |
| short |
| `audit` | {Y201} |
| `exact` | {Z200} |

Plain line ends the table.
| `ghost` | after the table ended |
"""

KIT = {
    "skills/strfalse/SKILL.md": skill_md("strfalse", "String false. More.",
                                         'disable-model-invocation: "false"\nuser-invocable: true'),
    "skills/booltrue/SKILL.md": skill_md("booltrue", "Bool true.", "disable-model-invocation: true"),
    "skills/noopenai/SKILL.md": skill_md("noopenai", "No openai file."),
    "skills/listopenai/SKILL.md": skill_md("listopenai", "List openai. Second."),
    "skills/listopenai/agents/openai.yaml": "- just\n- a list\n",
    "skills/implicit/SKILL.md": skill_md("implicit", "Long first sentence. Next."),
    "skills/implicit/agents/openai.yaml": "interface:\n  short_description: Short wins\npolicy:\n  allow_implicit_invocation: false\n",
    "skills/broken/SKILL.md": "---\nname: broken\ndescription: Fix this: the colon breaks YAML. Second.\n"
                              'disable-model-invocation: "true"\n---\nbody\n',
    "skills/table/SKILL.md": skill_md("table", "Has a table.", body=TABLE),
    "skills/nobreak200/SKILL.md": skill_md("nobreak200", X200),
    "skills/long201/SKILL.md": skill_md("long201", W201),
    "skills/version/SKILL.md": skill_md("version", "Supports v1.2 tokens. Then more."),
    "skills/keys/SKILL.md": skill_md("keys", "Keys.", body="Set ALPHA_API_KEY first.\n"),
    "skills/keys/scripts/run.py": "import os\nos.environ['BETA_API_KEY']\nALPHA_API_KEY\n",
    "skills/keys/deep/inner.ts": "const k = process.env.GAMMA_API_KEY;\n",
    "skills/keys/tests/t.py": "TESTS_API_KEY\n",
    "skills/keys/test/x.md": "TESTDIR_API_KEY\n",
    "skills/keys/node_modules/m.js": "NODE_API_KEY\n",
    "skills/keys/nested/SKILL.md": skill_md("nested", "Nested.", body="NESTED_API_KEY\n"),
    "skills/keys/notes.txt": "TXT_API_KEY\n",
    "skills/keys/data.json": '{"k": "lower_api_key"}\n',
    "skills/demo/SKILL.md": skill_md("demo", "Demo files."),
    "skills/demo/demo/preview.jpg": b"jpg",
    "skills/demo/preview.jpg": b"jpg",
    "skills/demo/PROMPT.md": "prompt\n",
    "skills/nodesc/SKILL.md": skill_md("nodesc"),
    "skills/noname/SKILL.md": skill_md(description="Name from folder."),
    "skills/full/SKILL.md": skill_md("full", "Full skill. More text; see demo.", 'argument-hint: "[target]"',
                                     body="| Command | Description |\n|---|---|\n| `go` | Go now. |\n\nDELTA_API_KEY\n"),
    "skills/full/agents/openai.yaml": "interface:\n  short_description: Short full\n  default_prompt: Use full\n",
    "skills/full/demo/preview.jpg": b"jpg",
    "skills/full/demo/PROMPT.md": "prompt\n",
    "README.md": "not a skill\n",
}
TREE = {
    "agent/motion/spin/SKILL.md": skill_md("spin", "Spin."),
    "flat/SKILL.md": skill_md("flat", "Flat."),
}
META = {
    "version": 1,
    "category_groups": {"ui": ["ui"], "motion": ["motion"], "general": ["general"]},
    "sources": [
        {"id": "acme/kit", "url": "https://example.invalid/acme/kit.git", "include": ["skills/*/SKILL.md"],
         "category": "ui", "priority": 3},
        {"id": "deep/tree", "url": "https://example.invalid/deep/tree.git",
         "include": ["agent/*/*/SKILL.md", "flat/SKILL.md"], "category": "ignored", "category_from_path": 1},
    ],
}


class SyncExtractionTest(ScriptTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.home = cls.ctmp / "home"
        cls.commits = make_home(cls.home, META, {"acme/kit": KIT, "deep/tree": TREE}, cls.cenv)
        cls.result = sync(cls.home, cls.cenv)
        cls.index_bytes = (cls.home / "index.yaml").read_bytes()
        cls.routes_bytes = (cls.home / "routes.yaml").read_bytes()
        cls.index = load_yaml(cls.home / "index.yaml")
        cls.routes = load_yaml(cls.home / "routes.yaml")
        cls.skills = {s["id"]: s for src in cls.index["sources"] for s in src["skills"]}
        cls.route = {r["id"]: r for r in cls.routes["skills"]}

    def skill(self, name, source="acme/kit"):
        return self.skills[f"{source}/{name}"]

    def test_exit_and_stdout(self):
        self.assertEqual(self.result.code, 0, self.result.err)
        k, t = self.commits["acme/kit"], self.commits["deep/tree"]
        self.assertEqual(self.result.out.splitlines(), [
            f"acme/kit: 15 skills @ {k[:7]}", f"deep/tree: 2 skills @ {t[:7]}", "total: 17 skills",
        ])

    def test_index_sources(self):
        self.assertEqual(self.index["version"], 2)
        self.assertEqual(self.routes["version"], 1)
        src = self.index["sources"]
        self.assertEqual([(s["id"], s["commit"], s["priority"]) for s in src],
                         [("acme/kit", self.commits["acme/kit"], 3), ("deep/tree", self.commits["deep/tree"], 0)])
        self.assertEqual([r["id"] for r in self.routes["skills"]], list(self.skills))
        # source 안의 순서는 SKILL.md 경로의 정렬 순서다.
        paths = [s["path"] for s in src[0]["skills"]]
        self.assertEqual(paths, sorted(paths))

    def test_invocation(self):
        self.assertEqual(self.skill("strfalse")["invocation"], "auto")
        self.assertEqual(self.skill("booltrue")["invocation"], "manual")
        self.assertEqual(self.skill("noopenai")["invocation"], "auto")
        self.assertEqual(self.skill("listopenai")["invocation"], "auto")
        self.assertEqual(self.skill("implicit")["invocation"], "manual")
        self.assertEqual(self.route["acme/kit/booltrue"]["invocation"], "manual")

    def test_openai_yaml_missing_or_not_mapping(self):
        for name in ("noopenai", "listopenai"):
            self.assertNotIn("short_description", self.skill(name))
            self.assertNotIn("default_prompt", self.skill(name))
        self.assertEqual(self.route["acme/kit/listopenai"]["summary"], "List openai.")

    def test_broken_frontmatter_fallback(self):
        s = self.skill("broken")
        self.assertEqual(s["name"], "broken")
        self.assertEqual(s["description"], "Fix this: the colon breaks YAML. Second.")
        self.assertEqual(s["invocation"], "manual")
        self.assertEqual(self.route["acme/kit/broken"]["summary"], "Fix this: the colon breaks YAML.")

    def test_short_description_wins(self):
        s = self.skill("implicit")
        self.assertEqual(s["short_description"], "Short wins")
        self.assertEqual(s["description"], "Long first sentence. Next.")
        self.assertEqual(self.route["acme/kit/implicit"]["summary"], "Short wins")

    def test_first_sentence(self):
        self.assertEqual(self.route["acme/kit/version"]["summary"], "Supports v1.2 tokens.")
        self.assertEqual(self.route["acme/kit/strfalse"]["summary"], "String false.")

    def test_summary_200_boundary(self):
        self.assertEqual(self.route["acme/kit/nobreak200"]["summary"], X200)
        summary = self.route["acme/kit/long201"]["summary"]
        self.assertEqual(summary, "w" * 199 + "…")
        self.assertEqual(len(summary), 200)
        self.assertEqual(self.skill("long201")["description"], W201)

    def test_subcommands(self):
        self.assertEqual(self.skill("table")["subcommands"], [
            {"name": "polish", "description": "Polish the UI."},
            {"name": "craft", "description": "Deprecated alias for polish."},
            {"name": "audit", "description": Y201},
            {"name": "exact", "description": Z200},
        ])
        # deprecated 명령은 routes에서만 빠지고, 하위 명령 요약에도 200자 규칙이 적용된다.
        self.assertEqual(self.route["acme/kit/table"]["subcommands"], [
            {"name": "polish", "summary": "Polish the UI."},
            {"name": "audit", "summary": "y" * 199 + "…"},
            {"name": "exact", "summary": Z200},
        ])

    def test_mentions_keys_scan(self):
        self.assertEqual(self.skill("keys")["mentions_keys"], ["ALPHA_API_KEY", "BETA_API_KEY", "GAMMA_API_KEY"])
        self.assertEqual(self.route["acme/kit/keys"]["mentions_keys"], ["ALPHA_API_KEY", "BETA_API_KEY", "GAMMA_API_KEY"])
        self.assertNotIn("acme/kit/nested", self.skills)

    def test_preview_lookup(self):
        s = self.skill("demo")
        self.assertEqual(s["preview"], "acme/kit/skills/demo/demo/preview.jpg")
        self.assertEqual(s["demo_prompt"], "acme/kit/skills/demo/PROMPT.md")
        self.assertNotIn("preview", self.skill("noopenai"))

    def test_description_missing_and_name_fallback(self):
        self.assertEqual(self.skill("nodesc")["description"], "")
        self.assertEqual(self.route["acme/kit/nodesc"]["summary"], "")
        self.assertEqual(self.skill("noname")["name"], "noname")
        self.assertIn("warn: acme/kit/skills/nodesc/SKILL.md: description 없음", self.result.warnings())

    def test_category_and_group(self):
        self.assertEqual((self.skill("strfalse")["category"], self.skill("strfalse")["group"]), ("ui", "ui"))
        spin = self.skill("spin", "deep/tree")
        self.assertEqual((spin["category"], spin["group"]), ("motion", "motion"))
        flat = self.skill("flat", "deep/tree")
        self.assertNotIn("category", flat)
        self.assertNotIn("group", flat)
        self.assertIn("warn: deep/tree/flat/SKILL.md: 분야 없음", self.result.warnings())

    def test_key_order_full(self):
        s = self.skill("full")
        self.assertEqual(list(s), INDEX_SKILL_KEYS)
        self.assertEqual(list(self.route["acme/kit/full"]), ROUTE_KEYS)
        self.assertEqual(s["argument_hint"], "[target]")
        self.assertEqual(s["default_prompt"], "Use full")
        self.assertEqual(s["see_also"], ["acme/kit/demo"])
        self.assertEqual(self.route["acme/kit/full"]["priority"], 3)
        text = (self.home / "index.yaml").read_text(encoding="utf-8")
        block = text[text.index("- id: acme/kit/full"):]
        positions = [block.index(f"\n    {k}:") for k in INDEX_SKILL_KEYS[1:]]
        self.assertEqual(positions, sorted(positions))

    def test_optional_fields_omitted(self):
        self.assertEqual(list(self.skill("noopenai")),
                         ["id", "name", "path", "category", "group", "invocation", "description"])
        self.assertEqual(list(self.skill("flat", "deep/tree")), ["id", "name", "path", "invocation", "description"])
        self.assertEqual(list(self.route["deep/tree/flat"]), ["id", "summary", "invocation", "priority"])
        text = (self.home / "index.yaml").read_text(encoding="utf-8") + (self.home / "routes.yaml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r": (null|\[\])\n")
        # 필수 필드 description, summary만 빈 문자열로 남는다.
        self.assertEqual(re.findall(r"(\w+): ''\n", text), ["description", "summary"])

    def test_no_run_path_in_output(self):
        for data in (self.index_bytes, self.routes_bytes):
            self.assertNotIn(str(self.ctmp).encode(), data)
            self.assertTrue(data.startswith(b"#"))

    def test_deterministic_rerun(self):
        again = sync(self.home, self.cenv)
        self.assertEqual(again.code, 0)
        self.assertEqual(again.out, self.result.out)
        self.assertEqual((self.home / "index.yaml").read_bytes(), self.index_bytes)
        self.assertEqual((self.home / "routes.yaml").read_bytes(), self.routes_bytes)

    def test_meta_not_written(self):
        self.assertEqual(load_yaml(self.home / "meta.yaml"), META)


def rel(name, description, body=""):
    # 백틱, 콜론, 세미콜론이 든 설명도 YAML이 그대로 읽도록 따옴표 문자열로 쓴다.
    return skill_md(name, json.dumps(description), body=body)


REL_TARGETS = {
    "animate": "Motion design. Decide whether it should animate at all.",
    "animate-expo": "Use animate-expo for React Native; otherwise prefer animate.",
    "heuristic-evaluation": "Expert review.",
    "improve-animations": "Improve motion.",
    "review-animations": "Review motion.",
    "audit": "Audit.", "bolder": "Bolder.", "clarify": "Clarify.", "distill": "Distill.", "extract": "Extract.",
    "harden": "Harden.",
    "excluded-skill": "Excluded from the index.",
}
REL_POINTERS = {
    "p-backtick": "For a solo expert review, use `heuristic-evaluation` (prototyping-testing).",
    "p-backtick-only": "Pairs with `animate`, not `polish [target]` or `/polish`.",
    "p-verb": "For motion itself use animate; for React Native use animate-expo.",
    "p-hyphen": "use improve-animations or review-animations instead",
    "p-plain": "Decide: should it animate at all",
    "p-verbs": "Use audit, see bolder, run clarify, invoke distill, try extract, prefer harden.",
    "p-nonverb": "Reuse audit. Choose bolder. We clarify things; distill. Use the the extract.",
    "p-case": "USE The Animate skill, then SEE `POLISH` or Review-Animations.",
    "p-period": "Then try animate. Or see the review-animations.",
    "p-order": "See review-animations. Then use animate, `animate`, and review-animations again; "
               "run improve-animations before Animate.",
    "p-ignored": "Try other-skill, `ghost-skill`, or invoke excluded-skill; run craft.",
    "p-embedded": "Not pre-review-animations, review-animations-extra, review-animations_x, or animate_expo.",
    "p-dup": "Prefer same, or use twin.",
}
REL = {
    **{f"skills/{name}/SKILL.md": rel(name, desc) for name, desc in {**REL_TARGETS, **REL_POINTERS}.items()},
    "skills/polish/SKILL.md": rel("polish", "Final pass.",
                                  "| Command | Description |\n|---|---|\n| `craft` | Craft it. |\n"),
    "skills/a-twin/SKILL.md": rel("Twin", "First twin."),
    "skills/b-twin/SKILL.md": rel("twin", "Second twin."),
    "skills/dup-a/SKILL.md": rel("same", "Dup one."),
    "skills/dup-b/SKILL.md": rel("same", "Dup two; prefer same."),
}
REL_OTHER = {"skills/other-skill/SKILL.md": rel("other-skill", "Other. Use animate-expo or `heuristic-evaluation`.")}
REL_META = {
    "version": 1,
    "category_groups": {"ui": ["ui"]},
    "sources": [
        {"id": "rel/kit", "url": "u", "include": ["skills/*/SKILL.md"],
         "exclude": ["skills/excluded-skill/SKILL.md"], "category": "ui"},
        {"id": "rel/other", "url": "u", "include": ["skills/*/SKILL.md"], "category": "ui"},
    ],
}


class SyncSeeAlsoTest(ScriptTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.home = cls.ctmp / "home"
        make_home(cls.home, REL_META, {"rel/kit": REL, "rel/other": REL_OTHER}, cls.cenv)
        cls.result = sync(cls.home, cls.cenv)
        cls.index = load_yaml(cls.home / "index.yaml")
        cls.skills = {s["path"]: s for src in cls.index["sources"] for s in src["skills"]}

    def see_also(self, folder, source="rel/kit"):
        return self.skills[f"{source}/skills/{folder}"].get("see_also")

    def ids(self, *names):
        return [f"rel/kit/{n}" for n in names]

    def test_backtick_token(self):
        self.assertEqual(self.see_also("p-backtick"), self.ids("heuristic-evaluation"))
        self.assertEqual(self.see_also("p-backtick-only"), self.ids("animate"))

    def test_token_after_verb(self):
        self.assertEqual(self.see_also("p-verb"), self.ids("animate", "animate-expo"))
        self.assertEqual(self.see_also("p-verbs"),
                         self.ids("audit", "bolder", "clarify", "distill", "extract", "harden"))
        # 동사는 독립된 단어여야 하고, 사이에 둘 수 있는 the는 하나뿐이다.
        self.assertIsNone(self.see_also("p-nonverb"))

    def test_hyphenated_token_alone(self):
        self.assertEqual(self.see_also("p-hyphen"), self.ids("improve-animations", "review-animations"))
        self.assertIsNone(self.see_also("p-embedded"))

    def test_plain_word_is_not_a_reference(self):
        self.assertIsNone(self.see_also("p-plain"))

    def test_case_insensitive_the_and_trailing_period(self):
        self.assertEqual(self.see_also("p-case"), self.ids("animate", "polish", "review-animations"))
        self.assertEqual(self.see_also("p-period"), self.ids("animate", "review-animations"))

    def test_first_appearance_order_without_duplicates(self):
        self.assertEqual(self.see_also("p-order"), self.ids("review-animations", "animate", "improve-animations"))

    def test_self_excluded(self):
        self.assertEqual(self.see_also("animate-expo"), self.ids("animate"))
        self.assertIsNone(self.see_also("animate"))
        self.assertIsNone(self.see_also("dup-b"))

    def test_other_source_unregistered_and_subcommand_ignored(self):
        self.assertIsNone(self.see_also("p-ignored"))
        self.assertIsNone(self.see_also("other-skill", "rel/other"))
        self.assertNotIn("rel/kit/skills/excluded-skill", self.skills)
        for src in self.index["sources"]:
            known = {s["id"] for s in src["skills"]}
            for s in src["skills"]:
                self.assertLessEqual(set(s.get("see_also", [])), known - {s["id"]}, s["id"])

    def test_duplicate_name_points_to_first_in_index_order(self):
        self.assertEqual(self.see_also("p-dup"), ["rel/kit/same", "rel/kit/Twin"])

    def test_omitted_when_empty(self):
        self.assertEqual(list(self.skills["rel/kit/skills/p-plain"]),
                         ["id", "name", "path", "category", "group", "invocation", "description"])
        self.assertNotRegex((self.home / "index.yaml").read_text(encoding="utf-8"), r"see_also: (null|\[\])")

    def test_key_position(self):
        self.assertEqual(list(self.skills["rel/kit/skills/p-verb"]),
                         ["id", "name", "path", "category", "group", "invocation", "description", "see_also"])

    def test_routes_have_no_see_also(self):
        routes = load_yaml(self.home / "routes.yaml")
        self.assertEqual(len(routes["skills"]), len(self.skills))
        for r in routes["skills"]:
            self.assertLessEqual(set(r), set(ROUTE_KEYS), r["id"])
        self.assertNotIn("see_also", (self.home / "routes.yaml").read_text(encoding="utf-8"))

    def test_no_new_warnings(self):
        self.assertEqual(self.result.code, 0, self.result.err)
        self.assertEqual(self.result.err.splitlines(),
                         ["warn: 스킬 id 중복 rel/kit/twin (rel/kit/skills/a-twin, rel/kit/skills/b-twin)",
                          "warn: 스킬 id 중복 rel/kit/same (rel/kit/skills/dup-a, rel/kit/skills/dup-b)"])


class SyncRunTest(ScriptTestCase):
    def test_empty_sources(self):
        home = self.tmp / "home"
        make_home(home, {"version": 1, "sources": []}, {}, self.env)
        r = sync(home, self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.out.splitlines(), ["total: 0 skills"])
        self.assertEqual(load_yaml(home / "index.yaml"), {"version": 2, "sources": []})
        self.assertEqual(load_yaml(home / "routes.yaml"), {"version": 1, "skills": []})

    def test_home_from_env(self):
        home = self.tmp / "home"
        make_home(home, {"version": 1, "sources": []}, {}, self.env)
        env = dict(self.env, DESIGN_ROUTER_HOME=str(home))
        r = self.run_script(SYNC, "--offline", env=env)
        self.assertEqual(r.code, 0, r.err)
        self.assertTrue((home / "index.yaml").is_file())

    def test_missing_meta_fails(self):
        home = self.tmp / "home"
        home.mkdir()
        r = sync(home, self.env)
        self.assertNotEqual(r.code, 0)
        self.assertFalse((home / "index.yaml").exists())
        self.assertFalse((home / "routes.yaml").exists())

    def test_missing_clone_offline_fails(self):
        home = self.tmp / "home"
        meta = {"version": 1, "sources": [{"id": "a/b", "url": "https://example.invalid/a/b.git",
                                           "include": ["*/SKILL.md"], "category": "ui"}]}
        make_home(home, meta, {}, self.env)
        r = sync(home, self.env)
        self.assertNotEqual(r.code, 0)
        self.assertFalse((home / "index.yaml").exists())
        self.assertFalse((home / "routes.yaml").exists())


class SyncWarningsTest(ScriptTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.home = cls.ctmp / "home"
        meta = {
            "version": 1,
            "category_groups": {"ui": ["ui", "shared"], "other": ["shared"]},
            "sources": [
                {"id": "w/one", "url": "u", "include": ["skills/*/SKILL.md"], "exclude": ["nomatch/*/SKILL.md"],
                 "category": "orphan"},
                {"id": "w/two", "url": "u", "include": ["skills/*/SKILL.md"], "category": "shared"},
                {"id": "w/empty", "url": "u", "include": ["nothing/*/SKILL.md"], "category": "ui"},
            ],
        }
        make_home(cls.home, meta, {
            "w/one": {
                "skills/a/SKILL.md": skill_md("same", "A."),
                "skills/b/SKILL.md": skill_md("same", "B."),
                "skills/dup/SKILL.md": skill_md("dup", "Dup one."),
                "skills/nodesc/SKILL.md": skill_md("nodesc"),
            },
            "w/two": {"skills/dup/SKILL.md": skill_md("dup", "Dup two.")},
            "w/empty": {"README.md": "x\n"},
        }, cls.cenv)
        (cls.home / "stray" / "clone").mkdir(parents=True)
        (cls.home / ".hidden" / "inner").mkdir(parents=True)
        (cls.home / "w" / ".cache").mkdir(parents=True)
        cls.result = sync(cls.home, cls.cenv)
        cls.warns = cls.result.warnings()

    def test_exit_zero_on_data_problems(self):
        self.assertEqual(self.result.code, 0, self.result.err)
        # total은 스킬 id 기준으로 센다. 중복 id w/one/same은 한 번만 센다.
        self.assertRegex(self.result.out, r"\Aw/one: 4 skills @ [0-9a-f]{7}\nw/two: 1 skills @ [0-9a-f]{7}\n"
                                          r"w/empty: 0 skills @ [0-9a-f]{7}\ntotal: 4 skills\n\Z")

    def test_include_matches_nothing(self):
        self.assertIn("warn: w/empty: include 에 맞는 SKILL.md 없음", self.warns)

    def test_exclude_matches_nothing(self):
        self.assertIn("warn: w/one: exclude nomatch/*/SKILL.md 에 맞는 파일 없음", self.warns)

    def test_description_missing(self):
        self.assertIn("warn: w/one/skills/nodesc/SKILL.md: description 없음", self.warns)

    def test_category_not_in_groups_once(self):
        self.assertEqual(self.warns.count("warn: 분야 orphan 가 category_groups 에 없음"), 1)

    def test_category_in_two_groups(self):
        self.assertIn("warn: 분야 shared 가 여러 그룹에 있음 (ui, other)", self.warns)
        two = load_yaml(self.home / "index.yaml")["sources"][1]["skills"][0]
        self.assertEqual(two["group"], "ui")

    def test_duplicate_id(self):
        self.assertIn("warn: 스킬 id 중복 w/one/same (w/one/skills/a, w/one/skills/b)", self.warns)

    def test_duplicate_id_ignores_case(self):
        home = self.tmp / "home"
        meta = {"sources": [{"id": "w/one", "url": "u", "include": ["skills/*/SKILL.md"]}]}
        make_home(home, meta, {"w/one": {
            "skills/a/SKILL.md": skill_md("Same", "A."),
            "skills/b/SKILL.md": skill_md("same", "B."),
        }}, self.env)
        result = sync(home, self.env)
        self.assertEqual(result.code, 0, result.err)
        self.assertIn("warn: 스킬 id 중복 w/one/same (w/one/skills/a, w/one/skills/b)", result.warnings())
        self.assertIn("total: 1 skills", result.out)

    def test_duplicate_name_across_sources(self):
        self.assertIn("warn: 스킬 이름 중복 dup (w/one, w/two)", self.warns)
        self.assertFalse([w for w in self.warns if w.startswith("warn: 스킬 이름 중복 same")])

    def test_unregistered_clone_and_dot_folders(self):
        clones = [w for w in self.warns if "meta.yaml 에 없는 clone" in w]
        self.assertEqual(clones, ["warn: meta.yaml 에 없는 clone stray/clone"])

    def test_all_stderr_lines_are_warnings(self):
        self.assertTrue(all(ln.startswith("warn:") for ln in self.result.err.splitlines()), self.result.err)


class SyncCategoryRangeTest(ScriptTestCase):
    def test_negative_category_from_path(self):
        home = self.tmp / "home"
        meta = {"version": 1, "sources": [{"id": "n/neg", "url": "u", "include": ["a/b/SKILL.md"],
                                           "category_from_path": -1}]}
        make_home(home, meta, {"n/neg": {"a/b/SKILL.md": skill_md("b", "B.")}}, self.env)
        r = sync(home, self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertNotIn("category", load_yaml(home / "index.yaml")["sources"][0]["skills"][0])
        self.assertIn("warn: n/neg/a/b/SKILL.md: 분야 없음", r.warnings())


class SyncUserModeTest(ScriptTestCase):
    def test_distributed_clones_not_reported(self):
        home = self.tmp / "home"
        make_home(home, {"version": 1, "sources": []}, {}, self.env)
        write_yaml(home / ".distributed" / "meta.yaml", {"version": 1, "sources": [{"id": "d/src", "url": "u"}]})
        (home / "d" / "src").mkdir(parents=True)
        (home / "x" / "other").mkdir(parents=True)
        r = sync(home, self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual([w for w in r.warnings() if "clone" in w], ["warn: meta.yaml 에 없는 clone x/other"])
        # 배포 사본은 읽기만 한다.
        self.assertEqual(sorted(p.name for p in (home / ".distributed").iterdir()), ["meta.yaml"])

    def test_distributed_clone_id_case_insensitive(self):
        home = self.tmp / "home"
        make_home(home, {"version": 1, "sources": [{"id": "L/Own", "url": "u", "include": ["SKILL.md"]}]},
                  {"l/own": {"SKILL.md": skill_md("own", "Own.")}}, self.env)
        write_yaml(home / ".distributed" / "meta.yaml", {"version": 1, "sources": [{"id": "D/Src", "url": "u"}]})
        (home / "d" / "src").mkdir(parents=True)
        r = sync(home, self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual([w for w in r.warnings() if "clone" in w], [])

    def test_commit_short_hash_follows_head(self):
        home = self.tmp / "home"
        meta = {"version": 1, "sources": [{"id": "a/b", "url": "u", "include": ["SKILL.md"], "category": "ui"}]}
        make_home(home, meta, {"a/b": {"SKILL.md": skill_md("b", "B.")}}, self.env)
        head = commit_files(home / "a" / "b", {"x.md": "x\n"}, self.env)
        r = sync(home, self.env)
        self.assertRegex(r.out, rf"^a/b: 1 skills @ {re.escape(head[:7])}\n")
        self.assertEqual(load_yaml(home / "index.yaml")["sources"][0]["commit"], head)
