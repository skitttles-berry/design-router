"""registry_status.py: --parse-url, 등록 현황 JSON, 사용자 모드, 읽을 수 없는 폴더."""

import json
import os
import shutil
import unittest

from tests.helpers import (
    PLUGIN, REGISTRY_STATUS, ScriptTestCase, commit_files, init_repo, make_home, run_module, run_script, skill_md, sync,
    write_yaml,
)


def one_skill(name):
    return {f"skills/{name}/SKILL.md": skill_md(name, f"{name} skill.")}


def source(sid):
    return {"id": sid, "url": f"https://github.com/{sid}.git", "include": ["skills/*/SKILL.md"], "category": "ui"}


class ParseUrlTest(ScriptTestCase):
    # 주소: (id, branch, branch_candidates의 항목...)
    ACCEPT = {
        "https://github.com/o/r": ("o/r", ""),
        "https://github.com/o/r.git": ("o/r", ""),
        "https://github.com/o/r/": ("o/r", ""),
        "http://github.com/o/r": ("o/r", ""),
        "https://www.github.com/o/r": ("o/r", ""),
        "https://github.com/o/r/tree/dev": ("o/r", "dev", "dev"),
        "https://github.com/o/r/tree/dev/skills/x": ("o/r", "dev", "dev", "dev/skills", "dev/skills/x"),
        "https://github.com/o/r/blob/main/README.md": ("o/r", "main", "main", "main/README.md"),
        "git@github.com:o/r.git": ("o/r", ""),
        "ssh://git@github.com/o/r.git": ("o/r", ""),
        "o/r": ("o/r", ""),
        "Owner-1/my_repo.js": ("Owner-1/my_repo.js", ""),
        # 쿼리와 프래그먼트
        "https://github.com/o/r?tab=readme-ov-file#install": ("o/r", ""),
        "https://github.com/o/r.git#readme": ("o/r", ""),
        "https://github.com/o/r/?tab=a/b": ("o/r", ""),
        "https://github.com/o/r/blob/main/a.md?plain=1#L3-L9": ("o/r", "main", "main", "main/a.md"),
        # 스킴 없는 주소
        "github.com/o/r": ("o/r", ""),
        "www.github.com/o/r.git": ("o/r", ""),
        "github.com/o/r/tree/dev": ("o/r", "dev", "dev"),
        # 하위 경로
        "https://github.com/o/r/issues": ("o/r", ""),
        "https://github.com/o/r/pull/3": ("o/r", ""),
        "https://github.com/o/r/actions/": ("o/r", ""),
        "https://github.com/o/r.git/issues": ("o/r", ""),
        "www.github.com/o/r/pull/3/files?w=1#diff": ("o/r", ""),
        "https://github.com/o/r/releases/tag/v1/tree/x": ("o/r", ""),
        "https://github.com/o/r/trees/x": ("o/r", ""),
        # /가 든 브랜치 이름의 후보
        "https://github.com/o/r/tree/feature/x/skills": (
            "o/r", "feature", "feature", "feature/x", "feature/x/skills"),
        "https://github.com/o/r/tree/feature/x/skills/": (
            "o/r", "feature", "feature", "feature/x", "feature/x/skills"),
        "https://github.com/o/tree/tree/blob/x": ("o/tree", "blob", "blob", "blob/x"),
    }
    REJECT = [
        "https://gitlab.com/o/r", "git@gitlab.com:o/r.git", "https://github.com/o", "not a url", "o/r/extra",
        "gitlab.com/o/r", "github.com/o", "https://github.com.evil.example/o/r", "https://notgithub.com/o/r",
        "https://evil.example/?u=https://github.com/o/r", "https://github.com/?u=o/r", "",
        # source id의 규칙이 받지 않는 이름
        "o/.", "o/..", "https://github.com/o/..", "https://github.com/o/../tree/main", "https://github.com/o/...git",
        "https://github.com/o_x/r", "https://github.com/o/r%20x", "github.com/o.x/r/issues",
    ]

    def test_accepts(self):
        for text, (sid, branch, *candidates) in self.ACCEPT.items():
            with self.subTest(url=text):
                r = self.run_script(REGISTRY_STATUS, "--parse-url", text, "--json")
                self.assertEqual(r.code, 0, r.err)
                self.assertEqual(r.json(), {"id": sid, "url": f"https://github.com/{sid}.git", "branch": branch,
                                            "branch_candidates": candidates})

    def test_rejects(self):
        for text in self.REJECT:
            with self.subTest(url=text):
                r = self.run_script(REGISTRY_STATUS, "--parse-url", text)
                self.assertEqual(r.code, 1)
                self.assertEqual(r.out, "")
                self.assertRegex(r.err, r"\Aerror: [^\n]*\n\Z")

    def test_human_output(self):
        r = self.run_script(REGISTRY_STATUS, "--parse-url", "https://github.com/o/r/tree/dev")
        self.assertEqual(r.out, "id: o/r\nurl: https://github.com/o/r.git\nbranch: dev\n")

    def test_human_output_lists_several_candidates(self):
        r = self.run_script(REGISTRY_STATUS, "--parse-url", "https://github.com/o/r/tree/feature/x")
        self.assertEqual(r.out, "id: o/r\nurl: https://github.com/o/r.git\nbranch: feature\n"
                                "branch_candidates: feature, feature/x\n")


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
        for name in ("empty", "none"):
            with self.subTest(name):
                r = self.run_status(self.tmp / name, self.env)
                self.assertEqual((r.code, r.out), (3, ""))
                self.assertEqual(r.err, f"error: {self.tmp / name / 'meta.yaml'} 이 없습니다. "
                                        "design-router 데이터 폴더가 아닙니다.\n")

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


