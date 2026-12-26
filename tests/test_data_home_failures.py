"""data_home.py의 실패 처리: 갱신 실패 시각과 다시 시도하는 간격, 원격 접근의 시간 제한, 커밋 서명 실패 안내."""

import os
import shutil
import time
from datetime import datetime, timedelta, timezone

from tests.helpers import commit_files, git, load_yaml, run_module, write_yaml
from tests.test_data_home import SCRIPTS, TIME_RE, DataHomeCase, snapshot
from tests.test_data_home_hints import ENV_DOC, HINT

OLD = "2000-01-01T00:00:00Z"
SIGN_HINT = f"커밋 서명에 실패했습니다. 해결 방법은 {ENV_DOC} 의 \"증상과 해결\"에서 커밋 서명 항목을 참고하십시오."
# $SLOW에 적은 하위 명령에서만 멈추는 git이다. 나머지는 실제 git이 처리한다.
SLOW_GIT = """#!/bin/sh
case " $* " in *" $SLOW "*) sleep 60 ;; esac
exec {git} "$@"
"""


def stamp(**ago):
    return (datetime.now(timezone.utc) - timedelta(**ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class FailureCase(DataHomeCase):
    def setUp(self):
        super().setUp()
        self.failed = self.home / ".tmp-refresh-failed"
        self.checked = self.home / ".distributed" / "checked_at"

    def no_remote(self):
        self.env["DESIGN_ROUTER_DIST"] = str(self.tmp / "no-such-dist")

    def slow(self, step, *args, patch=""):
        """step에서 멈추는 git과 짧은 시간 제한으로 data_home.py를 실행한다."""
        folder = self.tmp / "bin"
        folder.mkdir(exist_ok=True)
        (folder / "git").write_text(SLOW_GIT.format(git=shutil.which("git")), encoding="utf-8")
        (folder / "git").chmod(0o755)
        env = dict(self.env, PATH=f"{folder}{os.pathsep}{self.env['PATH']}", SLOW=step)
        start = time.monotonic()
        timeout = 15.0 if step == "none" else 5.0
        r = run_module(SCRIPTS, f"""
import common, sys
common.REMOTE_CHECK_TIMEOUT = common.LIST_FETCH_TIMEOUT = common.CLONE_FETCH_TIMEOUT = {timeout}
{patch}
import data_home
sys.argv = ["data_home.py", *{args!r}, "--json"]
sys.exit(data_home.main())
""", env=env)
        self.assertLess(time.monotonic() - start, 30)
        return r


class RefreshFailureTest(FailureCase):
    def test_failure_is_recorded_and_retried_after_an_hour(self):
        self.no_remote()
        self.checked.write_text(OLD + "\n", encoding="utf-8")
        before = snapshot(self.home)
        r = self.dh("refresh-dist", "--if-stale")
        self.assertEqual(r.code, 4, r.err)
        text = self.failed.read_text(encoding="utf-8")
        self.assertRegex(text, TIME_RE[:-1] + r"\n\Z")
        self.assertEqual(self.dh("status").json()["dist"]["failed_at"], text.strip())
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual({k: v for k, v in snapshot(self.home).items() if k != self.failed.name}, before)

        # 원격이 없는데 0으로 끝나므로 원격을 확인하지 않은 것이다.
        self.failed.write_text(stamp(minutes=59) + "\n", encoding="utf-8")
        text = self.failed.read_text(encoding="utf-8")
        r = self.dh("refresh-dist", "--if-stale")
        self.assertEqual((r.code, r.json()["checked"], r.json()["changed"], r.json()["commit"]), (0, False, False, None), r.err)
        self.assertEqual(r.json()["dist_commit"], self.dist_commit)
        self.assertEqual(self.failed.read_text(encoding="utf-8"), text)

        # --if-stale이 없으면 항상 시도한다.
        self.assertEqual(self.dh("refresh-dist").code, 4)
        self.assertGreater(self.failed.read_text(encoding="utf-8"), text)

        self.failed.write_text(stamp(minutes=61) + "\n", encoding="utf-8")
        self.assertEqual(self.dh("refresh-dist", "--if-stale").code, 4)

    def test_unusable_record_does_not_block_refresh(self):
        self.checked.write_text(OLD + "\n", encoding="utf-8")
        future = stamp(days=-3650)
        for text in (b"", b"garbage\n", b"\xff\xfe", future.encode()):
            with self.subTest(text):
                self.failed.write_bytes(text)
                self.assertEqual(self.dh("status").json()["dist"]["failed_at"], future if text == future.encode() else None)
                env = dict(self.env, DESIGN_ROUTER_DIST=str(self.tmp / "no-such-dist"))
                self.assertEqual(self.dh("refresh-dist", "--if-stale", env=env).code, 4)
                self.assertRegex(self.failed.read_text(encoding="utf-8").strip(), TIME_RE)
                self.assertLess(self.failed.read_text(encoding="utf-8").strip(), stamp(minutes=-1))
        self.failed.unlink()
        self.failed.mkdir()
        r = self.dh("refresh-dist", "--if-stale")
        self.assertEqual((r.code, r.json()["checked"]), (0, True), r.err)

    def test_unreadable_checked_at_is_ignored(self):
        self.checked.write_bytes(b"\xff\xfe")
        r = self.dh("status")
        self.assertEqual((r.code, r.json()["dist"]["checked_at"]), (0, None), r.err)

    def test_record_is_removed_on_success_and_on_exit_5(self):
        d = self.own_dist()
        self.failed.write_text(stamp(minutes=5) + "\n", encoding="utf-8")
        self.assertEqual(self.dh("refresh-dist").json()["changed"], False)
        self.assertFalse(self.failed.exists())

        commit_files(d.path, {"note.txt": "x\n"}, self.env)
        self.failed.write_text(stamp(minutes=5) + "\n", encoding="utf-8")
        self.assertEqual(self.dh("refresh-dist").json()["changed"], True)
        self.assertFalse(self.failed.exists())

        commit_files(d.path, {"repo/index.yaml": "version: 3\nsources: []\n"}, self.env)
        self.failed.write_text(stamp(minutes=5) + "\n", encoding="utf-8")
        self.assertEqual(self.dh("refresh-dist").code, 5)
        self.assertFalse(self.failed.exists())

    def test_missing_branch_is_recorded(self):
        d = self.own_dist()
        git(d.path, "branch", "-m", "main", "other", env=self.env)
        self.assertEqual(self.dh("refresh-dist").code, 4)
        self.assertTrue(self.failed.exists())

    def test_checked_at_symlink_is_not_followed(self):
        outside = self.tmp / "outside-checked-at"
        self.checked.symlink_to(outside)

        r = self.dh("refresh-dist")

        self.assertEqual(r.code, 4, r.err)
        self.assertFalse(outside.exists())
        self.assertTrue(self.checked.is_symlink())

    def test_failure_marker_symlink_is_not_followed(self):
        self.no_remote()
        outside = self.tmp / "outside-failure-time"
        self.failed.symlink_to(outside)

        r = self.dh("refresh-dist")

        self.assertEqual(r.code, 4, r.err)
        self.assertFalse(outside.exists())
        self.assertTrue(self.failed.is_symlink())

    def test_local_failure_is_not_recorded(self):
        """받은 뒤 데이터 폴더에 쓰지 못한 것은 원격의 실패가 아니다."""
        d = self.own_dist()
        commit_files(d.path, {"note.txt": "x\n"}, self.env)
        r = self.slow("none", "refresh-dist", "--home", str(self.home), patch="""
def swap_dist(home, write):
    raise OSError("injected")
import distribution
distribution.swap_dist = swap_dist
""")
        self.assertEqual(r.code, 4)
        self.assertIn("배포 사본을 바꾸지 못했습니다: injected", r.err)
        self.assertFalse(self.failed.exists())


class TimeoutTest(FailureCase):
    def test_refresh(self):
        d = self.own_dist()
        commit_files(d.path, {"note.txt": "x\n"}, self.env)
        before = snapshot(self.home)
        for step in ("ls-remote", "clone", "show"):
            with self.subTest(step):
                self.failed.unlink(missing_ok=True)
                r = self.slow(step, "refresh-dist", "--home", str(self.home))
                self.assertEqual((r.code, r.out), (4, ""), r.err)
                self.assertIn(f"시간 초과: git {step} 가 5.0초 안에 끝나지 않아 중단함\n{HINT}\n", r.err)
                self.assertTrue(self.failed.exists())
                self.failed.unlink()
                self.assertEqual(snapshot(self.home), before)

    def test_setup(self):
        parent = self.tmp / "parent"
        parent.mkdir()
        for step in ("clone", "show"):
            with self.subTest(step):
                r = self.slow(step, "setup", "--home", str(parent / "home"))
                self.assertEqual(r.code, 4)
                self.assertIn(f"시간 초과: git {step}", r.err)
                self.assertIn(HINT, r.err)
                self.assertEqual(list(parent.iterdir()), [])

    def assert_ensure_times_out(self, step, *ids):
        r = self.slow(step, "ensure", *ids, "--home", str(self.home))
        self.assertEqual(r.code, 1, r.err)
        self.assertEqual(r.json(), {"ready": [], "skipped": [{"id": i, "reason": "network"} for i in ids]})
        self.assertRegex(r.err, rf"acme/kit: 시간 초과: git {step.split()[0]} 가 5\.0초 안에 끝나지 않아 중단함\n")
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".tmp")], [])

    def test_ensure_new_clone(self):
        for step in ("clone", "sparse-checkout set", "checkout"):
            with self.subTest(step):
                self.assert_ensure_times_out(step, "acme/kit/foo")
                self.assertFalse((self.home / "acme" / "kit").exists())

    def test_ensure_existing_clone(self):
        self.assertEqual(self.dh("ensure", "acme/kit/foo").code, 0)
        self.assert_ensure_times_out("sparse-checkout add", "acme/kit/bar")
        clone = self.home / "acme" / "kit"
        up = self.dist.upstream / "acme" / "kit"
        # 배포 목록이 새 커밋을 기록하면 기존 clone도 그 커밋을 받아야 한다.
        head = commit_files(up, {"README.md": "newer\n"}, self.env)
        index = self.home / ".distributed" / "index.yaml"
        data = load_yaml(index)
        data["sources"][0]["commit"] = head
        write_yaml(index, data)
        # 일부 clone에서는 cat-file이 없는 커밋을 그때 받는다.
        for step in ("cat-file", "checkout"):
            with self.subTest(step):
                self.assert_ensure_times_out(step, "acme/kit/foo")
        self.assertEqual(self.dh("ensure", "acme/kit/foo", "acme/kit/bar").code, 0)
        self.assertEqual(git(clone, "rev-parse", "HEAD", env=self.env), head)

    def test_ensure_unknown_commit(self):
        """커밋을 받을 때와, 받기에 실패한 이유를 가리려고 원격을 확인할 때도 시간을 제한한다."""
        path = self.home / ".distributed" / "index.yaml"
        data = load_yaml(path)
        data["sources"][0]["commit"] = "deadbeef" * 5
        write_yaml(path, data)
        for step in ("fetch", "ls-remote"):
            with self.subTest(step):
                self.assert_ensure_times_out(step, "acme/kit/foo")


