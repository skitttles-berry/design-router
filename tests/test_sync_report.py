"""sync.py의 최신화: --report 판정 자료, 주소가 바뀐 source, 부분 최신화(--source, --keep-going)."""

import json
import shutil

from tests.helpers import SYNC, ScriptTestCase, commit_files, git, init_repo, load_yaml, skill_md, write_yaml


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
        self.assertEqual(data["failed_sources"], [])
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
        secret = "unit-against-yaml-secret"
        bad_index = self.tmp / "bad-index.yaml"
        bad_index.write_text(f'url: "https://example.invalid/repo?token={secret}\n', encoding="utf-8")
        cases = (
            (("--against", self.tmp / "none.yaml"), "비교할 인덱스를 읽을 수 없음"),
            (("--against", bad_index), "비교할 인덱스를 읽을 수 없음"),
            (("--baseline", bad), "앞선 보고를 읽을 수 없음"),
        )
        for args, message in cases:
            r = self.run_script(SYNC, "--home", self.home, "--report", *args)
            self.assertEqual(r.code, 1, args)
            self.assertIn(f"error: {message}", r.err)
            self.assertNotIn(secret, r.err)
            self.assertEqual((self.home / "index.yaml").read_bytes(), before)


class RefreshCase(ScriptTestCase):
    """upstream이 있는 source a/one, a/two, b/three를 모두 받아 둔 데이터 폴더."""

    IDS = ("a/one", "a/two", "b/three")

    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.old = {sid: init_repo(self.up(sid), {"s/SKILL.md": skill_md(sid[2:], "Old.")}, self.env) for sid in self.IDS}
        self.sources = [{"id": sid, "url": self.up(sid).as_uri(), "include": ["*/SKILL.md"], "category": "web"}
                        for sid in self.IDS]
        self.write_meta()
        r = self.run_script(SYNC, "--home", self.home)
        self.assertEqual((r.code, r.err), (0, ""))

    def up(self, sid):
        return self.tmp / "upstream" / sid

    def write_meta(self):
        write_yaml(self.home / "meta.yaml", {"category_groups": {"ui": ["web"]}, "sources": self.sources})

    def update_all(self):
        """모든 upstream에 새 커밋을 넣고 source별 커밋을 돌려준다."""
        return {sid: commit_files(self.up(sid), {"new/SKILL.md": skill_md(f"new-{sid[2:]}", "New.")}, self.env)
                for sid in self.IDS}

    def run_sync(self, *args):
        return self.run_script(SYNC, "--home", self.home, *args)

    def commits(self):
        return {s["id"]: s["commit"] for s in load_yaml(self.home / "index.yaml")["sources"]}

    def heads(self):
        return {sid: git(self.home / sid, "rev-parse", "HEAD", env=self.env) for sid in self.IDS}

    def files(self):
        return [(self.home / n).read_bytes() for n in ("index.yaml", "routes.yaml")]

    def origin(self, sid):
        return git(self.home / sid, "config", "--get", "remote.origin.url", env=self.env)