def write_list(folder, sources):
    """sources는 {source id: 스킬 이름 목록}이다. clone 없이 meta.yaml과 index.yaml만 쓴다."""
    write_yaml(folder / "meta.yaml", {"version": 1, "sources": [source(sid) for sid in sources]})
    write_yaml(folder / "index.yaml", {"version": 2, "sources": [
        {"id": sid, "commit": "c" * 40, "skills": [{"id": f"{sid}/{n}", "name": n, "group": "ui"} for n in names]}
        for sid, names in sources.items()]})


class UserHomeCase(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.dist = self.home / ".distributed"
        write_list(self.dist, {"Dist/Kit": ["one", "two"], "dist/other": ["one"]})
        write_list(self.home, {"own/kit": ["mine"]})

    def status(self):
        r = self.run_script(REGISTRY_STATUS, "--home", self.home, "--json")
        self.assertEqual(r.code, 0, r.err)
        return r.json(), r.err


class SwapStatusTest(UserHomeCase):
    def test_interrupted_swap_is_recovered(self):
        stage = self.home / ".tmp-dist-abc"
        stage.mkdir()
        self.dist.rename(stage / "old")
        s, _ = self.status()
        self.assertEqual((s["mode"], [e["id"] for e in s["distributed_sources"]]), ("user", ["Dist/Kit", "dist/other"]))
        self.assertEqual((self.dist.is_dir(), stage.exists()), (True, False))

    def test_lists_come_from_one_copy(self):
        """배포 사본의 meta.yaml을 읽은 직후 다른 프로세스가 사본을 교체해도 index.yaml은 같은 사본에서 읽는다."""
        write_list(self.tmp / "next", {"new/kit": ["one"]})
        swap = f"""
import shutil
from pathlib import Path
import common
common.swap_dist(Path({str(self.home)!r}), lambda dest: shutil.copytree({str(self.tmp / "next")!r}, dest))
"""
        r = run_module(REGISTRY_STATUS.parent, f"""
import json, os, subprocess, sys
from pathlib import Path
import registry_status
original, children = registry_status.read_yaml, []
def read_yaml(path):
    data = original(path)
    if path.parent.name == ".distributed":
        env = {{**os.environ, "PYTHONPATH": {str(PLUGIN / "scripts")!r}}}
        children.append(subprocess.Popen([sys.executable, "-B", "-c", {swap!r}], env=env))
        try:
            children[0].wait(3)
        except subprocess.TimeoutExpired:
            pass
    return data
registry_status.read_yaml = read_yaml
s = registry_status.status(Path({str(self.home)!r}))
print(json.dumps([[e["id"] for e in s["distributed_sources"]], [c.wait(30) for c in children]]))
""", env=self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(json.loads(r.out), [["Dist/Kit", "dist/other"], [0]])
        self.assertEqual([e["id"] for e in self.status()[0]["distributed_sources"]], ["new/kit"])


@unittest.skipIf(os.geteuid() == 0, "root는 권한과 관계없이 폴더를 읽는다")
class UnreadableFolderTest(UserHomeCase):
    def close(self, folder):
        self.addCleanup(folder.chmod, 0o755)
        folder.chmod(0)

    def test_owner_folder_is_skipped(self):
        write_yaml(self.home / "meta.yaml", {"version": 1, "sources": [source("own/kit"), source("own/new")]})
        for name in ("own/kit", "own/new", "own/orphan", "Dist/Kit", "zz/orphan"):
            (self.home / name).mkdir(parents=True)
        self.close(self.home / "own")
        s, err = self.status()
        self.assertEqual(s["problems"], [f"{self.home / 'own'}: 폴더를 읽을 수 없어 건너뜀 (PermissionError)"])
        self.assertEqual(s["orphan_clones"], ["zz/orphan"])
        self.assertEqual([(e["id"], e["clone"]) for e in s["sources"] + s["pending_add"]],
                         [("own/kit", "없음"), ("own/new", "없음")])
        self.assertEqual(err, "")

    def test_clone_folder_is_a_problem(self):
        init_repo(self.home / "own" / "kit", one_skill("mine"), self.env)
        self.close(self.home / "own" / "kit")
        s, _ = self.status()
        self.assertEqual(s["problems"], ["own/kit: clone HEAD를 읽을 수 없음"])
        self.assertEqual([(e["id"], e["clone"], e["head"]) for e in s["sources"]], [("own/kit", "어긋남", "")])
