"""배포 사본 갱신의 게시: 교체와 읽기의 동시 실행, 사용자 목록 정리의 링크 유지와 중단 뒤 마무리."""

import json
import subprocess
import sys
import tempfile

import yaml

from tests.helpers import SYNC, commit_files, git, init_repo, load_yaml, run_module, skill_md, sync
from tests.test_data_home import GROUPS, LIST_FILES, SCRIPTS, DataHomeCase

MAIN = """
import sys
sys.argv = ["data_home.py", "refresh-dist", "--home", {home!r}, "--json"]
sys.exit(data_home.main())
"""


class CommitPathsTest(DataHomeCase):
    def test_refresh_does_not_commit_to_a_parent_repository(self):
        outer = self.tmp / "outer"
        init_repo(outer, {"kept.md": "kept\n"}, self.env)
        home = outer / "nested-home"
        home.mkdir()
        (home / "meta.yaml").write_text("version: 1\nsources: []\n", encoding="utf-8")
        before = (git(outer, "rev-parse", "HEAD", env=self.env), git(outer, "status", "--porcelain", env=self.env))
        code = f"""
from pathlib import Path
import distribution
try:
    distribution.commit_refresh(Path({str(home)!r}), "a" * 40, [], False)
except distribution.Fail as e:
    print(e)
"""
        result = run_module(SCRIPTS, code, env=self.env)
        self.assertEqual(result.code, 0, result.err)
        self.assertIn("데이터 폴더 커밋에 실패했습니다", result.out)
        self.assertEqual((git(outer, "rev-parse", "HEAD", env=self.env), git(outer, "status", "--porcelain", env=self.env)), before)

    def test_refresh_does_not_follow_core_worktree_outside_home(self):
        home = self.tmp / "home-with-git"
        init_repo(home, {"meta.yaml": "version: 1\nsources: []\n"}, self.env)
        outside = self.tmp / "outside-worktree"
        outside.mkdir()
        external = outside / "meta.yaml"
        external.write_text("outside user content\n", encoding="utf-8")
        git(home, "config", "core.worktree", str(outside), env=self.env)
        head = git(home, "rev-parse", "HEAD", env=self.env)
        index = (home / ".git" / "index").read_bytes()
        result = run_module(SCRIPTS, f"""
from pathlib import Path
import distribution
try:
    distribution.commit_refresh(Path({str(home)!r}), "a" * 40, [], False)
except distribution.Fail as e:
    print(e)
""", env=self.env)
        self.assertEqual(result.code, 0, result.err)
        self.assertIn("데이터 폴더 커밋에 실패했습니다", result.out)
        self.assertEqual((external.read_text(encoding="utf-8"), git(home, "rev-parse", "HEAD", env=self.env),
                          (home / ".git" / "index").read_bytes()),
                         ("outside user content\n", head, index))


class ConcurrentRefreshTest(DataHomeCase):
    # 폴더를 읽는 명령을 한 프로세스에서 되풀이해, 이름을 바꾸는 두 단계 사이를 자주 지나가게 한다.
    READ = """
import argparse, contextlib, io, json
from pathlib import Path
import data_home, registry
home, stop = Path({home!r}), Path({stop!r})
args = argparse.Namespace(ids=["acme/kit/foo"], extra=None, include_disabled=False)
count, bad = 0, []
print("ready", flush=True)
while not stop.exists():
    try:
        {body}
    except Exception as e:
        bad.append(repr(e))
    count += 1
print(json.dumps([count, bad[:5]]))
"""
    BODIES = {
        "status": """got = data_home.cmd_status(home, None)[0]
        if got["mode"] != "user" or not got["dist"] or not got["dist"]["commit"] or got["dist"]["stale"]:
            bad.append(got)""",
        "ensure": """got = data_home.cmd_ensure(home, args)
        if got[1] or len(got[0]["ready"]) != 1:
            bad.append(got)""",
        "find": """got = registry.load_registry(home)
        if got.mode != "user" or [r["id"] for _, r in got.routes] != ["acme/kit/bar", "acme/kit/foo"]:
            bad.append(repr(got))""",
    }

    def test_readers_during_real_refreshes(self):
        self.assertEqual(self.dh("ensure", "acme/kit/foo").code, 0)
        d = self.own_dist()
        stop = self.tmp / "stop"
        readers = []
        for body in (*self.BODIES.values(), self.BODIES["status"], self.BODIES["status"]):
            code = self.READ.format(home=str(self.home), stop=str(stop), body=body)
            p = subprocess.Popen([sys.executable, "-B", "-c", code], env={**self.env, "PYTHONPATH": str(SCRIPTS)},
                                 cwd=tempfile.gettempdir(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.addCleanup(lambda p=p: (p.kill() if p.poll() is None else None, p.communicate()))
            assert p.stdout is not None
            self.assertEqual(p.stdout.readline(), "ready\n")
            readers.append(p)
        try:
            for n in range(8):
                head = commit_files(d.path, {"note.txt": f"{n}\n"}, self.env)
                r = self.dh("refresh-dist")
                self.assertEqual(r.code, 0, r.err)
                self.assertEqual((r.json()["changed"], r.json()["dist_commit"], r.err), (True, head, ""))
                self.assertIsNotNone(r.json()["commit"])
        finally:
            stop.touch()
        for p in readers:
            out, err = p.communicate(timeout=30)
            count, bad = json.loads(out)
            self.assertGreater(count, 0)
            self.assertEqual((p.returncode, bad), (0, []), err)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.count(), 9)
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".tmp")], [])


