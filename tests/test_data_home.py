"""data_home.py: status, setup, refresh-dist, ensure."""

import shutil
import subprocess

import yaml

from tests.helpers import (
    DATA_HOME, Dist, PLUGIN, ScriptTestCase, commit_files, copy_tree, git, init_repo, load_yaml, make_home, run_module,
    run_script, skill_md, sync, tree_files, write_yaml,
)

SCRIPTS = PLUGIN / "scripts"

GROUPS = {"ui": ["ui"], "motion": ["motion"], "general": ["general"]}
KIT = {
    "skills/foo/SKILL.md": skill_md("foo", "Foo skill."),
    "skills/foo/ref.md": "ref\n",
    "skills/bar/SKILL.md": skill_md("bar", "Bar skill.", body=(
        "Read [ref](../foo/ref.md) and `../../shared/x.md`.\n"
        "Not followed: `../`, `../foo/`, `../../../outside.md`, [gone](../missing/none.md#part).\n")),
    "shared/x.md": "shared\n",
    "README.md": "readme\n",
}
LIST_FILES = ("meta.yaml", "index.yaml", "routes.yaml")
TIME_RE = r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$"


def snapshot(root):
    """root 아래 파일 내용을 모은다(.git, checked_at 제외)."""
    return {rel: (root / rel).read_bytes() for rel in tree_files(root) if rel != ".distributed/checked_at"}


class DataHomeCase(ScriptTestCase):
    """클래스마다 배포 원본 하나와 그것으로 준비한 사용자 모드 데이터 폴더 원본을 만든다."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dist = Dist(cls.ctmp, cls.cenv, GROUPS)
        cls.dist.add_source("acme/kit", KIT, include=["skills/*/SKILL.md"], category="ui")
        cls.dist_commit = cls.dist.publish()
        cls.home_tpl = cls.ctmp / "home"
        env = dict(cls.cenv, DESIGN_ROUTER_DIST=str(cls.dist.path))
        cls.setup_result = run_script(DATA_HOME, "setup", "--home", cls.home_tpl, "--json", env=env)
        assert cls.setup_result.code == 0, cls.setup_result.err

    def setUp(self):
        super().setUp()
        self.home = copy_tree(self.home_tpl, self.tmp / "home")
        self.env["DESIGN_ROUTER_DIST"] = str(self.dist.path)

    def dh(self, *args, env=None):
        return self.run_script(DATA_HOME, *args, "--home", self.home, "--json", env=env)

    def own_dist(self):
        """이 테스트만 고치는 배포 원본 사본을 만들고 환경 변수를 그쪽으로 돌린다."""
        d = self.dist.copy(self.tmp, self.env)
        self.env["DESIGN_ROUTER_DIST"] = str(d.path)
        return d

    def git(self, *args):
        return git(self.home, *args, env=self.env)

    def count(self):
        return int(self.git("rev-list", "--count", "HEAD"))


class SetupTest(DataHomeCase):
    def test_layout(self):
        r = self.setup_result
        data = r.json()
        home = self.home_tpl
        self.assertEqual(data["home"], str(home))
        self.assertEqual(data["dist_commit"], self.dist_commit)
        self.assertIs(data["git_identity_set"], True)
        for name in LIST_FILES:
            self.assertEqual((home / ".distributed" / name).read_bytes(), self.dist.show(self.dist_commit, name))
        self.assertEqual(sorted(p.name for p in home.iterdir()),
                         [".distributed", ".git", ".gitignore", "index.yaml", "meta.yaml", "routes.yaml"])
        self.assertEqual(sorted(p.name for p in (home / ".distributed").iterdir()),
                         ["index.yaml", "meta.yaml", "routes.yaml", "source.yaml"])
        env = self.cenv
        self.assertEqual(git(home, "rev-list", "--count", "HEAD", env=env), "1")
        self.assertEqual(git(home, "log", "-1", "--format=%s", env=env), "chore: initialize design-router data folder")
        self.assertEqual(git(home, "status", "--porcelain", env=env), "")
        self.assertEqual(git(home, "config", "--local", "user.name", env=env), "design-router")
        gitignore = (home / ".gitignore").read_text(encoding="utf-8").splitlines()
        for line in ("/*/", "!/.distributed/", "/.distributed/checked_at", "/usage.jsonl", "/.tmp*"):
            self.assertIn(line, gitignore)
        meta = load_yaml(home / "meta.yaml")
        self.assertEqual(meta["sources"], [])
        self.assertEqual(meta["category_groups"], GROUPS)
        self.assertEqual(load_yaml(home / "index.yaml")["sources"], [])
        self.assertEqual(load_yaml(home / "routes.yaml")["skills"], [])
        source = load_yaml(home / ".distributed" / "source.yaml")
        self.assertEqual(source["url"], str(self.dist.path))
        self.assertEqual(source["ref"], "main")
        self.assertEqual(source["commit"], self.dist_commit)
        self.assertIn("git 사용자 정보가 없어", r.err)

    def test_identity_from_global_config(self):
        gitconfig = self.tmp / "gitconfig-with-user"
        gitconfig.write_text("[user]\n\tname = Global\n\temail = global@example.invalid\n", encoding="utf-8")
        env = dict(self.env, GIT_CONFIG_GLOBAL=str(gitconfig))
        target = self.tmp / "fresh"
        r = self.run_script(DATA_HOME, "setup", "--home", target, "--json", env=env)
        self.assertEqual(r.code, 0, r.err)
        self.assertIs(r.json()["git_identity_set"], False)
        local = subprocess.run(["git", "config", "--local", "user.name"], cwd=target, env=env, capture_output=True)
        self.assertNotEqual(local.returncode, 0)

    def test_target_exists(self):
        before = snapshot(self.home)
        r = self.run_script(DATA_HOME, "setup", "--home", self.home, "--json")
        self.assertEqual(r.code, 3)
        self.assertEqual(snapshot(self.home), before)
        for make in (lambda p: (p.mkdir(), (p / ".hidden").touch()), lambda p: p.write_text("x"),
                     lambda p: (p.mkdir(), (p / "sub").mkdir())):
            target = self.tmp / "occupied"
            make(target)
            r = self.run_script(DATA_HOME, "setup", "--home", target)
            self.assertEqual(r.code, 3, r.err)
            self.assertIn(f"대상 경로가 이미 있습니다: {target}", r.err)
            shutil.rmtree(target) if target.is_dir() else target.unlink()

    def test_empty_folder_is_filled(self):
        target = self.tmp / "empty"
        target.mkdir(mode=0o700)
        link = self.tmp / "link"
        link.symlink_to(target)
        r = self.run_script(DATA_HOME, "setup", "--home", link, "--json")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.json()["home"], str(target))
        self.assertEqual((link.is_symlink(), target.stat().st_mode & 0o777), (True, 0o700))
        self.assertEqual(git(target, "status", "--porcelain", env=self.env), "")
        self.assertEqual(tree_files(target), tree_files(self.home_tpl))
        self.assertEqual([p.name for p in self.tmp.iterdir() if ".tmp-" in p.name], [])

    def test_empty_folder_stays_empty_on_failure(self):
        target = self.tmp / "empty"
        target.mkdir()
        env = dict(self.env, DESIGN_ROUTER_DIST=str(self.tmp / "no-such-dist"))
        r = self.run_script(DATA_HOME, "setup", "--home", target, env=env)
        self.assertEqual(r.code, 4, r.err)
        self.assertEqual(list(target.iterdir()), [])

    def test_empty_folder_that_cannot_be_renamed_over(self):
        """마운트 지점이거나 상위 폴더에 쓸 수 없으면 이름을 바꿀 수 없으므로 빈 폴더 안으로 복사한다."""
        for name in ("EXDEV", "EBUSY", "EACCES", "EPERM"):
            for broken in (False, True):
                with self.subTest(name, broken=broken):
                    target = self.tmp / f"{name}-{broken}"
                    target.mkdir()
                    r = run_module(SCRIPTS, f"""
