"""data_home.py: 실패 안내의 실행 환경 문서 경로, 형식 version이 다를 때의 확인 시각 기록."""

from datetime import datetime, timedelta, timezone

import yaml

from tests.helpers import PLUGIN, commit_files, load_yaml, write_yaml
from tests.test_data_home import LIST_FILES, TIME_RE, DataHomeCase

ENV_DOC = PLUGIN / "docs" / "environment.md"
HINT = f"실행 환경 문제이면 {ENV_DOC} 를 참고하십시오."
OLD_HINT = "Codex에서 실행하는 경우"
REFRESH_HINT = "managing-design-skills의 최신화"


class EnvHintTest(DataHomeCase):
    def test_doc_exists(self):
        self.assertTrue(ENV_DOC.is_file())

    def test_exit_4_points_to_doc(self):
        env = dict(self.env, DESIGN_ROUTER_DIST=str(self.tmp / "no-such-dist"))
        r = self.run_script(PLUGIN / "scripts" / "data_home.py", "setup", "--home", self.tmp / "new", env=env)
        self.assertEqual(r.code, 4)
        self.assertIn(HINT, r.err)
        self.assertNotIn(OLD_HINT, r.err)

    def test_network_skip_points_to_doc(self):
        meta_path = self.home / ".distributed" / "meta.yaml"
        meta = load_yaml(meta_path)
        meta["sources"][0]["url"] = str(self.tmp / "no-such-upstream")
        write_yaml(meta_path, meta)
        r = self.dh("ensure", "acme/kit/foo")
        self.assertEqual(r.code, 1, r.err)
        self.assertEqual(r.json()["skipped"], [{"id": "acme/kit/foo", "reason": "network"}])
        self.assertIn(HINT, r.err)
        self.assertNotIn(OLD_HINT, r.err)


class WrongVersionCheckTest(DataHomeCase):
    def files(self):
        names = [f".distributed/{n}" for n in (*LIST_FILES, "source.yaml")] + list(LIST_FILES)
        return {n: (self.home / n).read_bytes() for n in names}

    def test_records_checked_at_only(self):
        d = self.own_dist()
        index = yaml.safe_load(d.show(d.head(), "index.yaml"))
        index["version"] = 99
        commit_files(d.path, {"repo/index.yaml": yaml.safe_dump(index, sort_keys=False)}, self.env)
        before, log = self.files(), self.git("log", "--format=%H")
        start = datetime.now(timezone.utc).replace(microsecond=0)

        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 5, r.err)
        self.assertIn("형식 version을 읽을 수 없습니다", r.err)
        self.assertIn(REFRESH_HINT, r.err)
        checked = (self.home / ".distributed" / "checked_at").read_text(encoding="utf-8").strip()
        self.assertRegex(checked, TIME_RE)
        at = datetime.strptime(checked, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        self.assertTrue(start <= at <= datetime.now(timezone.utc) + timedelta(seconds=1))
        self.assertEqual(self.files(), before)
        self.assertEqual(self.git("log", "--format=%H"), log)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".tmp")], [])

        # 원격을 없애도 --if-stale은 24시간 안이라 확인하지 않고 0으로 끝난다.
        gone = d.path.with_name("dist-gone")
        d.path.rename(gone)
        r = self.dh("refresh-dist", "--if-stale")
        self.assertEqual(r.code, 0, r.err)
        self.assertIs(r.json()["checked"], False)
        self.assertEqual(self.files(), before)

        gone.rename(d.path)
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 5, r.err)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.git("log", "--format=%H"), log)

    def test_missing_list_file_records_checked_at(self):
        d = self.own_dist()
        commit_files(d.path, {"repo/routes.yaml": None}, self.env)
        before = self.files()
        r = self.dh("refresh-dist")
        self.assertEqual(r.code, 5, r.err)
        self.assertIn(REFRESH_HINT, r.err)
        self.assertRegex((self.home / ".distributed" / "checked_at").read_text(encoding="utf-8").strip(), TIME_RE)
        self.assertEqual(self.files(), before)
