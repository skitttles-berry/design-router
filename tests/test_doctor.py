"""data_home.py doctor: 점검의 이름, 순서, 상태, 종료 코드와 데이터 폴더를 바꾸지 않음."""

import json
import os
import shutil

from tests.helpers import DATA_HOME, Result, load_yaml, make_home, run_module, skill_md, sync, write_yaml
from tests.test_data_home import SCRIPTS, DataHomeCase
from tests.test_data_home_failures import SLOW_GIT
from tests.test_dist_swap import snapshot

NAMES = ["git", "uv", "data_folder", "writable", "pending_index_write", "dist_swap", "lists", "format_version",
         "leftovers", "overrides", "repo", "commit_signing", "dist_url_credentials", "dist_remote"]
NO_FOLDER = {n: "skipped" for n in NAMES} | {"git": "ok", "uv": "ok", "data_folder": "warn"}
NO_MODE = {"lists": "skipped", "format_version": "skipped", "overrides": "skipped", "repo": "skipped",
           "commit_signing": "skipped", "dist_url_credentials": "skipped"}


class DoctorTest(DataHomeCase):
    def doctor(self, *args, home=None, env=None):
        """점검을 실행하고 데이터 폴더의 항목, 내용, 수정 시각이 그대로인지 확인한다."""
        home = home or self.home

        def state():
            if not os.path.lexists(home):
                return sorted(p.name for p in home.parent.iterdir())
            return home.stat().st_mtime_ns, snapshot(home) if home.is_dir() else home.read_bytes()
        before = state()
        r = self.run_script(DATA_HOME, "doctor", "--home", home, "--json", *args, env=env)
        self.assertEqual(state(), before)
        return self.check(r, home)

    def check(self, r, home):
        self.assertNotIn("Traceback", r.err)
        data = r.json()
        self.assertEqual(list(data), ["home", "mode", "ok", "checks"])
        self.assertEqual(data["home"], str(home))
        self.assertEqual([c["name"] for c in data["checks"]], NAMES)
        for c in data["checks"]:
            self.assertEqual(list(c), ["name", "status", "detail"])
            self.assertIn(c["status"], ("ok", "warn", "fail", "skipped"))
            self.assertRegex(c["detail"], r"\A[^\n]+\Z")
        self.assertIs(data["ok"], all(c["status"] != "fail" for c in data["checks"]))
        self.assertEqual(r.code, 0 if data["ok"] else 1, r.err)
        self.detail = {c["name"]: c["detail"] for c in data["checks"]}
        return data["mode"], {c["name"]: c["status"] for c in data["checks"]}

    def expect(self, got, mode="user", **changed):
        base = {n: "ok" for n in NAMES} | {"dist_remote": "skipped"}
        if mode != "user":
            base["dist_url_credentials"] = "skipped"
        self.assertEqual(got, (mode, base | changed), self.detail)

    def test_healthy(self):
        self.expect(self.doctor(), dist_remote="ok")
        self.assertIn("git version", self.detail["git"])
        self.assertIn("uv ", self.detail["uv"])
        self.expect(self.doctor("--offline"))

    def test_human_output(self):
        r = self.run_script(DATA_HOME, "doctor", "--offline", "--home", self.home)
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("mode: user\nok: true\nchecks:\n  - name=git, status=ok, ", r.out)

    def test_usage_error(self):
        self.assertEqual(self.run_script(DATA_HOME, "doctor", "--fix", "--home", self.home).code, 2)

    def test_missing_and_empty_folder(self):
        home = self.tmp / "none"
        self.assertEqual(self.doctor("--offline", home=home), (None, NO_FOLDER))
        self.assertIn("처음 준비", self.detail["data_folder"])
        # 처음 준비가 실패한 원인을 찾도록 배포 주소는 폴더가 없어도 확인한다.
        self.assertEqual(self.doctor(home=home), (None, NO_FOLDER | {"dist_remote": "ok"}))
        self.assertFalse(home.exists())
        home.mkdir()
        self.expect(self.doctor("--offline", home=home), mode=None, data_folder="warn", **NO_MODE)
        self.assertIn("처음 준비", self.detail["data_folder"])

    def test_unknown_folder_and_file(self):
        folder = self.tmp / "other"
        folder.mkdir()
        (folder / "note.txt").write_text("x", encoding="utf-8")
        self.expect(self.doctor("--offline", home=folder), mode=None, data_folder="fail", **NO_MODE)
        self.assertEqual(self.doctor("--offline", home=folder / "note.txt"), (None, NO_FOLDER | {"data_folder": "fail"}))
        (self.home / "meta.yaml").unlink()
        self.expect(self.doctor("--offline"), mode=None, data_folder="fail", **NO_MODE)

    def test_author_mode(self):
        home = self.tmp / "author"
        meta = {"version": 1, "sources": [{"id": "a/b", "url": "u", "include": ["s/SKILL.md"], "category": "ui"}]}
        make_home(home, meta, {"a/b": {"s/SKILL.md": skill_md("s", "S.")}}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        (home / "overrides.yaml").write_text("broken", encoding="utf-8")
        self.expect(self.doctor(home=home), mode="author", overrides="skipped", repo="skipped", commit_signing="skipped")

    def test_writable(self):
        for name in ("", ".git", ".distributed"):
            with self.subTest(name):
                folder = self.home / name
                folder.chmod(0o555)
                self.addCleanup(folder.chmod, 0o755)
                if os.access(folder, os.W_OK):
                    self.skipTest("현재 사용자가 읽기 전용 폴더에도 쓸 수 있음")
                self.expect(self.doctor("--offline"), writable="fail")
                self.assertIn(str(folder), self.detail["writable"])
                folder.chmod(0o755)

    def test_unreadable_folder(self):
        for perm in (0o000, 0o444, 0o111):
            with self.subTest(oct(perm)):
                self.home.chmod(perm)
                self.addCleanup(self.home.chmod, 0o755)
                if os.access(self.home, os.W_OK):
                    self.skipTest("현재 사용자가 모든 폴더에 접근할 수 있음")
                mode, got = self.check(self.run_script(DATA_HOME, "doctor", "--offline", "--home", self.home, "--json"), self.home)
                self.assertEqual((got["writable"], got["data_folder"] if perm != 0o111 else "fail"), ("fail", "fail"), self.detail)
                self.home.chmod(0o755)

    def interrupt(self, code):
        r = run_module(SCRIPTS, f"import data_folder_state as state, os, shutil\nfrom pathlib import Path\nhome = Path({str(self.home)!r})\n{code}",
                       env=self.env)
        self.assertEqual(r.code, 23, r.err)

    def test_interrupted_index_write(self):
        self.interrupt("""
shutil.copyfile = lambda src, dst, original=shutil.copyfile: os._exit(23) if Path(dst).parent == home else original(src, dst)
state.write_generated_pair(home, {"index.yaml": "a: 1\\n", "routes.yaml": "a: 1\\n"})
""")
        self.expect(self.doctor("--offline"), pending_index_write="warn", lists="skipped", format_version="skipped")
        (self.home / ".tmp-sync-transaction").write_text("garbage", encoding="utf-8")
        got = self.doctor("--offline")
        self.expect(got, pending_index_write="warn", lists="skipped", format_version="skipped", leftovers="warn")

    def test_interrupted_swap(self):
        """모드는 user이고, 배포 주소는 남은 이전 사본에서 읽는다."""
        source = self.home / ".distributed" / "source.yaml"
        data = load_yaml(source)
        data["url"] = str(self.tmp / "from-old-copy")
        write_yaml(source, data)
        self.interrupt("""
original = os.rename
def rename(src, dst):
    original(src, dst)
    os._exit(23)
os.rename = rename
state.swap_dist(home, lambda new: new.mkdir())
""")
        env = {k: v for k, v in self.env.items() if k != "DESIGN_ROUTER_DIST"}
        self.expect(self.doctor(env=env), dist_swap="warn", lists="skipped", format_version="skipped", dist_remote="warn")
        self.assertIn("from-old-copy", self.detail["dist_remote"])
        self.assertFalse((self.home / ".distributed").exists())

    def test_broken_lists(self):
        for name in (".distributed/index.yaml", ".distributed/meta.yaml", "routes.yaml"):
            path = self.home / name
            text = path.read_bytes()
            for broken in (b": [", b"- a\n", b"\xff", None):
                with self.subTest(name, broken=broken):
                    path.write_bytes(broken) if broken else path.unlink()
                    self.expect(self.doctor("--offline"), lists="fail", format_version="skipped")
                    # 공용 모듈은 UTF-8이 아닌 생성 파일의 이름을 알려 주지 않으므로 폴더까지만 확인한다.
                    self.assertIn(str(path.parent if broken == b"\xff" else path), self.detail["lists"])
            path.write_bytes(text)
        (self.home / "index.yaml").write_text("version: 2\nsources: [1]\n", encoding="utf-8")
        self.expect(self.doctor("--offline"), lists="fail", format_version="skipped")

    def test_format_version(self):
        secret = "unit-doctor-version-secret"
        cases = (("index.yaml", "version: 3\nsources: x\n"),
                 (".distributed/routes.yaml", "version: 2\nskills: []\n"),
                 ("index.yaml", f'version: "https://user:{secret}@example.invalid/repo.git"\nsources: []\n'))
        for name, text in cases:
            path = self.home / name
            before = path.read_bytes()
            path.write_text(text, encoding="utf-8")
            self.expect(self.doctor("--offline"), format_version="fail")
            self.assertIn(str(path), self.detail["format_version"])
            self.assertNotIn(secret, self.detail["format_version"])
            path.write_bytes(before)

    def test_leftovers(self):
        (self.home / ".tmp-refresh-failed").write_text("2000-01-01T00:00:00Z\n", encoding="utf-8")
        self.expect(self.doctor("--offline"))
        (self.home / ".tmp-clone-b").mkdir()
        (self.home / ".tmp-a").touch()
        self.expect(self.doctor("--offline"), leftovers="warn")
        self.assertIn(".tmp-a, .tmp-clone-b", self.detail["leftovers"])
        self.assertNotIn(".tmp-refresh-failed", self.detail["leftovers"])

    def test_overrides(self):
        path = self.home / "overrides.yaml"
        path.write_text("version: 1\ndisable: [ACME/kit, acme/kit/foo]\npriority: {acme/kit/bar: 1}\n", encoding="utf-8")
        self.expect(self.doctor("--offline"))
        path.write_text("version: 1\ndisable: [acme/kit, gone/repo]\npriority: {acme/kit/none: 1}\n", encoding="utf-8")
        self.expect(self.doctor("--offline"), overrides="warn")
        self.assertIn("gone/repo, acme/kit/none", self.detail["overrides"])
        # 목록을 읽지 못하면 없는 id인지 알 수 없다.
        (self.home / "index.yaml").rename(self.tmp / "index.yaml")
        self.expect(self.doctor("--offline"), lists="fail", format_version="skipped", overrides="skipped")
        path.write_text("version: 2\n", encoding="utf-8")
        self.expect(self.doctor("--offline"), lists="fail", format_version="skipped", overrides="warn")
        self.assertIn("version 이 1이 아님", self.detail["overrides"])

    def test_repo(self):
        env = {k: v for k, v in self.env.items() if not k.startswith(("GIT_AUTHOR", "GIT_COMMITTER"))}
        config = self.tmp / "config-only"
        config.write_text("[user]\n\tuseConfigOnly = true\n", encoding="utf-8")
        env["GIT_CONFIG_GLOBAL"] = str(config)
        self.expect(self.doctor("--offline", env=env))
        self.git("config", "--unset", "user.email")
        self.expect(self.doctor("--offline", env=env), repo="fail")
        # 상위 폴더가 git 저장소여도 데이터 폴더 자신의 저장소가 아니면 실패다.
        self.git("init", "-q", self.tmp)
        shutil.rmtree(self.home / ".git")
        self.expect(self.doctor("--offline"), repo="fail", commit_signing="skipped")

    def test_commit_signing(self):
        self.git("config", "commit.gpgsign", "true")
        self.expect(self.doctor("--offline"), commit_signing="warn")
        self.git("config", "commit.gpgsign", "false")
        self.expect(self.doctor("--offline"))

    def test_dist_remote(self):
        env = dict(self.env, DESIGN_ROUTER_DIST="file:///no/such")
        self.expect(self.doctor(env=env), dist_remote="warn")
        self.expect(self.doctor("--offline", env=env))

        for url, secret in (
            ("https://user:unit-secret@example.invalid/repo.git", "unit-secret"),
            ("https://[::1/repo.git?access_token=unit-malformed-secret", "unit-malformed-secret"),
            ("github.com/o/r?access_token=unit-schemeless-secret", "unit-schemeless-secret"),
            ("git:unit-userinfo-secret@example.invalid/repo.git", "unit-userinfo-secret"),
            ("http://user:unit-doctor-linebreak-secret\n@127.0.0.1:1/repo.git", "unit-doctor-linebreak-secret"),
        ):
            env["DESIGN_ROUTER_DIST"] = url
            self.expect(self.doctor(env=env), dist_remote="fail")
            self.assertNotIn(secret, self.detail["dist_remote"])
        self.expect(self.doctor("--offline", env=env))

    def test_stored_dist_credentials_are_checked_with_env_override(self):
        urls = (
            "https://user:unit-secret@example.invalid/repo.git",
            "https://example.invalid/repo.git?token=unit-query-secret",
            "git:unit-scp-secret@example.invalid:repo.git",
            "https://[::1/repo.git?access_token=unit-malformed-secret",
            "github.com/o/r?access_token=unit-schemeless-secret",
            "git:unit-userinfo-secret@example.invalid/repo.git",
        )
        env = dict(self.env, DESIGN_ROUTER_DIST="file:///no/such")
        secrets = ("unit-secret", "unit-query-secret", "unit-scp-secret", "unit-malformed-secret",
                   "unit-schemeless-secret", "unit-userinfo-secret")
        for url, secret in zip(urls, secrets):
            with self.subTest(url_kind=secret):
                write_yaml(self.home / ".distributed" / "source.yaml", {"url": url, "ref": "main"})
                self.expect(self.doctor("--offline", env=env), dist_url_credentials="fail")
                self.assertNotIn(secret, self.detail["dist_url_credentials"])

    def test_invalid_list_yaml_redacts_credentials(self):
        secret = "unit-doctor-yaml-secret"
        (self.home / ".distributed" / "meta.yaml").write_text(
            f'version: 1\nsources:\n  - id: acme/kit\n    url: "https://example.invalid/repo.git?token={secret}\n',
            encoding="utf-8",
        )

        parsed = run_module(SCRIPTS, f"""
from pathlib import Path
from registry import ListError
print(ListError(Path("meta.yaml"), "user", "ScannerError: bad value https://user:{secret}@example.invalid/repo.git"))
""", env=self.env)
        self.assertEqual((parsed.code, parsed.err), (0, ""))
        self.assertNotIn(secret, parsed.out)
        self.assertIn("<redacted>@example.invalid", parsed.out)

        mode, checks = self.doctor("--offline")
        self.assertEqual((mode, checks["lists"]), ("user", "fail"))

        self.assertNotIn(secret, self.detail["lists"])

    def run_with_path(self, folder, *args, limit=30, **env):
        code = f"""
import common, sys
common.REMOTE_CHECK_TIMEOUT = {limit}
import data_home
sys.argv = ["data_home.py", "doctor", "--home", {str(self.home)!r}, "--json", *{args!r}]
sys.exit(data_home.main())
"""
        before = snapshot(self.home)
        r: Result = run_module(SCRIPTS, code, env=dict(self.env, PATH=str(folder), **env))
        self.assertEqual(snapshot(self.home), before)
        return self.check(r, self.home)

    def test_remote_timeout(self):
        folder = self.tmp / "bin"
        folder.mkdir()
        (folder / "git").write_text(SLOW_GIT.format(git=shutil.which("git")), encoding="utf-8")
        (folder / "git").chmod(0o755)
        self.expect(self.run_with_path(f"{folder}{os.pathsep}{self.env['PATH']}", limit=1.5, SLOW="ls-remote"), dist_remote="warn")
        self.assertIn("시간 초과", self.detail["dist_remote"])

    def test_missing_tools(self):
        folder = self.tmp / "nothing"
        folder.mkdir()
        self.expect(self.run_with_path(folder), git="fail", uv="fail", repo="skipped", commit_signing="skipped",
                    dist_remote="skipped")
        self.assertEqual(json.dumps(self.detail).count("Traceback"), 0)
