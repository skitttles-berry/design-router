"""sync.py --report: 최신화 판정 자료(새 경고, source별 변화, 결정성)와 비교 기준, 앞선 보고의 기준선."""

import json

from tests.helpers import SYNC, ScriptTestCase, commit_files, init_repo, load_yaml, skill_md, write_yaml


class SyncReportTest(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.up = self.tmp / "upstream" / "a" / "b"
        self.first = init_repo(self.up, {"one/SKILL.md": skill_md("one", "One.")}, self.env)
        write_yaml(self.home / "meta.yaml", {"version": 1, "category_groups": {"ui": ["web"]}, "sources": [
            {"id": "a/b", "url": self.up.as_uri(), "include": ["*/SKILL.md"], "exclude": ["gone/SKILL.md"],
             "category": "web"}]})
        r = self.run_script(SYNC, "--home", self.home)
        self.assertEqual(r.code, 0, r.err)

    def report(self, *args):
        r = self.run_script(SYNC, "--home", self.home, "--report", *args)
        self.assertEqual(r.code, 0, r.err)
        return r, json.loads(r.out)

    def test_fetched_skill_and_new_warning(self):
        head = commit_files(self.up, {"two/SKILL.md": skill_md("two")}, self.env)
        r, data = self.report()
        self.assertEqual(data["total"], 2)
        self.assertTrue(data["deterministic"])
        # 실행 전에도 있던 exclude 경고는 새 경고가 아니다.
        self.assertEqual(data["baseline_warnings"], ["warn: a/b: exclude gone/SKILL.md 에 맞는 파일 없음"])
        self.assertEqual(data["new_warnings"], ["warn: a/b/two/SKILL.md: description 없음"])
        self.assertIn("warn: a/b: exclude gone/SKILL.md 에 맞는 파일 없음", r.warnings())
        self.assertEqual(data["sources"], [{
            "id": "a/b", "before": 1, "after": 2, "commit_before": self.first, "commit_after": head,
            "added": [{"id": "a/b/two", "category": "web", "group": "ui", "description": ""}], "removed": []}])
        self.assertEqual(load_yaml(self.home / "index.yaml")["sources"][0]["commit"], head)

    def test_no_change_keeps_files(self):
        before = (self.home / "index.yaml").read_bytes()
        _, data = self.report("--offline")
        self.assertEqual((data["new_warnings"], data["sources"]), ([], []))
        self.assertEqual((self.home / "index.yaml").read_bytes(), before)

    def test_rerun_with_against_and_baseline(self):
        old = self.tmp / "old-index.yaml"
        old.write_bytes((self.home / "index.yaml").read_bytes())
        commit_files(self.up, {"two/SKILL.md": skill_md("two")}, self.env)
        first = self.tmp / "first.json"
        _, data = self.report()
        first.write_text(json.dumps(data), encoding="utf-8")
        # 사용자가 새 스킬을 제외한 뒤 내려받지 않고 다시 판정한다.
        meta = load_yaml(self.home / "meta.yaml")
        meta["sources"][0]["exclude"].append("two/SKILL.md")
        write_yaml(self.home / "meta.yaml", meta)
        _, again = self.report("--offline", "--against", old, "--baseline", first)
        self.assertEqual(again["new_warnings"], [])
        self.assertEqual([(s["before"], s["after"], s["added"]) for s in again["sources"]], [(1, 1, [])])

    def test_options_require_report(self):
        for opt in ("--against", "--baseline"):
            r = self.run_script(SYNC, "--offline", "--home", self.home, opt, self.tmp / "x")
            self.assertEqual(r.code, 2, opt)

    def test_unreadable_inputs_write_nothing(self):
        before = (self.home / "index.yaml").read_bytes()
        commit_files(self.up, {"two/SKILL.md": skill_md("two", "Two.")}, self.env)
        bad = self.tmp / "bad.json"
        bad.write_text("{}", encoding="utf-8")
        for args, message in ((("--against", self.tmp / "none.yaml"), "비교할 인덱스를 읽을 수 없음"),
                              (("--baseline", bad), "앞선 보고를 읽을 수 없음")):
            r = self.run_script(SYNC, "--home", self.home, "--report", *args)
            self.assertEqual(r.code, 1, args)
            self.assertIn(f"error: {message}", r.err)
            self.assertEqual((self.home / "index.yaml").read_bytes(), before)