class CleanLocalTest(DataHomeCase):
    """사용자 목록에 own/keep과 dist/dup이 있고, 새 배포 목록이 dist/dup을 등록한 상태에서 시작한다."""

    def setUp(self):
        super().setUp()
        groups = yaml.safe_dump({"category_groups": GROUPS}, sort_keys=False)
        entries = "".join(f"- id: {sid}\n  url: https://example.invalid/{sid}.git\n  include: [skills/*/SKILL.md]\n"
                          "  category: ui\n" for sid in ("own/keep", "dist/dup"))
        self.old_meta = f"# 사용자 목록\nversion: 1\n{groups}sources:\n{entries}"
        (self.home / "meta.yaml").write_text(self.old_meta, encoding="utf-8")
        for sid in ("own/keep", "dist/dup"):
            init_repo(self.home / sid, {"skills/s/SKILL.md": skill_md("s", "S.")}, self.env)
        self.assertEqual(sync(self.home, self.env).code, 0)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "chore: add sources")

    def publish_dup(self):
        d = self.own_dist()
        d.add_source("dist/dup", {"skills/s/SKILL.md": skill_md("s", "S.")}, include=["skills/*/SKILL.md"], category="ui")
        return d.publish()

    def lists(self):
        return ([s["id"] for s in load_yaml(self.home / "meta.yaml")["sources"]],
                [s["id"] for s in load_yaml(self.home / "index.yaml")["sources"]],
                [s["id"] for s in load_yaml(self.home / "routes.yaml")["skills"]])

    CLEAN = (["own/keep"], ["own/keep"], ["own/keep/s"])

    def leftovers(self):
        return [p.name for p in self.home.iterdir() if p.name.startswith(".tmp")]

    def refresh_with(self, patch):
        return run_module(SCRIPTS, f"import common, os, shutil\nimport data_home, distribution\n{patch}\n" + MAIN.format(home=str(self.home)),
                          env=self.env)

    def test_symlinked_files_stay_links(self):
        real = self.tmp / "real"
        real.mkdir()
        for name in LIST_FILES:
            (self.home / name).rename(real / name)
            (self.home / name).symlink_to(real / name)
        (real / "meta.yaml").chmod(0o600)
        self.commit()
        self.publish_dup()
        r = self.dh("refresh-dist")
        self.assertEqual((r.code, r.json()["removed_local"], r.json()["local_skipped"]), (0, ["dist/dup"], False), r.err)
        for name in LIST_FILES:
            self.assertTrue((self.home / name).is_symlink(), name)
        self.assertEqual(self.lists(), self.CLEAN)
        self.assertEqual((real / "meta.yaml").stat().st_mode & 0o777, 0o600)
        self.assertEqual(sorted(p.name for p in real.iterdir()), sorted(LIST_FILES))
        self.assertEqual(self.leftovers(), [])

    def test_dangling_local_marker_does_not_write_outside_home(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        target = outside / "marker"
        (self.home / ".tmp-local-publish").symlink_to(target)
        self.commit()
        self.publish_dup()

        r = self.dh("refresh-dist")

        self.assertEqual((r.code, r.json()["removed_local"], r.json()["local_skipped"]),
                         (0, ["dist/dup"], False), r.err)
        self.assertFalse(target.exists())
        self.assertEqual(self.lists(), self.CLEAN)
        self.assertEqual(self.leftovers(), [])

    def test_corrupt_recovery_meta_does_not_echo_yaml_value(self):
        marker = self.home / ".tmp-local-publish"
        invalid = b"version: !!int unit-secret\n"
        (self.home / "meta.yaml").write_bytes(invalid)
        marker.write_bytes(invalid)

        r = run_module(SCRIPTS, f"""
from pathlib import Path
import distribution
print(distribution.finish_local(Path({str(self.home)!r})))
""", env=self.env)

        self.assertEqual((r.code, r.out), (0, "([], True)\n"), r.err)
        self.assertNotIn("unit-secret", r.err)
        self.assertTrue(marker.exists())

    def test_finish_local_keeps_new_marker_after_sync(self):
        marker = self.home / ".tmp-local-publish"
        marker.write_bytes((self.home / "meta.yaml").read_bytes())

        r = run_module(SCRIPTS, f"""
from pathlib import Path
from types import SimpleNamespace
import distribution
def run_sync(home):
    marker = home / ".tmp-local-publish"
    marker.unlink()
    marker.write_bytes(b"new transaction")
    return SimpleNamespace(returncode=0, stderr="")
distribution.run_sync = run_sync
print(distribution.finish_local(Path({str(self.home)!r})))
""", env=self.env)

        self.assertEqual((r.code, r.out), (0, "([], True)\n"), r.err)
        self.assertEqual(marker.read_bytes(), b"new transaction")

    def test_finish_local_requeues_when_meta_changes_after_marker_removal(self):
        marker = self.home / ".tmp-local-publish"
        marker.write_bytes((self.home / "meta.yaml").read_bytes())
        new_meta = self.old_meta + "# edited during sync\n"

        r = run_module(SCRIPTS, f"""
from pathlib import Path
from types import SimpleNamespace
import distribution
def run_sync(home):
    (home / ".tmp-local-publish").unlink()
    (home / "meta.yaml").write_text({new_meta!r}, encoding="utf-8")
    return SimpleNamespace(returncode=0, stderr="")
distribution.run_sync = run_sync
print(distribution.finish_local(Path({str(self.home)!r})))
""", env=self.env)

        self.assertEqual((r.code, r.out), (0, "([], True)\n"), r.err)
        self.assertEqual(marker.read_bytes(), new_meta.encode("utf-8"))
        self.assertEqual((self.home / "meta.yaml").read_text(encoding="utf-8"), new_meta)

    def test_finish_local_replaces_stale_marker_after_meta_changes(self):
        marker = self.home / ".tmp-local-publish"
        marker.write_bytes((self.home / "meta.yaml").read_bytes())
        new_meta = self.old_meta + "# edited during sync\n"

        r = run_module(SCRIPTS, f"""
from pathlib import Path
from types import SimpleNamespace
import distribution
def run_sync(home):
    (home / "meta.yaml").write_text({new_meta!r}, encoding="utf-8")
    return SimpleNamespace(returncode=0, stderr="")
distribution.run_sync = run_sync
print(distribution.finish_local(Path({str(self.home)!r})))
""", env=self.env)

        self.assertEqual((r.code, r.out), (0, "([], True)\n"), r.err)
        self.assertEqual(marker.read_bytes(), new_meta.encode("utf-8"))
        self.assertEqual((self.home / "meta.yaml").read_text(encoding="utf-8"), new_meta)

    def test_approved_stops_do_not_block_cleanup(self):
        """사용자가 이미 승인한 커밋은 정리에서 다시 검사하지 않는다."""
        head = commit_files(self.home / "own" / "keep", {"skills/s/x.sh": "rm -rf ~\n"}, self.env)
        r = self.run_script(SYNC, "--offline", "--home", self.home, "--accept-stops", f"own/keep@{head}")
        self.assertEqual(r.code, 0, r.err)
        self.commit()
        self.publish_dup()
        r = self.dh("refresh-dist")
        self.assertEqual((r.code, r.json()["removed_local"], r.json()["local_skipped"]), (0, ["dist/dup"], False), r.err)
        self.assertEqual(self.lists(), self.CLEAN)

    def assert_finished(self, r, head):
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(self.lists(), self.CLEAN)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(load_yaml(self.home / ".distributed" / "source.yaml")["commit"], head)

    STOPS = {
        # meta.yaml을 바꾼 뒤 인덱스를 게시하기 전
        "before pair": "distribution.write_generated_pair = lambda *a: os._exit(23)",
        # 인덱스 두 개 가운데 하나만 기록한 뒤
        "inside pair": """
copy = shutil.copyfile
def stop(src, dst, **kw):
    copy(src, dst, **kw)
    if str(dst) == os.path.join({home!r}, "index.yaml"):
        os._exit(23)
shutil.copyfile = stop""",
    }

    def stop_at(self, name):
        r = self.refresh_with(self.STOPS[name].format(home=str(self.home)))
        self.assertEqual(r.code, 23, r.err)
        self.assertEqual(self.lists()[0], ["own/keep"])

    def test_next_refresh_finishes_interrupted_publish(self):
        self.commit()
        base = self.git("rev-parse", "HEAD")
        head = self.publish_dup()
        for name in self.STOPS:
            with self.subTest(name):
                self.stop_at(name)
                # 배포 사본이 먼저이므로 검색 결과는 그동안에도 같다.
                ids = run_module(SCRIPTS, f"import registry, pathlib\nprint(sorted(r['id'] for _, r in registry.load_registry(pathlib.Path({str(self.home)!r})).routes))", env=self.env)
                self.assertEqual(ids.out.strip(), "['acme/kit/bar', 'acme/kit/foo', 'dist/dup/s', 'own/keep/s']", ids.err)
                r = self.dh("refresh-dist")
                self.assert_finished(r, head)
                data = r.json()
                self.assertEqual((data["changed"], data["removed_local"], data["local_skipped"]), (False, ["dist/dup"], False))
                self.assertEqual(data["commit"], self.git("rev-parse", "HEAD"))
                self.assertIn("Removed from the local list: dist/dup", self.git("log", "-1", "--format=%B"))
                self.git("reset", "-q", "--hard", base)

    def test_interrupted_publish_with_unreadable_index_does_not_expose_yaml_value(self):
        self.commit()
        self.publish_dup()
        self.stop_at("before pair")
        (self.home / "index.yaml").write_text("!!int unit-yaml-secret\n", encoding="utf-8")

        r = self.dh("refresh-dist")

        self.assertEqual(r.code, 0, r.err)
        self.assertNotIn("unit-yaml-secret", r.out + r.err)
        self.assertEqual((r.json()["removed_local"], r.json()["local_skipped"]), ([], False))
        self.assertEqual(self.lists(), self.CLEAN)
        self.assertEqual(self.leftovers(), [])

    def test_next_sync_finishes_interrupted_publish(self):
        self.commit()
        head = self.publish_dup()
        for name in self.STOPS:
            self.stop_at(name)
            self.assertEqual(sync(self.home, self.env).code, 0)
            self.assertEqual(self.lists(), self.CLEAN)
            self.assert_finished(self.dh("refresh-dist"), head)
            break

    def test_edit_after_interruption_is_left_alone(self):
        self.commit()
        self.publish_dup()
        self.stop_at("before pair")
        text = (self.home / "meta.yaml").read_text(encoding="utf-8") + "# 사용자가 고침\n"
        (self.home / "meta.yaml").write_text(text, encoding="utf-8")
        r = self.dh("refresh-dist")
        self.assertEqual((r.code, r.json()["changed"], r.json()["commit"]), (0, False, None), r.err)
        self.assertEqual((self.home / "meta.yaml").read_text(encoding="utf-8"), text)

    def test_failed_publish_restores_meta(self):
        self.commit()
        self.publish_dup()
        before = {n: (self.home / n).read_bytes() for n in LIST_FILES}
        r = self.refresh_with("""
def broken(*args):
    raise OSError("injected")
distribution.write_generated_pair = broken""")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual((r.json()["changed"], r.json()["local_skipped"], r.json()["removed_local"]), (True, True, []))
        self.assertIn("사용자 목록 정리를 건너뛰었습니다: injected", r.err)
        self.assertEqual({n: (self.home / n).read_bytes() for n in LIST_FILES}, before)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_edit_during_cleanup_is_not_overwritten(self):
        self.commit()
        self.publish_dup()
        edited = self.old_meta + "# 정리하는 동안 고침\n"
        r = self.refresh_with(f"""
run = distribution.run_sync
def run_sync(home, linked_source_root=None):
    done = run(home, linked_source_root=linked_source_root)
    (common.Path({str(self.home)!r}) / "meta.yaml").write_text({edited!r}, encoding="utf-8")
    return done
distribution.run_sync = run_sync""")
        self.assertEqual((r.code, r.json()["local_skipped"], r.json()["removed_local"]), (0, True, []), r.err)
        self.assertIn("정리하는 동안 바뀌어 정리를 건너뛰었습니다", r.err)
        self.assertEqual((self.home / "meta.yaml").read_text(encoding="utf-8"), edited)
        self.assertEqual(self.lists()[1], ["own/keep", "dist/dup"])

    def test_source_id_outside_home_is_rejected(self):
        text = self.old_meta.replace("own/keep", "../escape")
        (self.home / "meta.yaml").write_text(text, encoding="utf-8")
        self.commit()
        self.publish_dup()
        r = self.dh("refresh-dist")
        self.assertEqual((r.code, r.json()["changed"], r.json()["local_skipped"]), (0, True, True), r.err)
        self.assertIn("사용자 목록 정리를 건너뛰었습니다: meta.yaml 의 sources 1번째 항목의 id 형식이 잘못됨", r.err)
        self.assertEqual((self.home / "meta.yaml").read_text(encoding="utf-8"), text)
