"""registry_status.py: --parse-url, 등록 현황 JSON, 사용자 모드."""

import shutil

from tests.helpers import (
    REGISTRY_STATUS, ScriptTestCase, commit_files, init_repo, make_home, run_script, skill_md, sync, write_yaml,
)


def one_skill(name):
    return {f"skills/{name}/SKILL.md": skill_md(name, f"{name} skill.")}


def source(sid):
    return {"id": sid, "url": f"https://github.com/{sid}.git", "include": ["skills/*/SKILL.md"], "category": "ui"}


class ParseUrlTest(ScriptTestCase):
    ACCEPT = {
        "https://github.com/o/r": ("o/r", ""),
        "https://github.com/o/r.git": ("o/r", ""),
        "https://github.com/o/r/": ("o/r", ""),
        "http://github.com/o/r": ("o/r", ""),
        "https://www.github.com/o/r": ("o/r", ""),
        "https://github.com/o/r/tree/dev": ("o/r", "dev"),
        "https://github.com/o/r/tree/dev/skills/x": ("o/r", "dev"),
        "https://github.com/o/r/blob/main/README.md": ("o/r", "main"),
        "git@github.com:o/r.git": ("o/r", ""),
        "ssh://git@github.com/o/r.git": ("o/r", ""),
        "o/r": ("o/r", ""),
        "Owner-1/my_repo.js": ("Owner-1/my_repo.js", ""),
    }
    REJECT = ["https://gitlab.com/o/r", "git@gitlab.com:o/r.git", "https://github.com/o", "not a url", "o/r/extra"]

    def test_accepts(self):
        for text, (sid, branch) in self.ACCEPT.items():
            with self.subTest(url=text):
                r = self.run_script(REGISTRY_STATUS, "--parse-url", text, "--json")
                self.assertEqual(r.code, 0, r.err)
                self.assertEqual(r.json(), {"id": sid, "url": f"https://github.com/{sid}.git", "branch": branch})

    def test_rejects(self):
        for text in self.REJECT:
            with self.subTest(url=text):
                r = self.run_script(REGISTRY_STATUS, "--parse-url", text)
                self.assertEqual(r.code, 1)
                self.assertEqual(r.out, "")

    def test_human_output(self):
        r = self.run_script(REGISTRY_STATUS, "--parse-url", "https://github.com/o/r/tree/dev")
        self.assertEqual(r.out, "id: o/r\nurl: https://github.com/o/r.git\nbranch: dev\n")


class StatusTest(ScriptTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.home = cls.ctmp / "author"
        ids = ["a/match", "b/drift", "c/gone", "f/removed"]
        meta = {"version": 1, "category_groups": {"ui": ["ui"]}, "sources": [source(i) for i in ids]}
        make_home(cls.home, meta, {i: one_skill(i.split("/")[1]) for i in ids}, cls.cenv)
        assert sync(cls.home, cls.cenv).code == 0
        cls.drift_head = commit_files(cls.home / "b" / "drift", {"x.md": "x\n"}, cls.cenv)
        shutil.rmtree(cls.home / "c")
        meta["sources"] = [source(i) for i in ids[:3]] + [
            {"id": "d/new", "url": "https://github.com/d/new.git", "include": ["*/SKILL.md"]},
            {"url": "https://github.com/e/urlonly", "include": ["*/SKILL.md"]},
        ]
        write_yaml(cls.home / "meta.yaml", meta)
        (cls.home / "zz" / "orphan").mkdir(parents=True)
        (cls.home / ".hidden" / "x").mkdir(parents=True)
        (cls.home / "a" / ".dot").mkdir()
        cls.result = cls.run_status(cls.home, cls.cenv)

    @staticmethod
    def run_status(home, env, *extra):
        return run_script(REGISTRY_STATUS, "--home", home, "--json", *extra, env=env)

    def test_author_status(self):
        self.assertEqual(self.result.code, 0, self.result.err)
        s = self.result.json()
        self.assertEqual((s["home"], s["mode"]), (str(self.home), "author"))
        self.assertEqual([(e["id"], e["clone"], e["registry"]) for e in s["sources"]], [
            ("a/match", "일치", "distributed"), ("b/drift", "어긋남", "distributed"), ("c/gone", "없음", "distributed"),
        ])
        self.assertEqual(s["sources"][1]["head"], self.drift_head)
        self.assertEqual(s["distributed_sources"], [])
        self.assertEqual([(e["id"], e["skills"]) for e in s["pending_remove"]], [("f/removed", 1)])
        self.assertEqual(s["pending_add"], [
            {"id": "d/new", "url": "https://github.com/d/new.git", "clone": "없음"},
            {"id": "e/urlonly", "url": "https://github.com/e/urlonly", "clone": "없음"},
        ])
        self.assertEqual(s["orphan_clones"], ["zz/orphan"])
        self.assertEqual(s["problems"], [])
        self.assertEqual((s["source_count"], s["meta_source_count"], s["distributed_source_count"]), (4, 5, 0))
        self.assertEqual((s["total_skills"], s["groups"], s["ungrouped"]), (4, {"ui": 4}, 0))

    def test_human_output(self):
        r = run_script(REGISTRY_STATUS, "--home", self.home, env=self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertTrue(r.out.startswith(f"home: {self.home} (mode author)\n"))
        self.assertIn("(clone 일치)", r.out)
        self.assertIn("zz/orphan", r.out)

    def test_missing_meta(self):
        (self.tmp / "empty").mkdir()
        r = self.run_status(self.tmp / "empty", self.env)
        self.assertEqual(r.code, 1)
        self.assertEqual(self.run_status(self.tmp / "none", self.env).code, 1)

    def test_user_mode(self):
        dist = self.tmp / "dist"
        make_home(dist, {"version": 1, "category_groups": {"ui": ["ui"]}, "sources": [source("dd/src")]},
                  {"dd/src": one_skill("main")}, self.env)
        self.assertEqual(sync(dist, self.env).code, 0)
        home = self.tmp / "user"
        (home / ".distributed").mkdir(parents=True)
        for name in ("meta.yaml", "index.yaml", "routes.yaml"):
            shutil.copyfile(dist / name, home / ".distributed" / name)
        write_yaml(home / "meta.yaml", {"version": 1, "category_groups": {"ui": ["ui"]},
                                        "sources": [source("dd/src"), source("u/own")]})
        init_repo(home / "dd" / "src", one_skill("other"), self.env)
        init_repo(home / "u" / "own", one_skill("mine"), self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        r = self.run_status(home, self.env)
        self.assertEqual(r.code, 0, r.err)
        s = r.json()
        self.assertEqual(s["mode"], "user")
        self.assertEqual([(e["id"], e["registry"], e["clone"]) for e in s["distributed_sources"]],
                         [("dd/src", "distributed", "어긋남")])
        self.assertEqual([(e["id"], e["registry"]) for e in s["sources"]], [("dd/src", "local"), ("u/own", "local")])
        self.assertEqual(s["problems"], ["dd/src: 배포 사본에도 있어 사용자 목록의 항목은 쓰이지 않음"])
        self.assertEqual((s["distributed_source_count"], s["source_count"], s["total_skills"]), (1, 2, 2))
        self.assertEqual(s["orphan_clones"], [])
