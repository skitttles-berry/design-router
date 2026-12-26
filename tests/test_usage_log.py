"""data_home.py record-usage: 켰을 때만 usage.jsonl에 한 줄을 더하고, 요청 문장이나 경로를 받지 않는다."""

import json
import subprocess
import sys
import tempfile

from tests.helpers import DATA_HOME, make_home, skill_md, sync
from tests.test_data_home import SCRIPTS, TIME_RE, DataHomeCase, snapshot

FOO, BAR = "acme/kit/foo", "acme/kit/bar"
OFF = {"recorded": False, "path": None}


class UsageCase(DataHomeCase):
    def setUp(self):
        super().setUp()
        self.log = self.home / "usage.jsonl"

    def turn_on(self, extra=""):
        (self.home / "overrides.yaml").write_text(f"version: 1\nusage_log: true\n{extra}", encoding="utf-8")

    def lines(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]


class RecordUsageTest(UsageCase):
    def test_off_writes_nothing(self):
        for text in (None, "version: 1\nusage_log: false\n", "version: 2\nusage_log: true\n"):
            with self.subTest(text):
                if text:
                    (self.home / "overrides.yaml").write_text(text, encoding="utf-8")
                before = snapshot(self.home)
                r = self.dh("record-usage", "--kind", "create", "--skill", FOO)
                self.assertEqual((r.code, r.json()), (0, OFF), r.err)
                self.assertEqual(snapshot(self.home), before)

    def test_on_appends_one_line(self):
        self.turn_on("disable: [acme/kit/bar]\n")
        r = self.dh("record-usage", "--kind", "create", "--skill", FOO, "--skill", "Acme/Kit/BAR", "--group", "ui",
                    "--group", "motion", "--drafts", "3", "--chosen", "2")
        self.assertEqual((r.code, r.json()), (0, {"recorded": True, "path": str(self.log)}), r.err)
        r = self.dh("record-usage", "--kind", "run", "--skill", FOO)
        self.assertEqual(r.code, 0, r.err)
        # --skill 하나에 id를 여러 개 주어도 되고, 같은 id는 한 번만 적는다.
        self.assertEqual(self.dh("record-usage", "--kind", "run", "--skill", BAR, FOO, BAR).code, 0)
        first, second, third = self.lines()
        self.assertEqual(third["skills"], [BAR, FOO])
        self.assertEqual(list(first), ["at", "kind", "groups", "skills", "drafts", "chosen"])
        self.assertRegex(first.pop("at"), TIME_RE)
        self.assertEqual(first, {"kind": "create", "groups": ["ui", "motion"], "skills": [FOO, BAR], "drafts": 3, "chosen": 2})
        self.assertEqual(list(second), ["at", "kind", "groups", "skills"])
        self.assertEqual((second["kind"], second["groups"], second["skills"]), ("run", [], [FOO]))
        self.assertTrue(self.log.read_text(encoding="utf-8").endswith("}\n"))
        self.assertEqual(self.git("status", "--porcelain"), "?? overrides.yaml")

    def test_enabled_usage_log_does_not_follow_symlink(self):
        self.turn_on()
        outside = self.tmp / "outside"
        self.log.symlink_to(outside)

        r = self.dh("record-usage", "--kind", "run", "--skill", FOO)

        self.assertEqual(r.code, 4, r.err)
        self.assertIn("사용 기록을 쓰지 못했습니다", r.err)
        self.assertFalse(outside.exists())
        self.assertTrue(self.log.is_symlink())

    def test_usage_errors(self):
        self.turn_on()
        base = ("--kind", "create", "--skill", FOO)
        for args in ((), ("--kind", "create"), ("--skill", FOO), ("--kind", "guide", "--skill", FOO), (*base, "--drafts", "0"),
                     (*base, "--drafts", "-1"), (*base, "--drafts", "x"), (*base, "--chosen", "1"),
                     (*base, "--drafts", "3", "--chosen", "0"), (*base, "--drafts", "3", "--chosen", "4")):
            with self.subTest(args):
                r = self.dh("record-usage", *args)
                self.assertEqual((r.code, r.out), (2, ""), r.err)
                self.assertNotIn("Traceback", r.err)
        self.assertFalse(self.log.exists())
        # 꺼져 있어도 사용법 오류는 같다.
        (self.home / "overrides.yaml").unlink()
        self.assertEqual(self.dh("record-usage", *base, "--chosen", "1").code, 2)

    def test_no_argument_carries_request_text_or_paths(self):
        self.turn_on()
        base = ("--kind", "run", "--skill", FOO)
        text = "로그인 화면을 만들어 줘"
        for args in ((*base, text), (*base, "--request", text), (*base, "--project", "/tmp/x"), (*base, "--file", "a.html"),
                     (*base, "--note", text), (*base, "--skill", text), (*base, "--skill", f"acme/kit/{text}"),
                     (*base, "--skill", "/tmp/project/a.html"), (*base, "--skill", "acme/kit/a.html"), (*base, "--group", text),
                     (*base, "--group", "/tmp/project"), ("--kind", text, "--skill", FOO)):
            with self.subTest(args):
                r = self.dh("record-usage", *args)
                self.assertEqual((r.code, r.out), (2, ""), r.err)
        self.assertFalse(self.log.exists())

    def test_author_mode_never_writes(self):
        home = self.tmp / "author"
        meta = {"version": 1, "sources": [{"id": "a/b", "url": "u", "include": ["s/SKILL.md"], "category": "ui"}]}
        make_home(home, meta, {"a/b": {"s/SKILL.md": skill_md("s", "S.")}}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        (home / "overrides.yaml").write_text("version: 1\nusage_log: true\n", encoding="utf-8")
        before = snapshot(home)
        r = self.run_script(DATA_HOME, "record-usage", "--kind", "run", "--skill", "a/b/s", "--home", home, "--json")
        self.assertEqual((r.code, r.json(), r.err), (0, OFF, ""))
        self.assertEqual(snapshot(home), before)

    def test_exit_codes(self):
        args = ("record-usage", "--kind", "run", "--skill", FOO, "--json")
        self.assertEqual(self.run_script(DATA_HOME, *args, "--home", self.tmp / "none").code, 3)
        self.turn_on()
        self.log.mkdir()
        r = self.dh(*args)
        self.assertEqual((r.code, r.out), (4, ""))
        self.assertIn("사용 기록을 쓰지 못했습니다", r.err)

    def test_unterminated_line_is_closed(self):
        self.turn_on()
        self.log.write_text('{"at": "2000', encoding="utf-8")
        self.assertEqual(self.dh("record-usage", "--kind", "run", "--skill", FOO).code, 0)
        broken, line = self.log.read_text(encoding="utf-8").splitlines()
        self.assertEqual((broken, json.loads(line)["skills"]), ('{"at": "2000', [FOO]))

    def test_concurrent_appends(self):
        self.turn_on()
        code = f"""
import sys, data_home
sys.argv = ["data_home.py", "record-usage", "--kind", "run", "--skill", {FOO!r}, "--home", {str(self.home)!r}]
for _ in range(20):
    assert data_home.main() == 0
"""
        writers = [subprocess.Popen([sys.executable, "-B", "-c", code], env={**self.env, "PYTHONPATH": str(SCRIPTS)},
                                    cwd=tempfile.gettempdir(), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                   for _ in range(4)]
        for p in writers:
            self.assertEqual((p.communicate(timeout=60)[1], p.returncode), ("", 0))
        self.assertEqual([e["skills"] for e in self.lines()], [[FOO]] * 80)