class OriginTest(RefreshCase):
    def move(self, sid="a/two"):
        """source의 주소를 다른 내용의 저장소로 바꾸고 (전 주소, 새 저장소의 커밋)을 돌려준다."""
        moved = self.tmp / "moved"
        commit = init_repo(moved, {"s/SKILL.md": skill_md("moved", "Moved.")}, self.env)
        src = next(s for s in self.sources if s["id"] == sid)
        before, src["url"] = src["url"], moved.as_uri()
        self.write_meta()
        return before, commit

    def warning(self, sid):
        return (f"warn: {sid}: clone 의 origin 이 meta.yaml 의 url 과 다름, "
                "이 source 를 내려받는 실행에서 새 주소로 바꿈")

    def test_origin_credentials_are_not_logged(self):
        clone = self.home / "a" / "one"
        secret = "secret-token"
        git(clone, "config", "--replace-all", "remote.origin.url",
            f"https://user:{secret}@example.invalid/private.git", env=self.env)
        r = self.run_sync("--offline")
        self.assertEqual(r.code, 0, r.err)
        self.assertNotIn(secret, r.err)
        self.assertEqual(r.err.splitlines(), [self.warning("a/one")])

    def test_fetch_uses_the_new_address(self):
        _, commit = self.move()
        shutil.rmtree(self.up("a/two"))
        r = self.run_sync()
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual(self.commits(), {**self.old, "a/two": commit})
        self.assertEqual(self.origin("a/two"), (self.tmp / "moved").as_uri())
        self.assertEqual(load_yaml(self.home / "index.yaml")["sources"][1]["skills"][0]["name"], "moved")

    def test_sources_not_downloaded_only_warn(self):
        before, _ = self.move()
        for args in (("--offline",), ("--source", "a/one")):
            with self.subTest(args):
                r = self.run_sync(*args)
                self.assertEqual((r.code, r.err.splitlines()), (0, [self.warning("a/two")]))
                self.assertEqual((self.origin("a/two"), self.commits()), (before, self.old))

    def test_trailing_slash_and_git_suffix_are_the_same_address(self):
        origins = {s["id"]: s["url"] for s in self.sources}
        for src, suffix in zip(self.sources, ("/", ".git", ".git/")):
            src["url"] += suffix
        self.write_meta()
        r = self.run_sync("--offline")
        self.assertEqual((r.code, r.err), (0, ""))
        r = self.run_sync()
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual({sid: self.origin(sid) for sid in self.IDS}, origins)

    def test_several_origins_are_replaced_when_downloading(self):
        clone = self.home / "a" / "one"
        expected = self.origin("a/one")
        git(clone, "config", "--add", "remote.origin.url", "https://example.invalid/x.git", env=self.env)
        git(clone, "config", "--add", "remote.origin.url", expected, env=self.env)
        r = self.run_script(SYNC, "--home", self.home, "--source", "a/one")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(git(clone, "config", "--get-all", "remote.origin.url", env=self.env), expected)

    def test_missing_origin_is_filled_in_when_downloading(self):
        new = self.update_all()
        git(self.home / "a" / "one", "remote", "remove", "origin", env=self.env)
        r = self.run_sync("--offline")
        self.assertEqual((r.code, r.err), (0, ""))
        r = self.run_sync()
        self.assertEqual((r.code, r.err, self.commits()), (0, "", new))

    def test_report_does_not_count_the_fixed_address_as_new(self):
        before, _ = self.move()
        data = self.run_sync("--report").json()
        self.assertEqual((data["baseline_warnings"], data["new_warnings"]), ([self.warning("a/two")], []))


class PartialRefreshTest(RefreshCase):
    def test_only_named_sources_are_downloaded(self):
        new = self.update_all()
        r = self.run_sync("--source", "A/TWO")
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual(self.commits(), {**self.old, "a/two": new["a/two"]})
        self.assertEqual(self.commits(), self.heads())
        r = self.run_sync("--source", "b/three", "--source", "a/one", "--source", "a/one")
        self.assertEqual((r.code, self.commits()), (0, new))
        self.assertEqual(list(self.commits()), list(self.IDS))
        self.assertEqual(self.run_sync("--offline").code, 0)

    def test_unknown_source_downloads_nothing(self):
        self.update_all()
        before = self.files()
        for args in ((), ("--report",), ("--keep-going",)):
            with self.subTest(args):
                r = self.run_sync("--source", "a/one", "--source", "No/Such", *args)
                self.assertEqual((r.code, r.out, r.err),
                                 (1, "", f"error: --source No/Such 가 meta.yaml 에 없음 ({self.home / 'meta.yaml'})\n"))
        self.assertEqual((self.heads(), self.files()), (self.old, before))

    def test_source_with_offline_is_a_usage_error(self):
        before = self.files()
        for args in ((), ("--report",), ("--keep-going",)):
            r = self.run_sync("--offline", "--source", "a/one", *args)
            self.assertEqual((r.code, r.out), (2, ""))
            self.assertIn("usage:", r.err)
        self.assertEqual(self.files(), before)

    def test_missing_clone(self):
        """지정한 source는 새로 받고, 지정하지 않은 source의 clone이 없으면 --offline과 같은 오류다."""
        shutil.rmtree(self.home / "a" / "two")
        before = self.files()
        missing = (f"error: a/two: clone 없음 ({self.home / 'a' / 'two'}), --offline 없이 실행하면 내려받음")
        for args in (("--offline",), ("--source", "b/three"), ("--source", "b/three", "--keep-going")):
            with self.subTest(args):
                r = self.run_sync(*args)
                self.assertEqual((r.code, r.err.splitlines()), (1, [missing]))
                self.assertEqual(self.files(), before)
        r = self.run_sync("--source", "a/two")
        self.assertEqual((r.code, r.err, self.commits()), (0, "", self.old))

    def test_partial_report(self):
        new = self.update_all()
        r = self.run_sync("--report", "--source", "a/two")
        data = r.json()
        self.assertEqual((r.code, data["deterministic"], data["failed_sources"]), (0, True, []))
        self.assertEqual([(s["id"], s["commit_after"]) for s in data["sources"]], [("a/two", new["a/two"])])


