"""sync.py: 실패 원인의 한 줄 안내(종료 코드 1)와 모르는 옵션 거부(종료 코드 2)."""

import os
import shutil
from itertools import product

from tests.helpers import (
    PLUGIN, SYNC, ScriptTestCase, commit_files, copy_tree, git, init_repo, make_home, run_module, run_script, skill_md,
    sync, tree_files, write_yaml,
)

KIT = {"skills/a/SKILL.md": skill_md("a", "A skill.")}
OLD = "old\n"


def source(sid: str = "acme/kit", url: object = "unused", **fields) -> dict:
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
        for name, text in (("broken", "sources: [\n"), ("list", "- a\n- b\n"), ("empty", ""), ("deep", "[" * 5000)):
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

    def test_killed_writer_is_recovered_by_supported_reader(self):
        import json

        home = self.tmp / "home-killed"
        make_home(home, {"sources": [source()]}, {"acme/kit": KIT}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        index, routes = home / "index.yaml", home / "routes.yaml"
        old_index, old_routes = index.read_bytes(), routes.read_bytes()
        write_yaml(home / "meta.yaml", {"sources": []})
        code = f"""
import os, sys
from pathlib import Path
import shutil, sync
original = shutil.copyfile
def stop_after_index(src, dst, *args, **kwargs):
    result = original(src, dst, *args, **kwargs)
    if Path(dst) == Path({str(index)!r}):
        os._exit(23)
    return result
shutil.copyfile = stop_after_index
sys.argv = ['sync.py', '--offline', '--home', {str(home)!r}]
sync.main()
"""
        stopped = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual(stopped.code, 23, stopped.err)
        self.assertNotEqual(index.read_bytes(), old_index)
        reader = run_module(PLUGIN / "scripts", f"""
import json
from pathlib import Path
import data_folder_state as state
print(json.dumps(state.read_generated(Path({str(home)!r}), ('index.yaml', 'routes.yaml'))))
""", env=self.env)
        self.assertEqual(reader.code, 0, reader.err)
        self.assertEqual(
            json.loads(reader.out),
            {"index.yaml": old_index.decode(), "routes.yaml": old_routes.decode()},
        )
        self.assertEqual(list(home.glob(".tmp-sync-*")), [])

    def test_supported_reader_waits_for_writer_to_finish_pair(self):
        import json
        import subprocess
        import sys
        import time

        home = self.tmp / "home-concurrent"
        make_home(home, {"sources": [source()]}, {"acme/kit": KIT}, self.env)
        self.assertEqual(sync(home, self.env).code, 0)
        write_yaml(home / "meta.yaml", {"sources": []})
        signal, release, reader_started = (
            self.tmp / "writer-staged",
            self.tmp / "writer-release",
            self.tmp / "reader-started",
        )
        writer_code = f"""
import os, sys, time
from pathlib import Path
import data_folder_state as state, sync
original = state.shutil.copyfile
def hold_after_index(src, dst, *args, **kwargs):
    result = original(src, dst, *args, **kwargs)
    if Path(dst) == Path({str(home / "index.yaml")!r}):
        Path({str(signal)!r}).touch()
        deadline = time.monotonic() + 10
        while not Path({str(release)!r}).exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        if not Path({str(release)!r}).exists():
            os._exit(24)
    return result
state.shutil.copyfile = hold_after_index
sys.argv = ['sync.py', '--offline', '--home', {str(home)!r}]
sync.main()
"""
        reader_code = f"""
import json
from pathlib import Path
import data_folder_state as state
Path({str(reader_started)!r}).touch()
print(json.dumps(state.read_generated(Path({str(home)!r}), ('index.yaml', 'routes.yaml'))))
"""
        env = {**self.env, "PYTHONPATH": str(PLUGIN / "scripts")}
        writer = subprocess.Popen(
            [sys.executable, "-B", "-c", writer_code],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        reader = None
        try:
            deadline = time.monotonic() + 5
            while not signal.exists() and writer.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(signal.exists(), "writer did not pause after writing index.yaml")
            reader = subprocess.Popen(
                [sys.executable, "-B", "-c", reader_code],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            deadline = time.monotonic() + 5
            while not reader_started.exists() and reader.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(reader_started.exists(), "reader did not start")
            time.sleep(0.1)
            self.assertIsNone(reader.poll(), "reader returned while the writer held the lock")
            release.touch()
            writer_out, writer_err = writer.communicate(timeout=10)
            reader_out, reader_err = reader.communicate(timeout=10)
            self.assertEqual(writer.returncode, 0, writer_err)
            self.assertEqual(reader.returncode, 0, reader_err)
            observed = json.loads(reader_out)
            self.assertEqual(observed["index.yaml"], (home / "index.yaml").read_text(encoding="utf-8"))
            self.assertEqual(observed["routes.yaml"], (home / "routes.yaml").read_text(encoding="utf-8"))
            self.assertEqual(list(home.glob(".tmp-sync-*")), [])
        finally:
            release.touch()
            for process in (writer, reader):
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)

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

    def test_bad_id_runs_nothing_outside_home(self):
        """id가 데이터 폴더 밖을 가리켜도 그 자리의 저장소와 폴더를 건드리지 않고, 앞의 source도 내려받지 않는다."""
        upstream, victim, home = self.tmp / "upstream", self.tmp / "victim", self.tmp / "home"
        init_repo(upstream, KIT, self.env)
        git(self.tmp, "clone", "-q", upstream.as_uri(), victim, env=self.env)
        head = git(victim, "rev-parse", "HEAD", env=self.env)
        (victim / "skills/a/SKILL.md").write_text("커밋하지 않은 변경", encoding="utf-8")
        commit_files(upstream, {"new.md": "new\n"}, self.env)
        before = tree_files(self.tmp / "victim" / ".git")
        for sid in ("../victim", str(victim), "a/..", "a/../../victim", "../gone"):
            write_yaml(home / "meta.yaml", {"sources": [source(url=upstream.as_uri()), source(sid, upstream.as_uri())]})
            for args in ((), ("--offline",), ("--report",), ("--keep-going", "--source", sid)):
                with self.subTest(sid=sid, args=args):
                    line = self.assert_error(self.run_script(SYNC, *args, "--home", home), "sources 2번째 항목의 id 형식이 잘못됨")
                    self.assertTrue(line.startswith(f"error: meta.yaml 의 sources 2번째 항목의 id 형식이 잘못됨 ({home / 'meta.yaml'}): "))
                    self.assertEqual(sorted(p.name for p in home.iterdir()), ["meta.yaml"])
        self.assertFalse((self.tmp / "gone").exists())
        self.assertEqual((victim / "skills/a/SKILL.md").read_text(encoding="utf-8"), "커밋하지 않은 변경")
        self.assertEqual(git(victim, "rev-parse", "HEAD", env=self.env), head)
        self.assertEqual(tree_files(self.tmp / "victim" / ".git"), before)

    def test_broken_clone_never_reaches_enclosing_repository(self):
        """clone의 .git이 비어 있어도 데이터 폴더를 담은 저장소의 주소, 이력, 파일을 바꾸지 않는다."""
        upstream, outer = self.tmp / "upstream", self.tmp / "outer"
        init_repo(upstream, KIT, self.env)
        head = init_repo(outer, {"kept.md": "committed\n"}, self.env)
        git(outer, "remote", "add", "origin", upstream.as_uri(), env=self.env)
        (outer / "kept.md").write_text("커밋하지 않은 변경", encoding="utf-8")
        home = outer / "home"
        write_yaml(home / "meta.yaml", {"sources": [source(url=str(upstream))]})
        (home / "acme" / "kit" / ".git").mkdir(parents=True)
        for args in ((), ("--keep-going",), ("--offline",)):
            with self.subTest(args):
                self.assert_error(self.run_script(SYNC, *args, "--home", home), "acme/kit: git ")
                self.assert_no_index(home)
        self.assertEqual((outer / "kept.md").read_text(encoding="utf-8"), "커밋하지 않은 변경")
        self.assertEqual(git(outer, "rev-parse", "HEAD", env=self.env), head)
        self.assertEqual(git(outer, "remote", "get-url", "origin", env=self.env), upstream.as_uri())
        self.assertFalse((outer / ".git" / "FETCH_HEAD").exists())

    def test_source_clone_symlink_is_not_modified(self):
        victim = self.tmp / "victim"
        init_repo(victim, KIT, self.env)
        skill = victim / "skills" / "a" / "SKILL.md"
        skill.write_text("uncommitted user content\n", encoding="utf-8")
        head = git(victim, "rev-parse", "HEAD", env=self.env)
        status = git(victim, "status", "--porcelain", env=self.env)
        config = (victim / ".git" / "config").read_bytes()
        for number, args in enumerate((("--offline",), ())):
            with self.subTest(args=args):
                home = self.tmp / f"home-{number}"
                write_yaml(home / "meta.yaml", {"version": 1, "sources": [source("acme/kit", victim.as_uri())]})
                (home / "acme").mkdir()
                (home / "acme" / "kit").symlink_to(victim, target_is_directory=True)
                r = self.run_script(SYNC, *args, "--home", home)
                self.assert_error(r, "안전하지 않아")
                self.assertFalse((home / "index.yaml").exists())
                self.assertFalse((home / "routes.yaml").exists())
                self.assertEqual((skill.read_text(encoding="utf-8"), git(victim, "rev-parse", "HEAD", env=self.env),
                                  git(victim, "status", "--porcelain", env=self.env),
                                  (victim / ".git" / "config").read_bytes()),
                                 ("uncommitted user content\n", head, status, config))

    def test_git_dir_symlink_is_not_modified(self):
        outside = self.tmp / "outside"
        init_repo(outside, KIT, self.env)
        config = (outside / ".git" / "config").read_bytes()
        head = git(outside, "rev-parse", "HEAD", env=self.env)
        home = self.tmp / "home-gitdir"
        clone = home / "acme" / "kit"
        init_repo(clone, KIT, self.env)
        shutil.rmtree(clone / ".git")
        (clone / ".git").symlink_to(outside / ".git", target_is_directory=True)
        write_yaml(home / "meta.yaml", {"version": 1, "sources": [source("acme/kit", outside.as_uri())]})
        r = self.run_script(SYNC, "--offline", "--home", home)
        self.assert_error(r, "안전하지 않아")
        self.assert_no_index(home)
        self.assertFalse((outside / ".git" / "info" / "attributes").exists())
        self.assertEqual((git(outside, "rev-parse", "HEAD", env=self.env),
                          git(outside, "status", "--porcelain", env=self.env),
                          (outside / ".git" / "config").read_bytes()),
                         (head, "", config))

    def test_reflog_symlink_is_not_modified(self):
        home = self.tmp / "home-reflog"
        clone = home / "acme" / "kit"
        init_repo(clone, KIT, self.env)
        outside = self.tmp / "reflog"
        outside.write_text("keep", encoding="utf-8")
        log = clone / ".git" / "logs" / "HEAD"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.unlink(missing_ok=True)
        log.symlink_to(outside)
        write_yaml(home / "meta.yaml", {"version": 1, "sources": [source("acme/kit", clone.as_uri())]})
        r = self.run_script(SYNC, "--offline", "--home", home)
        self.assert_error(r, "안전하지 않아")
        self.assert_no_index(home)
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep")

    def test_core_worktree_cannot_redirect_sync(self):
        upstream = self.tmp / "upstream-worktree"
        init_repo(upstream, KIT, self.env)
        home = self.tmp / "home-worktree"
        write_yaml(home / "meta.yaml", {"version": 1, "sources": [source("acme/kit", upstream.as_uri())]})
        self.assertEqual(self.run_script(SYNC, "--home", home).code, 0)
        clone = home / "acme" / "kit"
        outside = self.tmp / "outside-worktree"
        external = outside / "skills" / "a" / "SKILL.md"
        external.parent.mkdir(parents=True)
        external.write_text("outside user content\n", encoding="utf-8")
        commit_files(upstream, {"skills/a/SKILL.md": skill_md("a", "Updated.")}, self.env)
        expected = git(upstream, "rev-parse", "HEAD", env=self.env)
        git(clone, "config", "core.worktree", str(outside), env=self.env)
        r = self.run_script(SYNC, "--home", home)
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(git(clone, "rev-parse", "HEAD", env=self.env), expected)
        self.assertEqual((clone / "skills" / "a" / "SKILL.md").read_text(encoding="utf-8"), skill_md("a", "Updated."))
        self.assertEqual(external.read_text(encoding="utf-8"), "outside user content\n")

    def test_option_like_values_are_not_git_options(self):
        """-로 시작하는 url과 branch를 git이 옵션으로 읽으면 meta.yaml의 값으로 명령이 실행된다."""
        marker, upstream, home = self.tmp / "marker", self.tmp / "upstream", self.tmp / "home"
        init_repo(upstream, KIT, self.env)
        option = f"--upload-pack=touch {marker};git-upload-pack"
        write_yaml(home / "meta.yaml", {"sources": [source(url=str(upstream))]})
        self.assertEqual(self.run_script(SYNC, "--home", home).code, 0)
        for fields in ({"url": str(upstream), "branch": option}, {"url": option}):
            for present in (True, False):
                with self.subTest(fields=fields, present=present):
                    target = copy_tree(home, self.tmp / f"home-{len(fields)}-{present}")
                    if not present:
                        shutil.rmtree(target / "acme" / "kit")
                    write_yaml(target / "meta.yaml", {"sources": [source(**fields)]})
                    self.assert_error(self.run_script(SYNC, "--home", target), "acme/kit: git ")
                    self.assertFalse(marker.exists())

    def test_invalid_meta_values_download_and_write_nothing(self):
        upstream = self.tmp / "upstream"
        init_repo(upstream, KIT, self.env)
        good = source(url=upstream.as_uri())
        item, groups = "meta.yaml 의 sources 2번째 항목의 {} 형식이 잘못됨", "meta.yaml 의 category_groups 형식이 잘못됨"
        for n, (meta, message) in enumerate((
            ({"sources": [good, source("a/b", 5)]}, item.format("url")),
            ({"sources": [good, source("a/b", url="https://user:unit-secret@example.invalid/repo.git")]}, item.format("url")),
            ({"sources": [good, source("a/b", include=["/etc/SKILL.md"])]}, item.format("include")),
            ({"sources": [good, source("a/b", exclude=["../x/SKILL.md"])]}, item.format("exclude")),
            ({"sources": [good, source("a/b", priority="5")]}, item.format("priority")),
            ({"sources": [good, source("a/b", category_from_path=-1)]}, item.format("category_from_path")),
            ({"sources": [good, source("ACME/Kit", good["url"])]}, "meta.yaml 의 sources 1번째와 2번째 항목의 id 가 같음"),
            ({"sources": [good], "category_groups": {"ui": "web"}}, groups),
            ({"sources": {"a": 1}}, "meta.yaml 의 sources 가 목록이 아님"),
            ({"sources": [good, "a/b"]}, "meta.yaml 의 sources 2번째 항목이 매핑이 아님"),
        )):
            with self.subTest(message=message):
                home = self.tmp / f"home-{n}"
                write_yaml(home / "meta.yaml", meta)
                line = self.assert_error(self.run_script(SYNC, "--home", home))
                self.assertTrue(line.startswith(f"error: {message} ({home / 'meta.yaml'})"), line)
                self.assertNotIn("unit-secret", line)
                self.assertEqual(sorted(p.name for p in home.iterdir()), ["meta.yaml"])

    def test_invalid_yaml_error_redacts_credentials(self):
        home = self.tmp / "malformed-meta"
        home.mkdir()
        secret = "unit-yaml-secret"
        (home / "meta.yaml").write_text(
            f'version: 1\nsources:\n  - url: "https://example.invalid/repo.git?token={secret}\n',
            encoding="utf-8",
        )

        parsed = run_module(PLUGIN / "scripts", f"""
from pathlib import Path
import sync
try:
    sync.load_meta(Path({str(home)!r}))
except sync.SyncError as error:
    print(error)
""", env=self.env)
        self.assertEqual((parsed.code, parsed.err), (0, ""))
        self.assertNotIn(secret, parsed.out)

        result = self.run_script(SYNC, "--home", home)

        self.assertEqual(result.code, 1, result.err)
        self.assertNotIn(secret, result.out + result.err)

    def test_null_optional_fields_are_absent(self):
        upstream = self.tmp / "upstream"
        init_repo(upstream, KIT, self.env)
        home = self.tmp / "home"
        nulls = dict.fromkeys(("branch", "exclude", "category", "category_from_path", "priority"))
        write_yaml(home / "meta.yaml", {"category_groups": None, "sources": [source(url=upstream.as_uri(), **nulls)]})
        r = self.run_script(SYNC, "--home", home)
        self.assertEqual((r.code, r.err.splitlines()[-1]), (0, "warn: acme/kit/skills/a/SKILL.md: 분야 없음"), r.err)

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
        uv = shutil.which("uv")
        if not uv:
            self.skipTest("uv가 PATH에 없음")
        (bindir / "uv").symlink_to(uv)
        r = run_script(SYNC, "--home", home, env=dict(self.env, PATH=str(bindir)))
        self.assertEqual(r.code, 1, r.err)
        self.assertNotIn("Traceback", r.err)
        errors = [ln for ln in r.err.splitlines() if ln.startswith("error:")]
        self.assertEqual(len(errors), 1, r.err)
        self.assertIn("acme/kit: git clone 실패", errors[0])
        self.assertFalse((home / "index.yaml").exists())
