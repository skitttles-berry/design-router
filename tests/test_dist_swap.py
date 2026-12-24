"""배포 사본 교체: 잠금 아래의 모드 판정, 교체 절차, 중단된 교체의 복구, 복구하지 않는 점검.

교체와 읽기를 실제 프로세스로 겹쳐 실행해, 읽는 쪽이 작성자 모드나 섞인 사본을 보지 않는지 확인한다.
"""

import json
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from tests.helpers import DATA_HOME, PLUGIN, SYNC, ScriptTestCase, load_yaml, run_module, tree_files, write_yaml

SCRIPTS = PLUGIN / "scripts"
# 세대마다 스킬 id가 달라서, 다른 세대의 index와 routes가 섞이면 routes 항목이 남지 않는다.
LIB = """
import json, os, signal, sys, time
from pathlib import Path
import data_folder_state as state, registry, yaml
home = Path({home!r})
def write_gen(gen):
    def write(dest):
        dest.mkdir()
        skill = "a/b/s%s" % gen
        docs = {{"meta.yaml": {{"gen": gen}},
                "index.yaml": {{"version": 2, "sources": [{{"id": "a/b", "commit": str(gen), "skills": [{{"id": skill, "path": "a/b"}}]}}]}},
                "routes.yaml": {{"version": 1, "skills": [{{"id": skill}}]}}, "source.yaml": {{"commit": str(gen)}}}}
        for name, doc in docs.items():
            (dest / name).write_text(yaml.safe_dump(doc))
    return write
def seen():
    reg = registry.load_registry(home)
    return [reg.mode, reg.meta.get("gen"), [s["commit"] for _, s in reg.sources], [r["id"] for _, r in reg.routes]]
def whole(gen):
    return ["user", gen, [str(gen)], ["a/b/s%s" % gen]]
"""


def snapshot(root):
    """폴더 안 모든 항목의 이름, 종류, 내용, 수정 시각을 모은다."""
    out = {}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        out[str(path.relative_to(root))] = (info.st_mode, info.st_mtime_ns, path.read_bytes() if path.is_file() else None)
    return out