import errno, os, shutil, sys
def rename(src, dst):
    raise OSError(errno.{name}, "injected")
copy = shutil.copy2
def copy2(src, dst, **kw):
    if {broken} and os.path.basename(src) == "routes.yaml":
        raise OSError("disk full")
    return copy(src, dst, **kw)
os.rename = rename
original = shutil.copytree
# copytree은 하위 폴더에서 자신을 다시 부르며, 그때는 copy_function을 위치 인자로 넘긴다.
shutil.copytree = lambda *a, **kw: original(*a, **({{}} if len(a) > 4 else {{"copy_function": copy2}}), **kw)
sys.argv = ["data_home.py", "setup", "--home", {str(target)!r}]
import data_home
sys.exit(data_home.main())
""", env=self.env)
                    self.assertEqual(r.code, 4 if broken else 0, r.err)
                    self.assertEqual(tree_files(target), [] if broken else tree_files(self.home_tpl))
                    self.assertTrue(target.is_dir())

    def test_invalid_dist_fails_cleanly(self):
        parent = self.tmp / "parent"
        parent.mkdir()
        env = dict(self.env, DESIGN_ROUTER_DIST=str(self.tmp / "no-such-dist"))
        r = self.run_script(DATA_HOME, "setup", "--home", parent / "home", "--json", env=env)
        self.assertEqual(r.code, 4)
        self.assertEqual(list(parent.iterdir()), [])


    def test_setup_rejects_credentials_without_persisting_them(self):
        parent = self.tmp / "parent"
        parent.mkdir()
        secret = "design-router-test-secret"
        url = f"https://user:{secret}@example.invalid/design-router.git"
        env = dict(self.env, DESIGN_ROUTER_DIST=url)
        r = self.run_script(DATA_HOME, "setup", "--home", parent / "home", "--json", env=env)
        self.assertEqual(r.code, 4)
        self.assertNotIn(secret, r.out + r.err)
        self.assertIn("Git credential helper", r.err)
        self.assertEqual(list(parent.iterdir()), [])

    def test_doctor_rejects_credentials_without_querying_remote(self):
        secret = "design-router-test-secret"
        url = f"https://user:{secret}@example.invalid/design-router.git"
        env = dict(self.env, DESIGN_ROUTER_DIST=url)
        r = self.run_script(DATA_HOME, "doctor", "--home", self.tmp / "missing", "--json", env=env)
        self.assertEqual(r.code, 1, r.err)
        self.assertNotIn(secret, r.out + r.err)
        remote = next(check for check in r.json()["checks"] if check["name"] == "dist_remote")
        self.assertEqual(remote["status"], "fail")
        self.assertIn("Git credential helper", remote["detail"])

    def test_distribution_operations_reject_url_credentials_before_io(self):
        workdir = self.tmp / "download"
        workdir.mkdir()
        dest = self.tmp / "dist"
        secret = "design-router-test-secret"
        urls = [f"https://user:{secret}@example.invalid/design-router.git",
                f"https://example.invalid/design-router.git?token={secret}",
                f"user:{secret}@example.invalid:design-router.git",
                f"git@example.invalid:design-router.git?token={secret}"]
        code = f"""
import json
from pathlib import Path
import distribution
from distribution import Fail
distribution.git = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("git was called"))
workdir = Path({str(workdir)!r})
dest = Path({str(dest)!r})
urls = {urls!r}
errors = []
for url in urls:
    for operation in (
        lambda: distribution.latest_commit(url),
        lambda: distribution.download_dist(url, workdir),
        lambda: distribution.write_dist(dest, url, "a" * 40, {{}}),
    ):
        try:
            operation()
        except Fail as error:
            errors.append(str(error))