class SigningTest(FailureCase):
    def sign(self, extra="[gpg]\n\tprogram = /usr/bin/false\n"):
        path = self.tmp / "gitconfig-signing"
        path.write_text(f"[commit]\n\tgpgsign = true\n{extra}", encoding="utf-8")
        self.env["GIT_CONFIG_GLOBAL"] = str(path)
        return path

    def test_setup(self):
        for extra in ("[gpg]\n\tprogram = /usr/bin/false\n", "[gpg]\n\tformat = ssh\n",
                      "[gpg]\n\tformat = ssh\n[user]\n\tsigningkey = /no/such/key\n"):
            with self.subTest(extra):
                config = self.sign(extra)
                before = config.read_bytes()
                target = self.tmp / "fresh"
                r = self.run_script(SCRIPTS / "data_home.py", "setup", "--home", target)
                self.assertEqual(r.code, 4)
                lines = r.err.splitlines()
                self.assertTrue(lines[0].startswith("데이터 폴더 준비 중 git 오류가 발생했습니다: "), r.err)
                self.assertEqual(lines[1:], [HINT, SIGN_HINT])
                self.assertFalse(target.exists())
                self.assertEqual(config.read_bytes(), before)

    def test_refresh(self):
        d = self.own_dist()
        head = commit_files(d.path, {"note.txt": "x\n"}, self.env)
        self.sign()
        config = (self.home / ".git" / "config").read_bytes()
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 4)
        self.assertEqual(r.err.splitlines()[1:], [SIGN_HINT])
        self.assertTrue(r.err.startswith("데이터 폴더 커밋에 실패했습니다: "), r.err)
        self.assertEqual(self.count(), 1)
        self.assertEqual((self.home / ".git" / "config").read_bytes(), config)
        self.assertEqual(load_yaml(self.home / ".distributed" / "source.yaml")["commit"], head)
        self.assertFalse(self.failed.exists())

    def test_other_commit_failure_is_not_blamed_on_signing(self):
        d = self.own_dist()
        commit_files(d.path, {"note.txt": "x\n"}, self.env)
        hook = self.home / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'error: hook' >&2\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.sign()
        r = self.dh("refresh-dist")
        self.assertEqual((r.code, r.err), (4, "데이터 폴더 커밋에 실패했습니다: error: hook\n"))

    def test_doc_has_the_entry(self):
        text = ENV_DOC.read_text(encoding="utf-8")
        section = text.partition("\n## 증상과 해결\n")[2].partition("\n## ")[0]
        self.assertIn("커밋 서명", section)
        self.assertIn("commit.gpgsign", section)
        self.assertIn("시간 초과", section)
        self.assertIn("data_home.py doctor", section)