class KeepGoingTest(RefreshCase):
    def break_upstreams(self, *ids):
        for sid in ids:
            shutil.rmtree(self.up(sid))

    def failure(self, sid):
        return f"warn: {sid}: git fetch 실패, 기존 clone 으로 계속 ({self.home / sid}): "

    def test_failed_sources_keep_the_old_clone(self):
        new = self.update_all()
        self.break_upstreams("b/three", "a/one")
        r = self.run_sync("--keep-going")
        self.assertEqual(r.code, 4, r.err)
        lines = r.err.splitlines()
        self.assertEqual(len(lines), 2, r.err)
        for sid, line in zip(("a/one", "b/three"), lines):
            self.assertTrue(line.startswith(self.failure(sid) + "fatal: "), line)
        self.assertEqual(r.out.splitlines()[-1], "total: 4 skills")
        self.assertEqual(self.commits(), {**self.old, "a/two": new["a/two"]})
        # 기록한 인덱스는 지금 clone으로 다시 만든 결과와 같다.
        before = self.files()
        self.assertEqual(self.run_sync("--offline").code, 0)
        self.assertEqual(self.files(), before)

    def test_report_lists_failed_sources(self):
        new = self.update_all()
        self.break_upstreams("b/three", "a/one")
        r = self.run_sync("--report", "--keep-going")
        data = r.json()
        self.assertEqual((r.code, data["failed_sources"], data["deterministic"]), (4, ["a/one", "b/three"], True))
        self.assertEqual([(s["id"], s["commit_after"]) for s in data["sources"]], [("a/two", new["a/two"])])
        self.assertEqual(data["new_warnings"], sorted(r.warnings()))
        self.assertEqual(len(data["new_warnings"]), 2)

    def test_only_a_downloaded_source_can_fail(self):
        self.break_upstreams("a/one", "a/two")
        r = self.run_sync("--keep-going", "--source", "a/two")
        self.assertEqual((r.code, len(r.err.splitlines())), (4, 1))
        self.assertTrue(r.err.startswith(self.failure("a/two")))

    def test_no_failure_is_exit_zero(self):
        new = self.update_all()
        r = self.run_sync("--keep-going")
        self.assertEqual((r.code, r.err, self.commits()), (0, "", new))

    def test_no_effect_with_offline(self):
        self.update_all()
        self.break_upstreams("a/one")
        r = self.run_sync("--keep-going", "--offline")
        self.assertEqual((r.code, r.err, self.commits()), (0, "", self.old))

    def test_without_the_option_the_first_failure_stops(self):
        self.update_all()
        self.break_upstreams("a/two")
        before = self.files()
        for args in ((), ("--report",), ("--source", "a/two")):
            with self.subTest(args):
                r = self.run_sync(*args)
                self.assertEqual((r.code, len(r.err.splitlines())), (1, 1), r.err)
                self.assertTrue(r.err.startswith(f"error: a/two: git fetch 실패 ({self.home / 'a' / 'two'}): fatal: "), r.err)
        self.assertEqual((self.files(), self.heads()["b/three"]), (before, self.old["b/three"]))

    def test_other_git_failures_still_stop(self):
        """clone, reset, rev-parse의 실패는 --keep-going이어도 종료 코드 1이다."""
        self.update_all()
        before = self.files()
        lock = self.home / "a" / "one" / ".git" / "index.lock"
        lock.touch()
        r = self.run_sync("--keep-going")
        self.assertEqual(r.code, 1, r.err)
        self.assertTrue(r.err.startswith("error: a/one: git reset 실패"), r.err)
        lock.unlink()
        shutil.rmtree(self.home / "a" / "one")
        self.break_upstreams("a/one")
        r = self.run_sync("--keep-going")
        self.assertEqual(r.code, 1, r.err)
        self.assertTrue(r.err.startswith("error: a/one: git clone 실패"), r.err)
        shutil.rmtree(self.home / "a" / "one", ignore_errors=True)
        (self.home / "a" / "one" / ".git").mkdir(parents=True)
        r = self.run_sync("--keep-going")
        self.assertEqual((r.code, self.files()), (1, before), r.err)
        self.assertEqual(len([ln for ln in r.err.splitlines() if ln.startswith("error: a/one: git ")]), 1, r.err)