print(json.dumps({{"errors": errors, "workdir": list(workdir.iterdir()), "dest_exists": dest.exists()}}))
"""
        r = run_module(SCRIPTS, code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        result = r.json()
        self.assertEqual(len(result["errors"]), 12)
        self.assertTrue(all("Git credential helper" in error for error in result["errors"]))
        self.assertNotIn(secret, r.out + r.err)
        self.assertEqual(result["workdir"], [])
        self.assertFalse(result["dest_exists"])

    def test_wrong_version_fails_cleanly(self):
        d = self.own_dist()
        parent = self.tmp / "parent"
        parent.mkdir()
        for text in ("version: 3\nsources: []\n", "version: 2026-13-45\n", "version: !!int ''\n"):
            with self.subTest(text):
                commit_files(d.path, {"repo/index.yaml": text}, self.env)
                r = self.run_script(DATA_HOME, "setup", "--home", parent / "home", "--json")
                self.assertEqual(r.code, 5, r.err)
                self.assertNotIn("Traceback", r.err)
                self.assertEqual(list(parent.iterdir()), [])

    def test_invalid_utf8_dist_fails_cleanly(self):
        d = self.own_dist()
        parent = self.tmp / "parent-invalid-utf8"
        parent.mkdir()
        commit_files(d.path, {"repo/index.yaml": b"\xff\n"}, self.env)
        r = self.run_script(DATA_HOME, "setup", "--home", parent / "home", "--json")
        self.assertEqual(r.code, 5, r.err)
        self.assertIn("UTF-8", r.err)
        self.assertNotIn("Traceback", r.err)
        self.assertEqual(list(parent.iterdir()), [])

    def test_download_dist_fetches_only_needed_blobs(self):
        d = self.own_dist()
        commit = commit_files(d.path, {"unused.bin": b"x" * 1_000_000}, self.env)
        large_oid = git(d.path, "hash-object", "unused.bin", env=self.env)
        workdir = self.tmp / "partial-download"
        workdir.mkdir()
        code = f"""
import json
import shutil
import subprocess
from pathlib import Path
from distribution import download_dist
workdir = Path({str(workdir)!r})
url = {d.path.as_uri()!r}
large_oid = {large_oid!r}
original_rmtree = shutil.rmtree
shutil.rmtree = lambda *args, **kwargs: None
try:
    commit, texts = download_dist(url, workdir)
finally:
    shutil.rmtree = original_rmtree
repo = next(workdir.glob(".tmp-fetch-*/repo"))
packs = "\\n".join(subprocess.check_output(["git", "verify-pack", "-v", str(idx)],
    cwd=repo, text=True) for idx in (repo / "objects" / "pack").glob("*.idx"))
print(json.dumps({{"commit": commit, "texts": texts, "large_blob": large_oid in packs}}))
original_rmtree(next(workdir.glob(".tmp-fetch-*")), ignore_errors=True)
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        result = r.json()
        self.assertEqual(result["commit"], commit)
        self.assertFalse(result["large_blob"])
        for name in LIST_FILES:
            self.assertEqual(result["texts"][name].encode(), d.show(commit, name))

    def test_home_from_env(self):
        target = self.tmp / "envhome"
        env = dict(self.env, DESIGN_ROUTER_HOME=str(target))
        r = self.run_script(DATA_HOME, "setup", "--json", env=env)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.json()["home"], str(target))
        self.assertTrue((target / ".distributed").is_dir())


class StatusTest(DataHomeCase):
    def test_user_mode(self):
        r = self.dh("status")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["home"], data["exists"], data["mode"]), (str(self.home), True, "user"))
        self.assertEqual(data["dist"]["commit"], self.dist_commit)
        self.assertRegex(data["dist"]["fetched_at"], TIME_RE)
        self.assertIsNone(data["dist"]["checked_at"])
        self.assertIs(data["dist"]["stale"], False)

    def test_stale(self):
        (self.home / ".distributed" / "checked_at").write_text("2000-01-01T00:00:00Z\n", encoding="utf-8")
        data = self.dh("status").json()
        self.assertEqual(data["dist"]["checked_at"], "2000-01-01T00:00:00Z")
        self.assertIs(data["dist"]["stale"], True)

    def test_author_mode(self):
        home = self.tmp / "author"
        make_home(home, {"version": 1, "sources": []}, {}, self.env)
        data = self.run_script(DATA_HOME, "status", "--home", home, "--json").json()
        self.assertEqual((data["exists"], data["mode"], data["dist"]), (True, "author", None))

    def test_missing_folder(self):
        r = self.run_script(DATA_HOME, "status", "--home", self.tmp / "none", "--json")
        self.assertEqual(r.code, 0)
        self.assertEqual(r.json(), {"home": str(self.tmp / "none"), "exists": False, "empty": False, "mode": None,
                                    "dist": None, "overrides_problem": None, "usage_log": False})
        self.assertFalse((self.tmp / "none").exists())

    def test_folder_without_meta(self):
        (self.tmp / "bare").mkdir()
        data = self.run_script(DATA_HOME, "status", "--home", self.tmp / "bare", "--json").json()
        self.assertEqual((data["exists"], data["mode"]), (True, None))

    def test_empty(self):
        folder = self.tmp / "folder"
        folder.mkdir()
        (self.tmp / "file").touch()
        self.assertIs(self.dh("status").json()["empty"], False)
        self.assertIs(self.run_script(DATA_HOME, "status", "--home", folder, "--json").json()["empty"], True)
        self.assertIs(self.run_script(DATA_HOME, "status", "--home", self.tmp / "file", "--json").json()["empty"], False)
        (folder / ".hidden").touch()
        self.assertIs(self.run_script(DATA_HOME, "status", "--home", folder, "--json").json()["empty"], False)

    def test_settings(self):
        path = self.home / "overrides.yaml"
        data = self.dh("status").json()
        self.assertEqual((data["overrides_problem"], data["usage_log"], data["dist"]["failed_at"]), (None, False, None))
        path.write_text("version: 1\nusage_log: true\n", encoding="utf-8")
        data = self.dh("status").json()
        self.assertEqual((data["overrides_problem"], data["usage_log"]), (None, True))
        path.write_text("version: 2\nusage_log: true\n", encoding="utf-8")
        r = self.dh("status")
        self.assertEqual((r.code, r.json()["overrides_problem"], r.json()["usage_log"]), (0, "version 이 1이 아님", False))
        self.assertEqual(r.err, f"warn: overrides.yaml 을 적용하지 않음 ({path}): version 이 1이 아님\n")
        author = self.tmp / "author"
        make_home(author, {"version": 1, "sources": []}, {}, self.env)
        for text in ("version: 1\nusage_log: true\n", "broken"):
            (author / "overrides.yaml").write_text(text, encoding="utf-8")
            r = self.run_script(DATA_HOME, "status", "--home", author, "--json")
            self.assertEqual((r.json()["overrides_problem"], r.json()["usage_log"], r.err), (None, False, ""))

    def test_home_resolution_order(self):
        env = dict(self.env, DESIGN_ROUTER_HOME=str(self.home))
        self.assertEqual(self.run_script(DATA_HOME, "status", "--json", env=env).json()["mode"], "user")
        other = self.tmp / "other"
        r = self.run_script(DATA_HOME, "status", "--home", other, "--json", env=env)
        self.assertEqual(r.json()["home"], str(other))


