"""inspect_clone.py: sync.py와 같은 선택 결과, 사본 보고, 경고, 오류."""

from pathlib import PurePosixPath

from tests.helpers import INSPECT_CLONE, ScriptTestCase, load_yaml, make_home, skill_md, sync, write_files, write_yaml

FILES = {
    "skills/a/SKILL.md": skill_md("a", "A."),
    "skills/b/SKILL.md": skill_md(description="B without name."),
    "skills/c/SKILL.md": skill_md("c", "C."),
    "skills/broken/SKILL.md": "---\nname: brk\ndescription: Broken: colon here.\n---\n",
    "skills/nested/inner/SKILL.md": skill_md("inner", "Inner."),
    "copies/a/SKILL.md": skill_md("a", "A copy."),
    "README.md": "x\n",
}
SID = "acme/repo"


class InspectCloneTest(ScriptTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.home = cls.ctmp / "home"
        make_home(cls.home, {"version": 1, "sources": []}, {SID: FILES}, cls.cenv)

    def inspect(self, *args, json=True):
        return self.run_script(INSPECT_CLONE, SID, "--home", self.home, *args, *(["--json"] if json else []))

    def synced(self, include, exclude):
        """같은 include, exclude로 sync한 결과를 (SKILL.md 경로, 이름) 목록과 stderr 경고로 돌려준다."""
        home = self.tmp / "synchome"
        make_home(home, {"version": 1, "sources": []}, {SID: FILES}, self.env)
        write_yaml(home / "meta.yaml", {"version": 1, "sources": [
            {"id": SID, "url": "u", "include": include, "exclude": exclude, "category": "ui"}]})
        r = sync(home, self.env)
        self.assertEqual(r.code, 0, r.err)
        skills = load_yaml(home / "index.yaml")["sources"][0]["skills"]
        pairs = [(str(PurePosixPath(s["path"]).relative_to(SID) / "SKILL.md"), s["name"]) for s in skills]
        return pairs, r.warnings()

    def test_matches_sync_selection(self):
        cases = [
            (["skills/**/SKILL.md"], ["skills/c/SKILL.md"]),
            (["skills/*/SKILL.md", "copies/*/SKILL.md"], []),
        ]
        for include, exclude in cases:
            with self.subTest(include=include, exclude=exclude):
                args = [a for g in include for a in ("--include", g)] + [a for g in exclude for a in ("--exclude", g)]
                r = self.inspect(*args)
                self.assertEqual(r.code, 0, r.err)
                data = r.json()
                self.assertEqual(data["mode"], "glob")
                pairs, _ = self.synced(include, exclude)
                self.assertEqual(sorted((s["path"], s["name"]) for s in data["skills"]), sorted(pairs))
                self.assertEqual(data["count"], len(pairs))

    def test_duplicate_names_glob_mode(self):
        r = self.inspect("--include", "skills/*/SKILL.md", "--include", "copies/*/SKILL.md")
        data = r.json()
        self.assertEqual(data["duplicates"], [{"name": "a", "count": 2,
                                               "paths": ["copies/a/SKILL.md", "skills/a/SKILL.md"]}])
        _, warns = self.synced(["skills/*/SKILL.md", "copies/*/SKILL.md"], [])
        self.assertIn(f"warn: 스킬 id 중복 {SID}/a ({SID}/copies/a, {SID}/skills/a)", warns)

    def test_all_mode(self):
        r = self.inspect()
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["mode"], data["count"], data["root"]), ("all", 6, str(self.home / SID)))
        self.assertEqual([s["path"] for s in data["skills"]], [
            "copies/a/SKILL.md", "skills/a/SKILL.md", "skills/b/SKILL.md", "skills/broken/SKILL.md",
            "skills/c/SKILL.md", "skills/nested/inner/SKILL.md",
        ])
        names = {s["path"]: (s["name"], s["copy"]) for s in data["skills"]}
        self.assertEqual(names["skills/a/SKILL.md"], ("a", True))
        self.assertEqual(names["skills/b/SKILL.md"], ("b", False))
        self.assertEqual(names["skills/broken/SKILL.md"], ("brk", False))
        self.assertEqual(data["duplicates"][0]["name"], "a")
        human = self.inspect(json=False).out
        self.assertIn("skills/a/SKILL.md  name=a [사본]", human)
        self.assertIn("count: 6", human)

    def test_warnings(self):
        r = self.inspect("--include", "nothing/*/SKILL.md", "--exclude", "nomatch/*")
        self.assertEqual(r.code, 0, r.err)
        expected = ["warn: exclude nomatch/* 에 맞는 파일 없음", "warn: include 에 맞는 SKILL.md 없음"]
        self.assertEqual(r.json()["warnings"], expected)
        human = self.inspect("--include", "nothing/*/SKILL.md", "--exclude", "nomatch/*", json=False).out
        for line in expected:
            self.assertIn(line + "\n", human)

    def test_globs_that_do_not_hit_a_skill_file(self):
        """폴더, 다른 파일, 깨진 링크, clone 밖 파일을 가리키는 glob은 경고로 남고 나머지 스킬은 인덱싱된다."""
        outside = self.tmp / "outside" / "SKILL.md"
        outside.parent.mkdir()
        outside.write_text(skill_md("outside", "Outside."), encoding="utf-8")
        home = self.tmp / "home"
        make_home(home, {"version": 1, "sources": []}, {SID: FILES}, self.env)
        for name, target in (("dangling", "missing.md"), ("out", outside)):
            (home / SID / "skills" / name).mkdir()
            (home / SID / "skills" / name / "SKILL.md").symlink_to(target)
        no_skill = "include 에 맞는 SKILL.md 없음"
        for include, exclude, expected, warnings in (
            (["skills/*"], [], 0, [no_skill]),
            (["."], [], 0, [no_skill]),
            (["**foo"], [], 0, [no_skill]),
            (["skills/out/SKILL.md"], [], 0, [no_skill]),
            (["*", "skills/*/*"], [], 4, []),
            (["skills/*/SKILL.md"], [], 4, []),
            (["skills/*/SKILL.md"], ["skills/a"], 4, ["exclude skills/a 에 맞는 파일 없음"]),
        ):
            with self.subTest(include=include, exclude=exclude):
                write_yaml(home / "meta.yaml", {"version": 1, "sources": [
                    {"id": SID, "url": "u", "include": include, "exclude": exclude, "category": "ui"}]})
                r = sync(home, self.env)
                self.assertEqual(r.code, 0, r.err)
                self.assertEqual(len(load_yaml(home / "index.yaml")["sources"][0]["skills"]), expected)
                for text in warnings:
                    self.assertIn(f"warn: {SID}: {text}", r.warnings())
                args = [a for g in include for a in ("--include", g)] + [a for g in exclude for a in ("--exclude", g)]
                r = self.run_script(INSPECT_CLONE, SID, "--home", home, *args, "--json")
                self.assertEqual((r.code, r.json()["count"]), (0, expected), r.err)
        everything = self.run_script(INSPECT_CLONE, SID, "--home", home, "--json")
        self.assertEqual(everything.code, 0, everything.err)
        self.assertFalse({"skills/dangling/SKILL.md", "skills/out/SKILL.md"} & {s["path"] for s in everything.json()["skills"]})

    def test_exclude_without_include(self):
        self.assertEqual(self.inspect("--exclude", "skills/c/SKILL.md").code, 1)

    def test_missing_clone(self):
        r = self.run_script(INSPECT_CLONE, "no/such", "--home", self.home, "--json")
        self.assertEqual(r.code, 1)

    def test_absolute_path(self):
        r = self.run_script(INSPECT_CLONE, self.home / SID, "--home", self.tmp, "--json")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.json()["count"], 6)

    def test_name_rule(self):
        """sync와 같은 규칙이다. 쓸 수 없는 name은 폴더 이름으로 바꾸고, 그 밖의 name은 그대로 쓴다."""
        unusable = {"slash": "a/b", "backslash": "'a\\b'", "control": '"a\\x07b"', "newline": '"a\\nb"', "lead": "' a'",
                    "trail": '"a "', "dot": "'.'", "dotdot": "'..'", "blank": "' '", "empty": "''"}
        usable = {"space": "My Skill", "dots": "a..b", "korean": "디자인", "number": "123"}
        root = self.tmp / "clone"
        write_files(root, {
            **{f"s/{folder}/SKILL.md": skill_md(name, "D.") for folder, name in {**unusable, **usable}.items()},
            "s/bom/SKILL.md": b"\xef\xbb\xbf" + skill_md("with-bom", "D.").encode(),
            "s/bytes/SKILL.md": skill_md("cp949", "D.").encode() + "본문".encode("cp949"),
            "s/badname/SKILL.md": b"---\nname: a\xffb\ndescription: D.\n---\n",
        })
        expected = {**{folder: folder for folder in unusable}, **usable,
                    "bom": "with-bom", "bytes": "cp949", "badname": "a\ufffdb"}
        for args in ([], ["--include", "s/*/SKILL.md"]):
            with self.subTest(args=args):
                r = self.run_script(INSPECT_CLONE, root, "--home", self.tmp, *args, "--json")
                self.assertEqual((r.code, r.err), (0, ""))
                data = r.json()
                self.assertEqual({PurePosixPath(s["path"]).parent.name: s["name"] for s in data["skills"]}, expected)
                self.assertEqual({s["description"] for s in data["skills"]}, {"D."})
                self.assertEqual((data["duplicates"], data["warnings"]), ([], []))
        home = self.tmp / "synced"
        files = {f.relative_to(root).as_posix(): f.read_bytes() for f in root.rglob("SKILL.md")}
        make_home(home, {"version": 1, "sources": [{"id": SID, "url": "unused", "include": ["s/*/SKILL.md"]}]},
                  {SID: files}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        skills = load_yaml(home / "index.yaml")["sources"][0]["skills"]
        self.assertEqual({PurePosixPath(s["path"]).name: s["name"] for s in skills}, expected)