class SwapCase(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.home.mkdir()
        write_yaml(self.home / "meta.yaml", {"version": 1, "sources": []})
        write_yaml(self.home / "index.yaml", {"version": 2, "sources": []})
        write_yaml(self.home / "routes.yaml", {"version": 1, "skills": []})
        self.dist = self.home / ".distributed"
        self.py("write_gen(0)(home / '.distributed')")

    def code(self, body):
        return LIB.format(home=str(self.home)) + body

    def run_code(self, body):
        return run_module(SCRIPTS, self.code(body), env=self.env)

    def py(self, body):
        r = self.run_code(body)
        self.assertEqual(r.code, 0, r.err)
        return json.loads(r.out) if r.out.strip() else None

    def spawn(self, body):
        p = subprocess.Popen([sys.executable, "-B", "-c", self.code(body)], env={**self.env, "PYTHONPATH": str(SCRIPTS)},
                             cwd=tempfile.gettempdir(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        def stop():
            if p.poll() is None:
                p.kill()
            p.communicate()
        self.addCleanup(stop)
        return p

    def leftovers(self):
        return sorted(p.name for p in self.home.iterdir() if p.name.startswith(".tmp"))

    def interrupt_swap(self, step):
        """step번째 이름 변경 직전에 프로세스를 끝내 교체가 중단된 상태를 만든다."""
        r = self.run_code(f"""
original, calls = os.rename, []
def rename(src, dst):
    calls.append(src)
    if len(calls) == {step}:
        os._exit(23)
    return original(src, dst)
os.rename = rename
state.swap_dist(home, write_gen(1))
""")
        self.assertEqual(r.code, 23, r.err)


class SwapTest(SwapCase):
    def test_swap_replaces_copy(self):
        self.assertEqual(self.py("state.swap_dist(home, write_gen(1)); print(json.dumps(seen()))"),
                         ["user", 1, ["1"], ["a/b/s1"]])
        self.assertEqual(self.leftovers(), [])

    def test_failed_write_keeps_old_copy(self):
        r = self.run_code("""
def broken(dest):
    dest.mkdir()
    raise OSError("injected")
state.swap_dist(home, broken)
""")
        self.assertIn("injected", r.err)
        self.assertEqual(self.py("print(json.dumps(seen() == whole(0)))"), True)
        self.assertEqual(self.leftovers(), [])

    def test_failed_or_interrupted_rename_restores_old_copy(self):
        for error in ("OSError('injected')", "KeyboardInterrupt()"):
            for step in (1, 2):
                with self.subTest(error=error, step=step):
                    self.assertEqual(self.py(f"""
original, calls = os.rename, []
def rename(src, dst):
    calls.append(src)
    if len(calls) == {step}:
        raise {error}
    return original(src, dst)
os.rename = rename
try:
    state.swap_dist(home, write_gen(1))
except BaseException as e:
    print(json.dumps([type(e).__name__, seen() == whole(0)]))
"""), [error.partition("(")[0], True])
                    self.assertEqual(self.leftovers(), [])

    def test_old_copy_survives_when_restore_also_fails(self):
        r = self.run_code("""
original, calls = os.rename, []
def rename(src, dst):
    calls.append(src)
    if len(calls) > 1:
        raise OSError("injected")
    return original(src, dst)
os.rename = rename
state.swap_dist(home, write_gen(1))
""")
        self.assertIn("injected", r.err)
        self.assertFalse(self.dist.exists())
        self.assertEqual(self.py("print(json.dumps(seen() == whole(0)))"), True)
        self.assertEqual(self.leftovers(), [])

    def test_author_folder_is_not_turned_into_user_mode(self):
        shutil.rmtree(self.dist)
        r = self.run_code("state.swap_dist(home, write_gen(1))")
        self.assertIn("FileNotFoundError", r.err)
        self.assertEqual((self.dist.exists(), self.leftovers()), (False, []))


class RecoveryTest(SwapCase):
    def test_interrupted_swap_is_undone_by_mode_check(self):
        self.interrupt_swap(2)
        self.assertFalse(self.dist.exists())
        self.assertEqual(self.py("print(json.dumps([state.home_mode(home), seen() == whole(0)]))"), ["user", True])
        self.assertEqual(self.leftovers(), [])

    def test_swap_starts_by_undoing_an_interrupted_one(self):
        self.interrupt_swap(2)
        self.assertEqual(self.py("state.swap_dist(home, write_gen(2)); print(json.dumps(seen() == whole(2)))"), True)
        self.assertEqual(self.leftovers(), [])

    def test_interrupted_before_first_rename_keeps_copy(self):
        self.interrupt_swap(1)
        self.assertEqual(self.py("print(json.dumps(seen() == whole(0)))"), True)
        # .distributed/가 있으면 다른 실행이 준비하는 폴더일 수 있으므로 지우지 않는다.
        self.assertEqual(len(self.leftovers()), 1)

    def test_layout_left_by_earlier_version_is_recovered(self):
        """공용 절차를 쓰기 전의 data_home.py가 남긴 구성(.tmp-dist-*/old, new)도 되돌린다."""
        for with_new in (True, False):
            with self.subTest(with_new=with_new):
                stage = self.home / ".tmp-dist-abc123"
                stage.mkdir()
                self.dist.rename(stage / "old")
                if with_new:
                    (stage / "new").mkdir()
                r = self.run_script(DATA_HOME, "status", "--home", self.home, "--json")
                self.assertEqual((r.code, r.json()["mode"], r.json()["dist"]["commit"]), (0, "user", "0"), r.err)
                self.assertEqual(self.leftovers(), [])

    def test_unfinished_swap_is_chosen_over_finished_leftover(self):
        finished = self.home / ".tmp-dist-zzz"
        (finished / "old").mkdir(parents=True)
        self.interrupt_swap(2)
        os.utime(finished, (time.time() + 60, time.time() + 60))
        self.assertEqual(self.py("print(json.dumps(seen() == whole(0)))"), True)
        self.assertEqual(self.leftovers(), [finished.name])

    def test_existing_copy_is_never_overwritten(self):
        self.interrupt_swap(2)
        for make in (lambda: self.dist.mkdir(), lambda: self.dist.write_text("x"), lambda: self.dist.symlink_to("gone")):
            make()
            before = snapshot(self.home)
            self.run_code("state.home_mode(home)")
            self.assertEqual(snapshot(self.home), before)
            self.dist.rmdir() if self.dist.is_dir() else self.dist.unlink()

    def test_no_home_and_unreadable_home_keep_mode(self):
        author = self.tmp / "author"
        author.mkdir()
        cases = [(self.tmp / "none", "author"), (author, "author"), (self.home, "user")]
        for path, expected in cases:
            for perm in (0o555, 0o111):
                with self.subTest(path=path.name, perm=oct(perm)):
                    if path.exists():
                        path.chmod(perm)
                        self.addCleanup(path.chmod, 0o755)
                    self.assertEqual(self.py(f"print(json.dumps(state.home_mode(Path({str(path)!r}))))"), expected)
        self.assertFalse((self.tmp / "none").exists())
        self.home.chmod(0o555)
        self.assertEqual(self.py("print(json.dumps(seen() == whole(0)))"), True)

    def test_unrecoverable_swap_is_still_user_mode(self):
        self.interrupt_swap(2)
        self.home.chmod(0o555)
        self.addCleanup(self.home.chmod, 0o755)
        if os.access(self.home, os.W_OK):
            self.skipTest("현재 사용자가 읽기 전용 폴더에도 쓸 수 있음")
        self.assertEqual(self.py("""
try:
    registry.load_registry(home)
except registry.ListError as e:
    print(json.dumps([state.home_mode(home), e.mode, str(e.path)]))
"""), ["user", "user", str(self.dist)])


class LockTest(SwapCase):
    def test_nested_lock_in_one_process(self):
        self.assertEqual(self.py("""
signal.alarm(10)
with state.locked_home(home) as mode:
    with state.locked_home(home) as again:
        state.read_generated(home, ("index.yaml",))
        state.read_generated(home / ".distributed", ("index.yaml",))
        state.write_generated_pair(home, {n: (home / n).read_text() for n in ("index.yaml", "routes.yaml")})
        state.swap_dist(home, write_gen(1))
        print(json.dumps([mode, again, state.home_mode(home), seen() == whole(1)]))
"""), ["user", "user", "user", True])

    def test_nested_use_keeps_outer_lock(self):
        holder = self.spawn("""
with state.locked_home(home):
    state.home_mode(home)
    print("held", flush=True)
    time.sleep(0.6)
    print(time.monotonic(), flush=True)
""")
        self.assertEqual(holder.stdout.readline(), "held\n")
        got = self.py("state.home_mode(home); print(json.dumps(time.monotonic()))")
        self.assertGreaterEqual(got, float(holder.communicate()[0]))

    def test_lock_is_released_for_child_sync(self):
        """공용 함수는 돌아온 뒤 잠금을 남기지 않으므로 부모가 이어서 sync.py를 하위 프로세스로 실행할 수 있다."""
        self.assertEqual(self.py(f"""
import subprocess
state.home_mode(home); seen(); state.swap_dist(home, write_gen(1))
try:
    state.swap_dist(home, lambda dest: 1 / 0)
except ZeroDivisionError:
    pass
with state.locked_home(home):
    pass
p = subprocess.run(["uv", "run", "--quiet", {str(SYNC)!r}, "--offline", "--home", str(home)], capture_output=True, text=True, timeout=30)
print(json.dumps([p.returncode, p.stderr]))
"""), [0, ""])

    def test_writer_of_new_copy_runs_outside_lock(self):
        """새 사본을 쓰는 함수는 잠금 밖에서 실행되므로 그 안에서 하위 프로세스가 데이터 폴더를 읽을 수 있다."""
        self.assertEqual(self.py(f"""
import subprocess
def write(dest):
    out = subprocess.run([sys.executable, "-B", "-c", "import data_folder_state as state, pathlib, sys; print(state.home_mode(pathlib.Path(sys.argv[1])))", str(home)],
                         capture_output=True, text=True, timeout=10)
    assert out.stdout.strip() == "user", out
    write_gen(1)(dest)
state.swap_dist(home, write)
print(json.dumps(seen() == whole(1)))
"""), True)


class InspectTest(SwapCase):
    INSPECT = """
def show(found):
    return found and [found.state, [str(p) for p in found.paths], found.detail]
with state.locked_home(home, recover=False) as mode:
    print(json.dumps([mode, show(state.pending_index_write(home)), show(state.pending_dist_swap(home))]))
"""

    def inspect(self):
        before = snapshot(self.home)
        found = self.py(self.INSPECT)
        self.assertEqual(snapshot(self.home), before)
        return found

    def test_clean_home(self):
        self.assertEqual(self.inspect(), ["user", None, None])
        shutil.rmtree(self.dist)
        self.assertEqual(self.inspect(), ["author", None, None])

    def test_interrupted_swap(self):
        self.interrupt_swap(2)
        mode, index, swap = self.inspect()
        self.assertEqual((mode, index, swap[0]), ("user", None, "pending"))
        self.assertEqual(swap[1], [str(self.home / self.leftovers()[0])])
        self.assertRegex(swap[2], "[가-힣]")

    def test_finished_swap_leftover_is_not_reported(self):
        (self.home / ".tmp-dist-zzz" / "old").mkdir(parents=True)
        self.assertEqual(self.inspect(), ["user", None, None])

    def test_unfinished_index_write(self):
        for state, target in (("pending", "index.yaml"), ("committed", "marker")):
            with self.subTest(state):
                r = self.run_code(f"""
import shutil
original, unlink = shutil.copyfile, Path.unlink
def copy(src, dst, **kw):
    result = original(src, dst, **kw)
    if {target!r} == Path(dst).name:
        os._exit(23)
    return result
def stop(self, **kw):
    if self.name == state.TRANSACTION_MARKER:
        os._exit(23)
    return unlink(self, **kw)
shutil.copyfile, Path.unlink = copy, stop
state.write_generated_pair(home, {{"index.yaml": "sources: []\\n", "routes.yaml": "skills: []\\n"}})
""")
                self.assertEqual(r.code, 23, r.err)
                _, index, swap = self.inspect()
                self.assertEqual((index[0], swap), (state, None))
                self.assertEqual(sorted(index[1]), [str(self.home / name) for name in self.leftovers()])
                self.py("state.read_generated(home, ('index.yaml',))")
                self.assertEqual(self.leftovers(), [])

    def test_broken_marker(self):
        marker = self.home / ".tmp-sync-transaction"
        for text in ("garbage", "pending\n.tmp-sync-gone\n", "pending\n../x\n"):
            with self.subTest(text):
                marker.write_text(text, encoding="utf-8")
                _, index, _ = self.inspect()
                self.assertEqual(index[:2], ["invalid", [str(marker)]])
                self.assertIn("복구", index[2])

    def test_registry_can_be_read_without_recovery(self):
        self.assertEqual(self.py("""
with state.locked_home(home, recover=False):
    print(json.dumps([r["id"] for _, r in registry.load_registry(home, recover=False).routes]))
"""), ["a/b/s0"])

    def test_recovering_call_inside_inspection_is_an_error(self):
        self.interrupt_swap(2)
        before = snapshot(self.home)
        for call in ("state.home_mode(home)", "registry.load_registry(home)", "state.read_generated(home, ('index.yaml',))",
                     "state.swap_dist(home, write_gen(3))"):
            with self.subTest(call):
                r = self.run_code(f"with state.locked_home(home, recover=False):\n    {call}\n")
                self.assertIn("RuntimeError", r.err)
        self.assertEqual(snapshot(self.home).keys(), before.keys())

    def test_inspection_waits_for_running_swap(self):
        """진행 중인 교체를 중단된 교체로 알리지 않는다."""
        swapper = self.spawn("""
original, calls = os.rename, []
def rename(src, dst):
    original(src, dst)
    calls.append(src)
    if len(calls) == 1:
        print("between", flush=True)
        time.sleep(0.5)
os.rename = rename
state.swap_dist(home, write_gen(1))
""")
        self.assertEqual(swapper.stdout.readline(), "between\n")
        self.assertEqual(self.py(self.INSPECT), ["user", None, None])
        self.assertEqual(swapper.wait(10), 0)


class ConcurrentTest(SwapCase):
    READERS = 8
    READ = """
count, bad = 0, []
print("ready", flush=True)
while not Path({stop!r}).exists():
    if state.home_mode(home) != "user":
        bad.append("author")
    got = seen()
    if got != whole(got[1]):
        bad.append(got)
    with state.locked_home(home) as mode:
        folder = home / ".distributed"
        texts = [yaml.safe_load((folder / n).read_text()) for n in ("source.yaml", "meta.yaml")]
        if mode != "user" or texts[0]["commit"] != str(texts[1]["gen"]):
            bad.append(["by path", mode, texts])
    count += 1
print(json.dumps([count, bad]))
"""

    def readers(self, stop):
        readers = [self.spawn(self.READ.format(stop=str(stop))) for _ in range(self.READERS)]
        for r in readers:
            self.assertEqual(r.stdout.readline(), "ready\n")
        return readers

    def check(self, readers):
        for r in readers:
            out, err = r.communicate(timeout=30)
            self.assertEqual(r.returncode, 0, err)
            count, bad = json.loads(out)
            self.assertGreater(count, 0)
            self.assertEqual(bad, [])

    def test_readers_see_old_or_new_copy(self):
        stop = self.tmp / "stop"
        readers = self.readers(stop)
        swapper = self.spawn("for gen in range(1, 60):\n    state.swap_dist(home, write_gen(gen))\n")
        _, err = swapper.communicate(timeout=60)
        stop.touch()
        self.assertEqual(swapper.returncode, 0, err)
        self.check(readers)
        self.assertEqual(load_yaml(self.dist / "source.yaml")["commit"], "59")
        self.assertEqual(self.leftovers(), [])

    def test_whole_registry_is_read_under_one_lock(self):
        """index와 routes를 읽은 뒤 meta를 읽기 전에 교체를 시작해도 세 파일의 세대가 같다."""
        reader = self.spawn("""
original = registry.read_generated
def slow(*args, **kwargs):
    data = original(*args, **kwargs)
    print("read", flush=True)
    time.sleep(0.3)
    return data
registry.read_generated = slow
print(json.dumps(seen() == whole(0)))
""")
        self.assertEqual(reader.stdout.readline(), "read\n")
        self.py("state.swap_dist(home, write_gen(1))")
        out, err = reader.communicate(timeout=10)
        self.assertEqual(out.splitlines()[-1], "true", err)

    def test_readers_survive_killed_swappers(self):
        stop = self.tmp / "stop"
        readers = self.readers(stop)
        rng = random.Random(7)
        for n in range(6):
            swapper = self.spawn(f"print('go', flush=True)\ngen = {n * 100000 + 1}\n"
                                 "while True:\n    state.swap_dist(home, write_gen(gen)); gen += 1\n")
            self.assertEqual(swapper.stdout.readline(), "go\n")
            time.sleep(rng.uniform(0.01, 0.12))
            swapper.send_signal(signal.SIGKILL)
            swapper.wait(10)
        stop.touch()
        self.check(readers)
        self.assertEqual(self.py("got = seen(); print(json.dumps(got == whole(got[1])))"), True)
        self.assertEqual(sorted(f for f in tree_files(self.dist)), ["index.yaml", "meta.yaml", "routes.yaml", "source.yaml"])