class RefreshTest(DataHomeCase):
    def test_new_commit_replaces_copy(self):
        d = self.own_dist()
        d.add_source("new/one", {"s/SKILL.md": skill_md("one", "One.")}, include=["s/SKILL.md"], category="ui")
        head = d.publish()
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["checked"], data["changed"], data["dist_commit"]), (True, True, head))
        self.assertEqual((data["removed_local"], data["local_skipped"]), ([], False))
        self.assertEqual(data["commit"], self.git("rev-parse", "HEAD"))
        self.assertEqual(self.count(), 2)
        self.assertEqual(self.git("log", "-1", "--format=%s"), f"chore: update distributed list to {head[:7]}")
        for name in LIST_FILES:
            self.assertEqual((self.home / ".distributed" / name).read_bytes(), d.show(head, name))
        self.assertEqual(load_yaml(self.home / ".distributed" / "source.yaml")["commit"], head)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".tmp")], [])

    def write_user_list(self):
        """사용자 목록에 own/keep, dist/dup 두 source를 주석과 함께 넣고 sync한 뒤 커밋한다."""
        groups_block = yaml.safe_dump({"category_groups": GROUPS}, sort_keys=False)
        keep = ("# keep 설명 주석\n- id: own/keep\n  url: https://example.invalid/own/keep.git  # 줄 끝 주석\n"
                "  include: [skills/*/SKILL.md]\n  category: ui\n")
        dup = ("\n# dup 설명 주석\n- id: dist/dup\n  url: https://example.invalid/dist/dup.git\n"
               "  include: [skills/*/SKILL.md]\n  category: ui\n")
        text = f"# 사용자 목록 머리 주석\nversion: 1\n{groups_block}\nsources:\n{keep}{dup}"
        (self.home / "meta.yaml").write_text(text, encoding="utf-8")
        init_repo(self.home / "own" / "keep", {"skills/k/SKILL.md": skill_md("k", "Keep.")}, self.env)
        init_repo(self.home / "dist" / "dup", {"skills/d/SKILL.md": skill_md("d", "Dup.")}, self.env)
        self.assertEqual(sync(self.home, self.env).code, 0)
        self.git("add", *LIST_FILES)
        self.git("commit", "-q", "-m", "chore: add sources")
        return text, keep

    def test_duplicate_removed_preserving_comments(self):
        _, keep = self.write_user_list()
        d = self.own_dist()
        d.add_source("dist/dup", {"skills/d/SKILL.md": skill_md("d", "Dup.")}, include=["skills/*/SKILL.md"],
                     category="ui")
        d.publish()
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["removed_local"], data["local_skipped"]), (["dist/dup"], False), (data, r.err))
        text = (self.home / "meta.yaml").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# 사용자 목록 머리 주석\n"), text)
        self.assertIn("sources:\n" + keep, text)
        self.assertNotIn("dist/dup", text)
        self.assertNotIn("# dup 설명 주석", text)
        self.assertEqual([s["id"] for s in load_yaml(self.home / "index.yaml")["sources"]], ["own/keep"])
        self.assertEqual([s["id"] for s in load_yaml(self.home / "routes.yaml")["skills"]], ["own/keep/k"])
        self.assertEqual(self.git("status", "--porcelain"), "")
        changed = self.git("show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertIn("meta.yaml", changed)
        self.assertIn("Removed from the local list: dist/dup", self.git("log", "-1", "--format=%B"))
        # clone 자체는 건드리지 않는다.
        self.assertTrue((self.home / "dist" / "dup" / "skills" / "d" / "SKILL.md").is_file())

    def test_uncommitted_changes_skip_cleanup(self):
        text, _ = self.write_user_list()
        edited = text + "# 커밋하지 않은 변경\n"
        (self.home / "meta.yaml").write_text(edited, encoding="utf-8")
        d = self.own_dist()
        d.add_source("dist/dup", {"skills/d/SKILL.md": skill_md("d", "Dup.")}, include=["skills/*/SKILL.md"],
                     category="ui")
        head = d.publish()
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["changed"], data["local_skipped"], data["removed_local"]), (True, True, []))
        self.assertEqual((self.home / "meta.yaml").read_text(encoding="utf-8"), edited)
        self.assertEqual(load_yaml(self.home / ".distributed" / "source.yaml")["commit"], head)
        self.assertEqual(self.git("status", "--porcelain"), "M meta.yaml")
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD").splitlines(),
                         [f".distributed/{n}" for n in ("index.yaml", "meta.yaml", "routes.yaml", "source.yaml")])

    def test_if_stale_within_24_hours(self):
        d = self.own_dist()
        commit_files(d.path, {"note.txt": "x\n"}, self.env)
        before = snapshot(self.home)
        r = self.dh("refresh-dist", "--if-stale")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["checked"], data["changed"], data["commit"]), (False, False, None))
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse((self.home / ".distributed" / "checked_at").exists())
        self.assertEqual(self.count(), 1)

    def test_if_stale_after_24_hours(self):
        (self.home / ".distributed" / "checked_at").write_text("2000-01-01T00:00:00Z\n", encoding="utf-8")
        data = self.dh("refresh-dist", "--if-stale").json()
        self.assertIs(data["checked"], True)

    def test_nothing_changed(self):
        before = snapshot(self.home)
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        self.assertEqual((data["checked"], data["changed"], data["commit"]), (True, False, None))
        self.assertEqual(data["dist_commit"], self.dist_commit)
        self.assertRegex((self.home / ".distributed" / "checked_at").read_text(encoding="utf-8").strip(), TIME_RE)
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.count(), 1)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_wrong_version_changes_nothing(self):
        d = self.own_dist()
        commit_files(d.path, {"repo/index.yaml": "version: 3\nsources: []\n"}, self.env)
        before, head = snapshot(self.home), self.git("rev-parse", "HEAD")
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 5)
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".tmp")], [])

    def test_author_mode(self):
        home = self.tmp / "author"
        make_home(home, {"version": 1, "sources": []}, {}, self.env)
        self.assertEqual(self.run_script(DATA_HOME, "refresh-dist", "--home", home, "--json").code, 2)

    def test_missing_folder(self):
        self.assertEqual(self.run_script(DATA_HOME, "refresh-dist", "--home", self.tmp / "none").code, 3)


