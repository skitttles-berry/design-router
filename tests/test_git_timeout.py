"""common.git의 시간 제한: 초과하면 git과 그 자식까지 끝내고 GitTimeout을 낸다. 제한이 없으면 지금과 같다."""

import json
import os
import signal
import subprocess
import sys
import time

from tests.helpers import PLUGIN, ScriptTestCase, run_module

SCRIPTS = PLUGIN / "scripts"
# 원격 전송 프로세스처럼 stdout을 물려받은 자식을 남기고 기다리는 git이다.
SLOW_GIT = """#!/bin/sh
{trap}
sleep 60 &
echo "$$ $!" > "{pids}.tmp" && mv "{pids}.tmp" "{pids}"
wait
"""
# 부하가 있는 기기에서도 자식까지 실행된 뒤 제한 시간을 재도록 한다.
WAIT_STARTED = """
original = subprocess.Popen.communicate
def communicate(self, *args, **kwargs):
    deadline = time.monotonic() + 20
    while not os.path.exists({pids!r}) and time.monotonic() < deadline:
        time.sleep(0.01)
    return original(self, *args, **kwargs)
subprocess.Popen.communicate = communicate
"""


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class GitTimeoutTest(ScriptTestCase):
    def fake_git(self, text):
        folder = self.tmp / "bin"
        folder.mkdir(exist_ok=True)
        (folder / "git").write_text(text, encoding="utf-8")
        (folder / "git").chmod(0o755)
        self.env["PATH"] = f"{folder}{os.pathsep}{self.env['PATH']}"

    def slow_git(self, trap=""):
        pids = self.tmp / "pids"
        pids.unlink(missing_ok=True)
        self.fake_git(SLOW_GIT.format(trap=trap, pids=pids))
        return pids

    def assert_ended(self, pids):
        for pid in map(int, pids.read_text(encoding="utf-8").split()):
            deadline = time.monotonic() + 3
            while alive(pid) and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertFalse(alive(pid), f"git 프로세스 {pid} 이 남아 있음")

    def py(self, code):
        r = run_module(SCRIPTS, "import json, os, subprocess, time\nimport common\n" + code, env=self.env)
        self.assertEqual(r.code, 0, r.err)
        return json.loads(r.out)

    def test_timeout_ends_git_and_its_children(self):
        for trap in ("", "trap '' TERM"):  # 자식은 무시하도록 설정한 신호를 물려받는다.
            with self.subTest(trap):
                pids = self.slow_git(trap)
                name, cmd, message, shown, seconds = self.py(WAIT_STARTED.format(pids=str(pids)) + """
common.GIT_STOP_GRACE = 0.3
start = time.monotonic()
try:
    common.git("fetch", "-q", "origin", timeout=0.2)
except subprocess.CalledProcessError as e:
    print(json.dumps([type(e).__name__, e.cmd, str(e), common.git_error(e), time.monotonic() - start]))
""")
                self.assertEqual((name, cmd), ("GitTimeout", ["git", "fetch", "-q", "origin"]))
                self.assertEqual(message, "시간 초과: git fetch 가 0.2초 안에 끝나지 않아 중단함")
                self.assertEqual(shown, message)
                self.assertLess(seconds, 5)
                self.assert_ended(pids)

    def test_git_ok_is_false_on_timeout(self):
        pids = self.slow_git()
        self.assertIs(self.py(WAIT_STARTED.format(pids=str(pids)) + "print(json.dumps(common.git_ok('ls-remote', 'x', timeout=0.2)))"), False)
        self.assert_ended(pids)

    def test_timeout_name_skips_global_git_options(self):
        message = self.py("""
error = common.GitTimeout(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                           "--git-dir=.git", "--work-tree=/tmp/clone", "checkout"], 1.5)
print(json.dumps(str(error)))
""")
        self.assertEqual(message, "시간 초과: git checkout 가 1.5초 안에 끝나지 않아 중단함")

    def test_results_within_limit_match_unlimited_call(self):
        code = """
out = []
for limit in (None, 30):
    out.append([common.git("--version", timeout=limit), common.git_ok("--version", timeout=limit)])
    try:
        common.git("rev-parse", "HEAD", cwd="/", timeout=limit)
    except subprocess.CalledProcessError as e:
        out[-1] += [type(e).__name__, e.returncode, common.git_error(e), common.git_ok("rev-parse", "HEAD", cwd="/", timeout=limit)]
    try:
        common.git("status", cwd="/no/such/folder", timeout=limit)
    except OSError as e:
        out[-1].append(type(e).__name__)
print(json.dumps(out))
"""
        unlimited, limited = self.py(code)
        self.assertEqual(unlimited, limited)
        self.assertEqual((unlimited[2], unlimited[-1]), ("CalledProcessError", "FileNotFoundError"))

    def test_interrupt_ends_git(self):
        pids = self.slow_git()
        p = subprocess.Popen(
            [sys.executable, "-B", "-c", "import common; common.git('fetch', timeout=60)"],
            env={**self.env, "PYTHONPATH": str(SCRIPTS)}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (p.kill() if p.poll() is None else None, p.communicate()))
        deadline = time.monotonic() + 10
        while not pids.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        p.send_signal(signal.SIGINT)
        _, err = p.communicate(timeout=10)
        self.assertIn("KeyboardInterrupt", err)
        self.assert_ended(pids)

    def test_without_limit_git_stays_in_callers_process_group(self):
        """제한을 두지 않는 sync.py의 git은 터미널의 Ctrl-C를 지금처럼 직접 받는다."""
        self.fake_git("#!/bin/sh\nps -o pgid= -p $$\n")
        self.assertIs(self.py("import os; print(json.dumps(int(common.git('fetch')) == os.getpgrp()))"), True)

    def test_default_limits(self):
        self.assertEqual(
            self.py("print(json.dumps([common.REMOTE_CHECK_TIMEOUT, common.LIST_FETCH_TIMEOUT, common.CLONE_FETCH_TIMEOUT]))"),
            [30, 120, 300])
