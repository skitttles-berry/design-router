"""registry_status.py: --parse-url, 등록 현황 JSON, 사용자 모드, 사용자 설정, 읽을 수 없는 폴더."""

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
        "https://unit-user:unit-secret@github.com/o/r", "https://token@github.com/o/r", "ssh://git:unit-secret@github.com/o/r.git",
        "unit-user:unit-secret@github.com:o/r.git",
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
                self.assertNotIn("unit-secret", r.err)
                self.assertRegex(r.err, r"\Aerror: [^\n]*\n\Z")

    def test_status_redacts_credential_url(self):
        home = self.tmp / "credential-url"
        make_home(home, {"version": 1, "sources": []}, {}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        direct = source("a/b")
        direct["url"] = "https://unit-user:unit-secret@github.com/a/b.git"
        query = source("c/d")
        query["url"] = "https://github.com/c/d?access_token=unit-query-secret"
        fragment = source("e/f")
        fragment["url"] = "https://github.com/e/f#unit-fragment-secret"
        scp = source("g/h")
        scp["url"] = "unit-user:unit-scp-secret@github.com:g/h.git"
        malformed = source("i/j")
        malformed["url"] = "https://[::1/repo.git?access_token=unit-malformed-secret"
        schemeless = source("k/l")
        schemeless["url"] = "github.com/k/l?access_token=unit-schemeless-secret"
        bad_userinfo = source("m/n")
        bad_userinfo["url"] = "git:unit-userinfo-secret@github.com/m/n"
        newline_userinfo = source("p/q")
        newline_userinfo["url"] = "http://user:unit-status-linebreak-secret\n@127.0.0.1:1/repo.git"
        newline_query = source("r/s")
        newline_query["url"] = "https://github.com/r/s?token=unit-status-query-first\nunit-status-query-second"
        newline_fragment = source("t/u")
        newline_fragment["url"] = "https://github.com/t/u#unit-status-fragment-first\nunit-status-fragment-second"
        query_only = source("v/w")
        query_only["url"] = "?token=unit-status-query-only-secret"
        scheme_relative = source("x/y")
        scheme_relative["url"] = "//github.com/x/y?token=unit-status-relative-secret"
        write_yaml(home / "meta.yaml", {"version": 1, "sources": [direct, query, fragment, scp, malformed, schemeless,
                                                                      bad_userinfo, newline_userinfo, newline_query,
                                                                      newline_fragment, query_only, scheme_relative]})
        secrets = ("unit-secret", "unit-query-secret", "unit-fragment-secret", "unit-scp-secret",
                   "unit-malformed-secret", "unit-schemeless-secret", "unit-userinfo-secret", "unit-status-linebreak-secret",
                   "unit-status-query-first", "unit-status-query-second", "unit-status-fragment-first",
                   "unit-status-fragment-second", "unit-status-query-only-secret", "unit-status-relative-secret")
        r = self.run_script(REGISTRY_STATUS, "--home", home, "--json")
        self.assertEqual(r.code, 0, r.err)
        for secret in secrets:
            self.assertNotIn(secret, r.out + r.err)
        self.assertIn("<redacted>@github.com/a/b.git", r.out)
        self.assertIn("https://github.com/c/d?<redacted>", r.out)
        self.assertIn("https://github.com/e/f#<redacted>", r.out)
        self.assertIn("<redacted>@github.com:g/h.git", r.out)
        self.assertIn("URL에 사용자 이름", r.out)
        human = self.run_script(REGISTRY_STATUS, "--home", home)
        for secret in secrets:
            self.assertNotIn(secret, human.out + human.err)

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
        self.assertIsNone(s["overrides"])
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


class UnsafePathStatusTest(ScriptTestCase):
    def test_registered_clone_symlink_does_not_read_external_head(self):
        home = self.tmp / "registered"
        write_list(home, {"own/kit": ["mine"]})
        external = self.tmp / "external"
        head = init_repo(external, one_skill("mine"), self.env)
        (home / "own").mkdir()
        (home / "own" / "kit").symlink_to(external, target_is_directory=True)

        result = run_script(REGISTRY_STATUS, "--home", home, "--json", env=self.env)
        self.assertEqual(result.code, 0, result.err)
        status = result.json()
        self.assertEqual([(item["clone"], item["head"]) for item in status["sources"]], [("어긋남", "")])
        self.assertNotIn(head, result.out + result.err)
        self.assertIn("own/kit: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀", status["problems"])
        self.assertFalse(status["orphan_clones"])

    def test_pending_add_does_not_follow_external_clone_symlink(self):
        home = self.tmp / "pending"
        write_list(home, {"own/kit": ["mine"]})
        write_yaml(home / "index.yaml", {"version": 2, "sources": []})
        external = self.tmp / "external"
        init_repo(external, one_skill("mine"), self.env)
        (home / "own").mkdir()
        (home / "own" / "kit").symlink_to(external, target_is_directory=True)

        result = run_script(REGISTRY_STATUS, "--home", home, "--json", env=self.env)
        self.assertEqual(result.code, 0, result.err)
        status = result.json()
        self.assertEqual(status["pending_add"], [{"id": "own/kit", "url": "https://github.com/own/kit.git",
                                                   "clone": "확인 불가"}])
        self.assertIn("own/kit: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀", status["problems"])

    def test_invalid_source_ids_are_not_used_as_paths(self):
        home = self.tmp / "invalid"
        write_yaml(home / "meta.yaml", {"version": 1, "sources": [source("../external")]})
        write_yaml(home / "index.yaml", {"version": 2, "sources": [
            {"id": "../external", "commit": "a" * 40, "skills": []},
        ]})

        result = run_script(REGISTRY_STATUS, "--home", home, "--json", env=self.env)
        self.assertEqual(result.code, 0, result.err)
        status = result.json()
        self.assertEqual((status["sources"], status["pending_add"], status["pending_remove"]), ([], [], []))
        self.assertEqual(status["problems"], [
            "meta.yaml sources[0]: id 형식이 잘못됨",
            "index.yaml sources[0]: id 형식이 잘못됨",
        ])


class IndexStatusCountingTest(ScriptTestCase):
    def test_non_list_skills_are_reported_and_counted_as_zero(self):
        home = self.tmp / "non-list-skills"
        write_list(home, {"own/kit": []})
        write_yaml(home / "index.yaml", {"version": 2, "sources": [{
            "id": "own/kit", "commit": "a" * 40, "skills": "broken",
        }]})

        result = run_script(REGISTRY_STATUS, "--home", home, "--json", env=self.env)
        self.assertEqual(result.code, 0, result.err)
        status = result.json()
        self.assertEqual(status["sources"][0]["skills"], 0)
        self.assertEqual(status["problems"], ["index.yaml sources[0]: skills 가 목록이 아님"])

    def test_invalid_skill_entries_are_reported_and_skipped(self):
        home = self.tmp / "home"
        write_list(home, {"own/kit": ["broken"]})
        write_yaml(home / "index.yaml", {"version": 2, "sources": [{
            "id": "own/kit", "commit": "a" * 40,
            "skills": [None, {"id": ["not-a-string"], "name": "broken", "group": "ui"}],
        }]})

        result = run_script(REGISTRY_STATUS, "--home", home, "--json", env=self.env)
        self.assertEqual(result.code, 0, result.err)
        status = result.json()
        self.assertEqual(status["sources"][0]["skills"], 0)
        self.assertEqual((status["total_skills"], status["groups"], status["ungrouped"]), (0, {}, 0))
        self.assertEqual(status["problems"], [
            "own/kit: index.yaml skills[0]: 항목이 매핑이 아님",
            "own/kit: index.yaml skills[1]: id 형식이 잘못됨",
        ])

    def test_skill_id_counts_ignore_case(self):
        home = self.tmp / "case-duplicate"
        write_list(home, {"own/kit": []})
        write_yaml(home / "index.yaml", {"version": 2, "sources": [{
            "id": "own/kit", "commit": "a" * 40,
            "skills": [
                {"id": "own/kit/Button", "name": "Button", "group": "ui"},
                {"id": "own/kit/button", "name": "button", "group": "web"},
            ],
        }]})

        result = run_script(REGISTRY_STATUS, "--home", home, "--json", env=self.env)
        self.assertEqual(result.code, 0, result.err)
        status = result.json()
        self.assertEqual((status["total_skills"], status["groups"], status["ungrouped"]), (1, {"ui": 1}, 0))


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

    def human(self):
        r = self.run_script(REGISTRY_STATUS, "--home", self.home)
        self.assertEqual(r.code, 0, r.err)
        return r.out


class OverridesStatusTest(UserHomeCase):
    EMPTY = {"disabled_sources": [], "disabled_skills": [], "priority": {}, "usage_log": False}

    def write(self, text):
        (self.home / "overrides.yaml").write_text(text, encoding="utf-8")

    def test_no_settings(self):
        plain = self.human()
        for text in (None, "version: 1\n", "version: 1\ndisable: []\npriority: {}\nusage_log: false\n"):
            with self.subTest(text):
                if text:
                    self.write(text)
                s, err = self.status()
                self.assertEqual((s["overrides"], s["problems"], err), (self.EMPTY, [], ""))
                self.assertEqual(self.human(), plain)
        self.assertNotIn("사용자 설정", plain)

    def test_settings_do_not_change_counts(self):
        before, _ = self.status()
        self.write("version: 1\ndisable: [DIST/other, dist/kit/TWO, own/kit]\n"
                   "priority: {dist/kit: 5, own/kit/mine: 0}\nusage_log: true\n")
        after, err = self.status()
        self.assertEqual((after["overrides"], err), ({
            "disabled_sources": ["DIST/other", "own/kit"], "disabled_skills": ["dist/kit/TWO"],
            "priority": {"dist/kit": 5, "own/kit/mine": 0}, "usage_log": True}, ""))
        self.assertEqual({**after, "overrides": None}, {**before, "overrides": None})
        self.assertEqual((after["total_skills"], after["groups"]), (4, {"ui": 4}))

    def test_human_section(self):
        plain = self.human()
        self.write("version: 1\ndisable: [dist/other, dist/kit/two]\npriority: {dist/kit: 5, own/kit/mine: 0}\n")
        section = ("[사용자 설정] 위 수치에는 끈 스킬도 포함\n끈 source: dist/other\n끈 스킬: dist/kit/two\n"
                   "우선순위: dist/kit=5, own/kit/mine=0\n사용 기록: 꺼짐\n")
        self.assertEqual(self.human(), plain.replace("[문제]\n", section + "[문제]\n"))
        self.write("version: 1\nusage_log: true\n")
        self.assertIn("끈 source: 없음\n끈 스킬: 없음\n우선순위: 없음\n사용 기록: 켜짐\n", self.human())

    def test_unknown_ids_are_problems(self):
        self.write("version: 1\ndisable: [no/such, own/kit/gone, own/kit]\npriority: {NO/such: 1, dist/kit/none: 2}\n")
        s, err = self.status()
        self.assertEqual(s["problems"], [f"overrides.yaml: 등록 목록에 없는 id {i}"
                                         for i in ("no/such", "own/kit/gone", "dist/kit/none")])
        self.assertEqual(s["overrides"]["disabled_sources"], ["own/kit"])
        self.assertEqual(s["overrides"]["disabled_skills"], ["no/such", "own/kit/gone"])
        self.assertEqual(err, "")

    def test_format_problem(self):
        self.write("version: 1\ndisable: own/kit\nusage_log: true\n")
        s, err = self.status()
        self.assertEqual(s["overrides"], self.EMPTY)
        self.assertEqual(s["problems"], ["overrides.yaml 을 적용하지 않음: disable 이 문자열 목록이 아님"])
        self.assertEqual(err, f"warn: overrides.yaml 을 적용하지 않음 ({self.home / 'overrides.yaml'}): "
                              "disable 이 문자열 목록이 아님\n")
        self.assertNotIn("사용자 설정", self.human())

    def test_declared_but_not_indexed_source_is_known(self):
        write_yaml(self.home / "meta.yaml", {"version": 1, "sources": [source("own/kit"), source("own/new")]})
        self.write("version: 1\ndisable: [own/new]\n")
        s, _ = self.status()
        self.assertEqual((s["overrides"]["disabled_sources"], s["problems"]), (["own/new"], []))

    def test_unreadable_list_does_not_make_ids_unknown(self):
        self.write("version: 1\ndisable: [dist/other, dist/kit/one, own/kit/mine, no/such]\n")
        (self.dist / "index.yaml").unlink()
        s, _ = self.status()
        self.assertEqual(s["problems"], [
            ".distributed/index.yaml 없음",
            "overrides.yaml: 읽지 못한 목록이 있어 등록 여부를 확인하지 못한 id 2개",
        ])
        # source id는 meta.yaml에서도 알 수 있으므로 그대로 나눈다.
        self.assertEqual(s["overrides"]["disabled_sources"], ["dist/other"])

        self.write("version: 1\ndisable: [own/kit/mine]\n")
        self.assertEqual(self.status()[0]["problems"], [".distributed/index.yaml 없음"])

    def test_damaged_lists_do_not_make_ids_unknown(self):
        self.write("version: 1\ndisable: [no/such]\n")
        unchecked = "overrides.yaml: 읽지 못한 목록이 있어 등록 여부를 확인하지 못한 id 1개"
        for name in ("index.yaml", ".distributed/meta.yaml"):
            original = (self.home / name).read_text(encoding="utf-8")
            for text in ("", "[]\n", "version: 2\n", "sources: {}\n", "a: [\n"):
                with self.subTest(name=name, text=text):
                    (self.home / name).write_text(text, encoding="utf-8")
                    problems = self.status()[0]["problems"]
                    self.assertIn(unchecked, problems)
                    self.assertFalse([p for p in problems if "등록 목록에 없는" in p])
            (self.home / name).write_text(original, encoding="utf-8")

    def test_author_mode_ignores_file(self):
        shutil.rmtree(self.dist)
        for text in ("version: 1\ndisable: [own/kit, no/such]\n", "broken: [\n"):
            with self.subTest(text):
                self.write(text)
                s, err = self.status()
                self.assertEqual((s["mode"], s["overrides"], s["problems"], err), ("author", None, [], ""))
                self.assertNotIn("사용자 설정", self.human())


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
import data_folder_state as state
state.swap_dist(Path({str(self.home)!r}), lambda dest: shutil.copytree({str(self.tmp / "next")!r}, dest))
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
        self.assertEqual(s["problems"], [
            "own/kit: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀",
            "own/new: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀",
            f"{self.home / 'own'}: 폴더를 읽을 수 없어 건너뜀 (PermissionError)",
        ])
        self.assertEqual(s["orphan_clones"], ["zz/orphan"])
        self.assertEqual([(e["id"], e["clone"]) for e in s["sources"] + s["pending_add"]],
                         [("own/kit", "어긋남"), ("own/new", "확인 불가")])
        self.assertEqual(err, "")

    def test_clone_folder_is_a_problem(self):
        init_repo(self.home / "own" / "kit", one_skill("mine"), self.env)
        self.close(self.home / "own" / "kit")
        s, _ = self.status()
        self.assertEqual(s["problems"], ["own/kit: clone 경로의 안전성을 확인할 수 없어 상태를 건너뜀"])
        self.assertEqual([(e["id"], e["clone"], e["head"]) for e in s["sources"]], [("own/kit", "어긋남", "")])