class EnsureTest(DataHomeCase):
    def test_partial_clone_does_not_run_checkout_hooks(self):
        repo = self.tmp / "hook-repo"
        old = init_repo(repo, {"file.md": "old\n"}, self.env)
        commit_files(repo, {"file.md": "new\n"}, self.env)
        commit = git(repo, "rev-parse", "HEAD", env=self.env)
        git(repo, "checkout", "-q", old, env=self.env)
        marker = self.tmp / "hook-ran"
        hook = repo / ".git" / "hooks" / "post-checkout"
        target = self.tmp / "external-post-checkout"
        target.write_text(f"#!/bin/sh\n: > '{marker}'\n", encoding="utf-8")
        target.chmod(0o755)
        hook.symlink_to(target)
        code = f"""
from pathlib import Path
from partial_clone import fetching_git
fetching_git("checkout", "-q", "--detach", {commit!r}, cwd=Path({str(repo)!r}))
"""
        result = run_module(SCRIPTS, code, env=self.env)
        self.assertEqual((result.code, marker.exists()), (0, False), result.err)

    def test_partial_clone_ignores_git_dir_environment(self):
        repo = self.tmp / "repo"
        old = init_repo(repo, {"file.md": "old\n"}, self.env)
        commit_files(repo, {"file.md": "new\n"}, self.env)
        commit = git(repo, "rev-parse", "HEAD", env=self.env)
        git(repo, "checkout", "-q", old, env=self.env)
        external = self.tmp / "external"
        git(self.tmp, "clone", "-q", str(repo), str(external), env=self.env)
        git(external, "checkout", "-q", old, env=self.env)
        env = dict(self.env, GIT_DIR=str(external / ".git"))
        code = f"""
from pathlib import Path
from partial_clone import fetching_git
fetching_git("checkout", "-q", "--detach", {commit!r}, cwd=Path({str(repo)!r}))
"""
        result = run_module(SCRIPTS, code, env=env)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(git(repo, "rev-parse", "HEAD", env=self.env), commit)
        self.assertEqual(git(external, "rev-parse", "HEAD", env=self.env), old)
        self.assertEqual((repo / "file.md").read_text(encoding="utf-8"), "new\n")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # 기록된 커밋이 upstream 최신 커밋이 아니어도 그 커밋을 받는지 보려고 upstream을 한 커밋 앞서게 한다.
        cls.recorded = load_yaml(cls.home_tpl / ".distributed" / "index.yaml")["sources"][0]["commit"]
        cls.upstream_head = commit_files(cls.dist.upstream / "acme" / "kit", {"README.md": "newer\n"}, cls.cenv)

    def test_fetches_only_skill_folder_at_recorded_commit(self):
        self.assertNotEqual(self.recorded, self.upstream_head)
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual(r.code, 0, r.err)
        data = r.json()
        skill_dir = self.home / "acme" / "kit" / "skills" / "foo"
        self.assertEqual(data["ready"], [{"id": "acme/kit/foo", "skill_dir": str(skill_dir),
                                          "skill_md": str(skill_dir / "SKILL.md")}])
        self.assertEqual(data["skipped"], [])
        clone = self.home / "acme" / "kit"
        self.assertEqual(tree_files(clone), ["skills/foo/SKILL.md", "skills/foo/ref.md"])
        self.assertEqual(git(clone, "rev-parse", "HEAD", env=self.env), self.recorded)
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".tmp")], [])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_ensure_rejects_unsafe_distributed_source_url_before_clone(self):
        secret = "unit-malformed-secret"
        meta_path = self.home / ".distributed" / "meta.yaml"
        meta = load_yaml(meta_path)
        meta["sources"][0]["url"] = f"https://[::1/repo.git?access_token={secret}"
        write_yaml(meta_path, meta)

        r = self.dh("ensure", "acme/kit/foo")

        self.assertEqual(r.code, 1, r.err)
        self.assertEqual(r.json()["skipped"], [{"id": "acme/kit/foo", "reason": "unsafe_url"}])
        self.assertNotIn(secret, r.out + r.err)
        self.assertFalse((self.home / "acme" / "kit").exists())

    def test_content_is_what_the_author_scanned(self):
        """저장소의 속성 파일이 내용을 바꾸지 못하고, 커밋 id를 이름으로 쓴 브랜치 대신 기록된 커밋을 푼다."""
        d = self.own_dist()
        text = skill_md("a", "A.")
        pinned = d.add_source("acme/attr", {"s/SKILL.md": text, ".gitattributes": "*.md text eol=crlf\n"},
                              include=["s/SKILL.md"], category="ui")
        d.publish()
        self.assertEqual(self.dh("refresh-dist").code, 0)
        up = d.upstream / "acme" / "attr"
        git(up, "checkout", "-q", "-b", pinned, env=self.env)
        commit_files(up, {"s/SKILL.md": text + "changed\n"}, self.env)
        r = self.dh("ensure", "acme/attr/a")
        self.assertEqual((r.code, r.json()["skipped"]), (0, []), r.err)
        clone = self.home / "acme" / "attr"
        self.assertEqual(git(clone, "rev-parse", "HEAD^{commit}", env=self.env), pinned)
        self.assertEqual((clone / "s" / "SKILL.md").read_bytes(), text.encode())

    def test_clone_unpacked_with_attributes_can_move_to_a_new_commit(self):
        """이 검사가 없던 판이 저장소의 속성을 적용해 푼 clone은 파일이 고쳐진 것으로 보인다."""
        d = self.own_dist()
        files = {"s/SKILL.md": skill_md("a", "A."), "s/x.cmd": "a\n", ".gitattributes": "*.cmd text eol=crlf\n"}
        d.add_source("acme/attr", files, include=["s/SKILL.md"], category="ui")
        d.publish()
        self.assertEqual((self.dh("refresh-dist").code, self.dh("ensure", "acme/attr/a").code), (0, 0))
        clone = self.home / "acme" / "attr"
        cmd = clone / "s" / "x.cmd"
        (clone / ".git" / "info" / "attributes").unlink()
        cmd.unlink()
        git(clone, "checkout", "-q", "--", ".", env=self.env)
        self.assertEqual(cmd.read_bytes(), b"a\r\n")
        with self.subTest("쓸 것이 없으면 데이터 폴더에 쓸 수 없어도 된다"):
            info = clone / ".git" / "info"
            info.chmod(0o500)
            r = self.dh("ensure", "acme/attr/a")
            info.chmod(0o700)
            self.assertEqual((r.code, r.json()["skipped"]), (0, []), r.err)
        new = commit_files(d.upstream / "acme" / "attr", {"s/x.cmd": "a\nb\n"}, self.env)
        git(d.home / "acme" / "attr", "pull", "-q", env=self.env)
        d.publish()
        self.assertEqual(self.dh("refresh-dist").code, 0)
        r = self.dh("ensure", "acme/attr/a")
        self.assertEqual((r.code, r.json()["skipped"]), (0, []), r.err)
        self.assertEqual((git(clone, "rev-parse", "HEAD", env=self.env), cmd.read_bytes()), (new, b"a\nb\n"))

    def test_extra_path_and_existing_clone(self):
        r = self.dh("ensure", "acme/kit/foo", "--extra", "acme/kit/foo=shared")
        self.assertEqual(r.code, 0, r.err)
        clone = self.home / "acme" / "kit"
        self.assertEqual(tree_files(clone), ["shared/x.md", "skills/foo/SKILL.md", "skills/foo/ref.md"])
        r = self.dh("ensure", "acme/kit/bar")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("skills/bar/SKILL.md", tree_files(clone))
        self.assertEqual(git(clone, "rev-parse", "HEAD", env=self.env), self.recorded)

    def test_follows_references_outside_skill_folder(self):
        r = self.dh("ensure", "acme/kit/bar")
        self.assertEqual(r.code, 0, r.err)
        clone = self.home / "acme" / "kit"
        self.assertEqual(tree_files(clone), ["shared/x.md", "skills/bar/SKILL.md", "skills/foo/ref.md"])
        self.assertEqual(r.json()["ready"][0]["followed"], [str(clone / "shared" / "x.md"),
                                                            str(clone / "skills" / "foo" / "ref.md")])
        self.assertIn("acme/kit/bar: SKILL.md가 가리키는 skills/missing/none.md 을 받지 못했습니다", r.err)
        self.assertEqual(git(clone, "rev-parse", "HEAD", env=self.env), self.recorded)
        # 이미 받은 참조는 다시 따르지 않는다.
        r = self.dh("ensure", "acme/kit/bar")
        self.assertNotIn("followed", r.json()["ready"][0])

    def test_commit_unavailable(self):
        path = self.home / ".distributed" / "index.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace(self.recorded, "deadbeef" * 5), encoding="utf-8")
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual(r.code, 1)
        data = r.json()
        self.assertEqual(data["ready"], [])
        self.assertEqual(data["skipped"], [{"id": "acme/kit/foo", "reason": "commit_unavailable"}])
        self.assertFalse((self.home / "acme" / "kit").exists())
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".tmp")], [])

    def test_not_found(self):
        r = self.dh("ensure", "nope/x/y")
        self.assertEqual(r.code, 1)
        self.assertEqual(r.json()["skipped"], [{"id": "nope/x/y", "reason": "not_found"}])

    def test_local_missing(self):
        meta = load_yaml(self.home / "meta.yaml")
        meta["sources"] = [{"id": "own/gone", "url": "https://example.invalid/own/gone.git",
                            "include": ["s/SKILL.md"], "category": "ui"}]
        write_yaml(self.home / "meta.yaml", meta)
        init_repo(self.home / "own" / "gone", {"s/SKILL.md": skill_md("s", "S.")}, self.env)
        self.assertEqual(sync(self.home, self.env).code, 0)
        r = self.dh("ensure", "own/gone/s")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.json()["ready"][0]["id"], "own/gone/s")
        shutil.rmtree(self.home / "own")
        r = self.dh("ensure", "own/gone/s")
        self.assertEqual(r.code, 1)
        self.assertEqual(r.json()["skipped"], [{"id": "own/gone/s", "reason": "local_missing"}])

    def test_author_mode(self):
        home = self.tmp / "author"
        meta = {"version": 1, "sources": [{"id": "a/b", "url": "https://example.invalid/a/b.git",
                                           "include": ["s/SKILL.md"], "category": "ui"}]}
        make_home(home, meta, {"a/b": {"s/SKILL.md": skill_md("s", "S.")}}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        r = self.run_script(DATA_HOME, "ensure", "a/b/s", "--home", home, "--json")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.json()["ready"][0]["skill_md"], str(home / "a" / "b" / "s" / "SKILL.md"))
        shutil.rmtree(home / "a")
        r = self.run_script(DATA_HOME, "ensure", "a/b/s", "--home", home, "--json")
        self.assertEqual(r.code, 1)
        self.assertEqual(r.json()["skipped"], [{"id": "a/b/s", "reason": "author_mode_missing"}])
        self.assertFalse((home / "a").exists())

    def test_disabled_skill_is_not_fetched(self):
        path = self.home / "overrides.yaml"
        for text, off in (("disable: [Acme/kit/FOO]", ["acme/kit/foo"]), ("disable: [acme/kit]", ["acme/kit/foo", "acme/kit/bar"])):
            with self.subTest(text):
                path.write_text(f"version: 1\n{text}\n", encoding="utf-8")
                r = self.dh("ensure", *off, "nope/x/y")
                self.assertEqual(r.code, 1, r.err)
                self.assertEqual(r.json(), {"ready": [], "skipped": [
                    *({"id": i, "reason": "disabled"} for i in off), {"id": "nope/x/y", "reason": "not_found"}]})
                self.assertIn(f"{off[0]}: 사용자 설정 overrides.yaml 에서 끈 스킬입니다.", r.err)
                self.assertFalse((self.home / "acme").exists())
        r = self.dh("ensure", "acme/kit/foo", "--include-disabled")
        self.assertEqual((r.code, [i["id"] for i in r.json()["ready"]], r.json()["skipped"]), (0, ["acme/kit/foo"], []), r.err)
        # 이미 받아 둔 스킬도 꺼져 있으면 알린다.
        self.assertEqual(self.dh("ensure", "acme/kit/foo").json(),
                         {"ready": [], "skipped": [{"id": "acme/kit/foo", "reason": "disabled"}]})

    def test_author_mode_ignores_settings(self):
        home = self.tmp / "author"
        meta = {"version": 1, "sources": [{"id": "a/b", "url": "u", "include": ["s/SKILL.md"], "category": "ui"}]}
        make_home(home, meta, {"a/b": {"s/SKILL.md": skill_md("s", "S.")}}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        (home / "overrides.yaml").write_text("version: 1\ndisable: [a/b]\n", encoding="utf-8")
        r = self.run_script(DATA_HOME, "ensure", "a/b/s", "--home", home, "--json")
        self.assertEqual((r.code, len(r.json()["ready"])), (0, 1), r.err)

    def test_changed_address_is_applied_before_fetch(self):
        self.assertEqual(self.dh("ensure", "acme/kit/foo").code, 0)
        clone = self.home / "acme" / "kit"
        good = git(clone, "config", "remote.origin.url", env=self.env)
        meta = self.home / ".distributed" / "meta.yaml"
        moved = self.tmp / "moved" / "kit.git"
        git(self.tmp, "clone", "-q", "--bare", good, moved, env=self.env)
        git(moved, "config", "uploadpack.allowAnySHA1InWant", "true", env=self.env)
        git(moved, "config", "uploadpack.allowFilter", "true", env=self.env)
        text = meta.read_text(encoding="utf-8")
        meta.write_text(text.replace(good, moved.as_uri()), encoding="utf-8")
        for wrong in ((), ("--replace-all", "remote.origin.url", "file:///no/such/repo"), ("--unset-all", "remote.origin.url"),
                      ("--add", "remote.origin.url", "file:///no/such/other")):
            with self.subTest(wrong):
                if wrong:
                    git(clone, "config", *wrong, env=self.env)
                git(clone, "sparse-checkout", "set", "--no-cone", "/skills/foo", env=self.env)
                r = self.dh("ensure", "acme/kit/bar")
                self.assertEqual((r.code, r.json()["skipped"]), (0, []), r.err)
                self.assertEqual(git(clone, "config", "--get-all", "remote.origin.url", env=self.env), moved.as_uri())
        # 끝의 / 와 .git 만 다르면 같은 주소로 보고 바꾸지 않는다.
        same = moved.as_uri().removesuffix(".git") + "/"
        git(clone, "config", "remote.origin.url", same, env=self.env)
        self.assertEqual(self.dh("ensure", "acme/kit/foo").code, 0)
        self.assertEqual(git(clone, "config", "remote.origin.url", env=self.env), same)

    def test_option_like_list_values_are_not_git_options(self):
        """목록의 url과 commit을 git이 옵션으로 읽으면 그 값에 적힌 명령이 실행된다."""
        self.assertEqual(self.dh("ensure", "acme/kit/foo").code, 0)
        marker, clone = self.tmp / "marker", self.home / "acme" / "kit"
        option = f"--upload-pack=touch {marker};git-upload-pack"
        for name, key in (("meta.yaml", "url"), ("index.yaml", "commit")):
            path = self.home / ".distributed" / name
            original = path.read_bytes()
            data = load_yaml(path)
            next(s for s in data["sources"] if s["id"] == "acme/kit")[key] = option
            write_yaml(path, data)
            for present in (True, False):
                with self.subTest(key=key, present=present):
                    if not present:
                        clone.rename(self.tmp / "aside")
                    r = self.dh("ensure", "acme/kit/bar")
                    self.assertFalse(marker.exists())
                    if not present:
                        self.assertEqual((r.code, len(r.json()["skipped"])), (1, 1), r.err)
                        self.assertFalse(clone.exists())
                        (self.tmp / "aside").rename(clone)
            path.write_bytes(original)

    def test_option_like_dist_address_is_not_a_git_option(self):
        marker = self.tmp / "marker"
        self.env["DESIGN_ROUTER_DIST"] = f"--upload-pack=touch {marker};git-upload-pack"
        for args, code in ((("refresh-dist",), 4), (("doctor",), 0)):
            with self.subTest(args):
                self.assertEqual(self.dh(*args).code, code)
                self.assertFalse(marker.exists())
        r = self.run_script(DATA_HOME, "setup", "--home", self.tmp / "new", "--json")
        self.assertEqual(r.code, 4, r.err)
        self.assertFalse(marker.exists() or (self.tmp / "new").exists())

    def test_broken_clone_never_reaches_data_folder_repository(self):
        """clone의 .git이 비어 있으면 git이 상위인 데이터 폴더의 저장소를 찾는다."""
        self.git("remote", "add", "origin", (self.dist.upstream / "acme" / "kit").as_uri())
        (self.home / "acme" / "kit" / ".git").mkdir(parents=True)
        before = snapshot(self.home / ".git")
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual((r.code, len(r.json()["skipped"])), (1, 1), r.err)
        self.assertEqual(snapshot(self.home / ".git"), before)

    def test_ensure_does_not_modify_clone_through_parent_symlink(self):
        victim = self.tmp / "outside" / "kit"
        init_repo(victim, {"skills/foo/SKILL.md": skill_md("foo", "Foo.")}, self.env)
        skill = victim / "skills" / "foo" / "SKILL.md"
        skill.write_text("uncommitted user content\n", encoding="utf-8")
        head = git(victim, "rev-parse", "HEAD", env=self.env)
        status = git(victim, "status", "--porcelain", env=self.env)
        config = (victim / ".git" / "config").read_bytes()
        (self.home / "acme").symlink_to(victim.parent, target_is_directory=True)
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual(r.code, 1, r.err)
        self.assertEqual(r.json()["skipped"], [{"id": "acme/kit/foo", "reason": "unsafe_path"}])
        self.assertIn("안전하지 않습니다", r.err)
        self.assertEqual((skill.read_text(encoding="utf-8"), git(victim, "rev-parse", "HEAD", env=self.env),
                          git(victim, "status", "--porcelain", env=self.env),
                          (victim / ".git" / "config").read_bytes()),
                         ("uncommitted user content\n", head, status, config))

    def test_ensure_rejects_git_index_symlink(self):
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual(r.code, 0, r.err)
        index = self.home / "acme" / "kit" / ".git" / "index"
        index.unlink()
        outside = self.tmp / "index"
        outside.write_text("keep", encoding="utf-8")
        index.symlink_to(outside)
        mtime = outside.stat().st_mtime_ns
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual(r.code, 1, r.err)
        self.assertEqual(r.json()["skipped"], [{"id": "acme/kit/foo", "reason": "unsafe_path"}])
        self.assertEqual((outside.read_text(encoding="utf-8"), outside.stat().st_mtime_ns), ("keep", mtime))

    def test_ensure_rejects_external_common_git_directory(self):
        outside = self.tmp / "outside-git-dir"
        init_repo(outside, KIT, self.env)
        config = (outside / ".git" / "config").read_bytes()
        self.assertEqual(self.dh("ensure", "acme/kit/foo").code, 0)
        clone = self.home / "acme" / "kit"
        (clone / ".git" / "commondir").write_text(str(outside / ".git"), encoding="utf-8")
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual(r.code, 1, r.err)
        self.assertEqual(r.json()["skipped"], [{"id": "acme/kit/foo", "reason": "unsafe_path"}])
        self.assertEqual((outside / ".git" / "config").read_bytes(), config)

    def test_ensure_uses_the_clone_as_worktree(self):
        self.assertEqual(self.dh("ensure", "acme/kit/foo").code, 0)
        clone = self.home / "acme" / "kit"
        outside = self.tmp / "outside-worktree"
        external = outside / "skills" / "bar" / "SKILL.md"
        external.parent.mkdir(parents=True)
        external.write_text("outside user content\n", encoding="utf-8")
        git(clone, "config", "core.worktree", str(outside), env=self.env)
        r = self.dh("ensure", "acme/kit/bar")
        self.assertEqual((r.code, r.json()["skipped"]), (0, []), r.err)
        self.assertEqual((clone / "skills" / "bar" / "SKILL.md").read_text(encoding="utf-8"), skill_md("bar", "Bar skill.", body=(
            "Read [ref](../foo/ref.md) and `../../shared/x.md`.\n"
            "Not followed: `../`, `../foo/`, `../../../outside.md`, [gone](../missing/none.md#part).\n")))
        self.assertEqual(external.read_text(encoding="utf-8"), "outside user content\n")

    def test_extra_outside_repo_is_usage_error(self):
        for value in ("acme/kit/foo=/etc", "acme/kit/foo=..", "acme/kit/foo=../up", "acme/kit/foo=a/../../b",
                      "acme/kit/foo=", "=shared"):
            with self.subTest(value=value):
                r = self.dh("ensure", "acme/kit/foo", "--extra", value)
                self.assertEqual(r.code, 2)
        self.assertFalse((self.home / "acme").exists())

