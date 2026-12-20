"""sync.py: 실패 원인의 한 줄 안내(종료 코드 1)와 모르는 옵션 거부(종료 코드 2)."""

import os
import shutil
from itertools import product

from tests.helpers import PLUGIN, SYNC, ScriptTestCase, git, init_repo, make_home, run_module, run_script, skill_md, sync, write_yaml

KIT = {"skills/a/SKILL.md": skill_md("a", "A skill.")}
OLD = "old\n"


def source(sid: str = "acme/kit", url: str = "unused", **fields) -> dict:
    return {"id": sid, "url": url, "include": ["skills/*/SKILL.md"], **fields}


class SyncErrorTest(ScriptTestCase):
    def assert_error(self, r, *parts: str) -> str:
        """종료 코드 1, error: 줄 하나, traceback 없음을 확인하고 그 줄을 돌려준다."""
        self.assertEqual(r.code, 1, r.err)
        self.assertNotIn("Traceback", r.err)
        errors = [ln for ln in r.err.splitlines() if ln.startswith("error:")]
        self.assertEqual(len(errors), 1, r.err)
        for part in parts:
            self.assertIn(part, errors[0])
        return errors[0]

    def assert_no_index(self, home):
        self.assertFalse((home / "index.yaml").exists())
        self.assertFalse((home / "routes.yaml").exists())

    def test_meta_missing(self):
        home = self.tmp / "home"
        home.mkdir()
        self.assert_error(sync(home, self.env), str(home / "meta.yaml"))
        self.assert_no_index(home)

    def test_meta_unreadable_or_not_mapping(self):
        for name, text in (("broken", "sources: [\n"), ("list", "- a\n- b\n"), ("empty", "")):
            with self.subTest(name):
                home = self.tmp / name
                make_home(home, text, {}, self.env)
                self.assert_error(sync(home, self.env), str(home / "meta.yaml"))
                self.assert_no_index(home)

    def test_offline_clone_missing_keeps_old_index(self):
        home = self.tmp / "home"
        make_home(home, {"sources": [source()]}, {}, self.env)
        for name in ("index.yaml", "routes.yaml"):
            (home / name).write_text(OLD, encoding="utf-8")
        self.assert_error(sync(home, self.env), "acme/kit", str(home / "acme" / "kit"), "--offline")
        for name in ("index.yaml", "routes.yaml"):
            self.assertEqual((home / name).read_text(encoding="utf-8"), OLD)

    def test_write_failure_restores_both_files(self):
        for report, missing_index, failed in product((False, True), (False, True), ("index.yaml", "routes.yaml")):
            with self.subTest(report=report, missing_index=missing_index, failed=failed):
                home = self.tmp / f"home-{report}-{missing_index}-{failed}"
                make_home(home, {"sources": []}, {}, self.env)
                index, routes = home / "index.yaml", home / "routes.yaml"
                old_index = b"version: 2\nsources: []\n# old\n"
                old_routes = b"version: 1\nskills: []\n# old\n"
                if not missing_index:
                    index.write_bytes(old_index)
                routes.write_bytes(old_routes)
                code = f"""
import shutil, sys
from pathlib import Path
import sync
original = shutil.copyfile
def fail(src, dst, *args, **kwargs):
    if Path(src).name == {failed!r} and Path(dst) == Path({str(home / failed)!r}):
        Path(dst).write_text('partial', encoding='utf-8')
        raise OSError('injected write failure')
    return original(src, dst, *args, **kwargs)
shutil.copyfile = fail
sys.argv = ['sync.py', '--offline', '--home', {str(home)!r}] + {['--report'] if report else []!r}
sync.main()
"""
                r = run_module(PLUGIN / "scripts", code, env=self.env)
                self.assert_error(r, "injected write failure")
                self.assertEqual(index.read_bytes() if index.exists() else None,
                                 None if missing_index else old_index)
                self.assertEqual(routes.read_bytes(), old_routes)
                self.assertEqual(list(home.glob(".tmp-sync-*")), [])

    def test_failed_restore_keeps_backup(self):
        home = self.tmp / "home"
        make_home(home, {"sources": []}, {}, self.env)
        index, routes = home / "index.yaml", home / "routes.yaml"
        old_index = b"version: 2\nsources: []\n# old\n"
        old_routes = b"version: 1\nskills: []\n# old\n"
        index.write_bytes(old_index)
        routes.write_bytes(old_routes)
        code = f"""
import shutil, sys
from pathlib import Path
import sync
original = shutil.copyfile
def fail(src, dst, *args, **kwargs):
    if Path(dst) == Path({str(routes)!r}):
        if Path(src).name == 'routes.yaml':
            Path(dst).write_text('partial', encoding='utf-8')
            raise OSError('injected write failure')
        if Path(src).name == 'routes.yaml.bak':
            raise OSError('injected restore failure')
    return original(src, dst, *args, **kwargs)
shutil.copyfile = fail
sys.argv = ['sync.py', '--offline', '--home', {str(home)!r}]
sync.main()
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assert_error(r, "injected write failure", "injected restore failure")
        self.assertEqual(index.read_bytes(), old_index)
        backups = list(home.glob(".tmp-sync-*/routes.yaml.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), old_routes)
        self.assertIn(str(backups[0].parent), r.err)

    def test_output_links_and_permissions_are_preserved(self):
        home = self.tmp / "home"
        make_home(home, {"sources": []}, {}, self.env)
        routes = self.tmp / "routes-target.yaml"
        routes.write_text(OLD, encoding="utf-8")
        routes.chmod(0o640)
        (home / "routes.yaml").symlink_to(routes)
        index = self.tmp / "index-target.yaml"
        index.write_text(OLD, encoding="utf-8")
        os.link(index, home / "index.yaml")
        result = sync(home, self.env)
        self.assertEqual(result.code, 0, result.err)
        self.assertTrue((home / "routes.yaml").is_symlink())
        self.assertEqual(routes.stat().st_mode & 0o777, 0o640)
        self.assertIn("skills: []", routes.read_text(encoding="utf-8"))
        self.assertIn("sources: []", index.read_text(encoding="utf-8"))
        self.assertEqual(index.stat().st_ino, (home / "index.yaml").stat().st_ino)

    def test_output_files_must_not_share_an_inode(self):
        home = self.tmp / "home"
        make_home(home, {"sources": []}, {}, self.env)
        index, routes = home / "index.yaml", home / "routes.yaml"
        index.write_text(OLD, encoding="utf-8")
        os.link(index, routes)
        self.assert_error(sync(home, self.env), "같은 파일")
        self.assertEqual(index.read_text(encoding="utf-8"), OLD)
        self.assertEqual(routes.read_text(encoding="utf-8"), OLD)
        self.assertEqual(list(home.glob(".tmp-sync-*")), [])

    def test_unwritable_routes_preserves_old_files(self):
        home = self.tmp / "home"
        make_home(home, {"sources": []}, {}, self.env)
        index, routes = home / "index.yaml", home / "routes.yaml"
        index.write_text("version: 2\nsources: []\n# old\n", encoding="utf-8")
        routes.write_text("version: 1\nskills: []\n# old\n", encoding="utf-8")
        old_index, old_routes = index.read_bytes(), routes.read_bytes()
        routes.chmod(0o400)
        if os.access(routes, os.W_OK):
            self.skipTest("현재 사용자가 읽기 전용 파일에도 쓸 수 있음")
        self.assert_error(sync(home, self.env), str(routes))
        self.assertEqual(index.read_bytes(), old_index)
        self.assertEqual(routes.read_bytes(), old_routes)
        self.assertEqual(list(home.glob(".tmp-sync-*")), [])

    def test_fetch_failure(self):
        home = self.tmp / "home"
        gone = self.tmp / "gone-upstream"
        make_home(home, {"sources": [source(url=str(gone))]}, {"acme/kit": KIT}, self.env)
        git(home / "acme" / "kit", "remote", "add", "origin", gone, env=self.env)
        r = self.run_script(SYNC, "--home", home)
        self.assert_error(r, "acme/kit", "fetch", str(gone))
        self.assertNotIn("skills @", r.out)
        self.assert_no_index(home)

    def test_clone_failure(self):
        home = self.tmp / "home"
        gone = self.tmp / "gone-upstream"
        make_home(home, {"sources": [source(url=str(gone))]}, {}, self.env)
        self.assert_error(self.run_script(SYNC, "--home", home), "acme/kit", "clone", str(gone))
        self.assert_no_index(home)

    def test_rev_parse_failure(self):
        home = self.tmp / "home"
        make_home(home, {"sources": [source()]}, {}, self.env)
        (home / "acme" / "kit").mkdir(parents=True)
        self.assert_error(sync(home, self.env), "acme/kit", "rev-parse")
        self.assert_no_index(home)

    def test_required_field_missing(self):
        for field in ("id", "url", "include"):
            with self.subTest(field):
                home = self.tmp / field
                second = source("acme/two")
                del second[field]
                make_home(home, {"sources": [source(), second]}, {"acme/kit": KIT, "acme/two": KIT}, self.env)
                self.assert_error(sync(home, self.env), "2", field)
                self.assert_no_index(home)

    def test_exclude_null_is_no_exclude(self):
        home = self.tmp / "home"
        make_home(home, {"sources": [source(exclude=None)]}, {"acme/kit": KIT}, self.env)
        r = sync(home, self.env)
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("acme/kit: 1 skills @", r.out)


class UnknownOptionTest(ScriptTestCase):
    def test_unknown_option_downloads_nothing(self):
        upstream = self.tmp / "upstream"
        init_repo(upstream, KIT, self.env)
        home = self.tmp / "home"
        home.mkdir()
        write_yaml(home / "meta.yaml", {"sources": [source(url=str(upstream))]})
        for args in (("--ofline",), ("extra",)):
            with self.subTest(args):
                r = self.run_script(SYNC, *args, "--home", home)
                self.assertEqual(r.code, 2, r.err)
                self.assertIn("usage:", r.err)
                self.assertIn(args[0], r.err)
                self.assertEqual(r.out, "")
                self.assertFalse((home / "acme").exists())
                self.assertEqual(sorted(p.name for p in home.iterdir()), ["meta.yaml"])



class SyncGitMissingTest(ScriptTestCase):
    def test_git_missing(self):
        """git을 찾을 수 없어도 traceback 대신 error: 한 줄과 종료 코드 1로 끝난다."""
        home = self.tmp / "home"
        home.mkdir()
        write_yaml(home / "meta.yaml", {"version": 1, "sources": [source(url=str(self.tmp / "nowhere"))]})
        bindir = self.tmp / "bin"
        bindir.mkdir()
        (bindir / "uv").symlink_to(shutil.which("uv"))
        r = run_script(SYNC, "--home", home, env=dict(self.env, PATH=str(bindir)))
        self.assertEqual(r.code, 1, r.err)
        self.assertNotIn("Traceback", r.err)
        errors = [ln for ln in r.err.splitlines() if ln.startswith("error:")]
        self.assertEqual(len(errors), 1, r.err)
        self.assertIn("acme/kit: git clone 실패", errors[0])
        self.assertFalse((home / "index.yaml").exists())
