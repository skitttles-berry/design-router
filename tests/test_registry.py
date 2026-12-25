"""registry.load_registry: 모드별로 합친 등록 목록, 배포 사본 우선, 대소문자 무시 중복 제거, 잘못된 id 제외, 읽기 실패."""

import json

from tests.helpers import PLUGIN, ScriptTestCase, load_yaml, run_module, write_yaml

LOAD = """
import json, sys
from pathlib import Path
from registry import ListError, load_registry
try:
    reg = load_registry(Path(sys.argv[1]) if len(sys.argv) > 1 else Path({home!r}))
except ListError as e:
    print(json.dumps({{"error": str(e), "path": str(e.path), "mode": e.mode}}))
else:
    print(json.dumps({{"mode": reg.mode, "meta": reg.meta,
                      "sources": [[r, s["id"]] for r, s in reg.sources],
                      "routes": [[r, s["id"]] for r, s in reg.routes]}}))
"""


def write_list(folder, meta, sources):
    """sources는 {source id: [스킬 id]}다. index.yaml과 routes.yaml을 그 내용으로 쓴다."""
    write_yaml(folder / "meta.yaml", meta)
    write_yaml(folder / "index.yaml", {"version": 2, "sources": [
        {"id": sid, "commit": "c", "skills": [{"id": k, "path": k} for k in skills]} for sid, skills in sources.items()]})
    write_yaml(folder / "routes.yaml", {"version": 1, "skills": [
        {"id": k} for skills in sources.values() for k in skills]})


class LoadRegistryTest(ScriptTestCase):
    def load(self, home):
        r = run_module(PLUGIN / "scripts", LOAD.format(home=str(home)), env=self.env)
        self.assertEqual(r.code, 0, r.err)
        self.err = r.err
        self.assertFalse(list(PLUGIN.rglob("__pycache__")))
        return json.loads(r.out)

    def test_author_mode_reads_home(self):
        home = self.tmp / "home"
        write_list(home, {"version": 1, "category_groups": {"ui": ["web"]}}, {"a/b": ["a/b/x"]})
        reg = self.load(home)
        self.assertEqual(reg["mode"], "author")
        self.assertEqual(reg["meta"]["category_groups"], {"ui": ["web"]})
        self.assertEqual(reg["sources"], [["distributed", "a/b"]])
        self.assertEqual(reg["routes"], [["distributed", "a/b/x"]])

    def test_user_mode_distributed_wins_case_insensitive(self):
        home = self.tmp / "home"
        write_list(home / ".distributed", {"version": 1, "category_groups": {"ui": []}},
                   {"D/Src": ["D/Src/x"], "e/f": ["e/f/y"]})
        write_list(home, {"version": 1, "category_groups": {}},
                   {"d/src": ["d/src/x", "d/src/only-local"], "l/own": ["l/own/z"]})
        reg = self.load(home)
        self.assertEqual(reg["mode"], "user")
        self.assertEqual(reg["meta"]["category_groups"], {"ui": []})
        self.assertEqual(reg["sources"], [["distributed", "D/Src"], ["distributed", "e/f"], ["local", "l/own"]])
        self.assertEqual(reg["routes"], [["distributed", "D/Src/x"], ["distributed", "e/f/y"], ["local", "l/own/z"]])

    def test_duplicate_source_within_one_list_keeps_first(self):
        home = self.tmp / "home"
        write_list(home, {"version": 1}, {"a/b": ["a/b/x"]})
        index = home / "index.yaml"
        write_yaml(index, {"version": 2, "sources": [{"id": "a/b", "skills": []}, {"id": "A/B", "skills": []}]})
        reg = self.load(home)
        self.assertEqual(reg["sources"], [["distributed", "a/b"]])
        self.assertEqual(reg["routes"], [])

    def test_unreadable_list_reports_path_and_mode(self):
        home = self.tmp / "home"
        write_list(home / ".distributed", {"version": 1}, {})
        write_list(home, {"version": 1}, {})
        (home / "routes.yaml").write_text("- not a mapping\n", encoding="utf-8")
        reg = self.load(home)
        self.assertEqual(reg["path"], str(home / "routes.yaml"))
        self.assertEqual(reg["mode"], "user")
        self.assertIn("최상위가 매핑이 아님", reg["error"])
        secret = "unit-registry-yaml-secret"
        (home / "routes.yaml").write_text(f"a: !!int '?token={secret}'\n", encoding="utf-8")
        reg = self.load(home)
        self.assertEqual((reg["path"], reg["mode"]), (str(home / "routes.yaml"), "user"))
        self.assertNotIn(secret, reg["error"])

    def test_malformed_source_id_is_dropped_with_warning(self):
        home = self.tmp / "home"
        write_list(home / ".distributed", {"version": 1}, {"../evil": ["a/b/x"], "a/b": ["a/b/x", "a/b/y"]})
        write_list(home, {"version": 1}, {"a/..": ["a/../z"], "l/own": ["l/own/z"]})
        index = load_yaml(home / "index.yaml")
        secret = "unit-registry-id-secret"
        index["sources"] += [{"id": 5, "skills": []}, {"id": "a/b\nwarn: x", "skills": []}, {"skills": []},
                              {"id": f"https://user:{secret}@example.invalid/repo.git", "skills": []}]
        write_yaml(home / "index.yaml", index)
        reg = self.load(home)
        self.assertEqual(reg["sources"], [["distributed", "a/b"], ["local", "l/own"]])
        self.assertEqual(reg["routes"], [["distributed", "a/b/x"], ["distributed", "a/b/y"], ["local", "l/own/z"]])
        self.assertNotIn(secret, self.err)
        dist, local = home / ".distributed" / "index.yaml", home / "index.yaml"
        self.assertEqual(self.err.splitlines(), [
            f"warn: {dist}: sources 1번째 항목의 id 형식이 잘못되어 제외",
            f"warn: {local}: sources 1번째 항목의 id 형식이 잘못되어 제외",
            f"warn: {local}: sources 3번째 항목의 id 형식이 잘못되어 제외",
            f"warn: {local}: sources 4번째 항목의 id 형식이 잘못되어 제외",
            f"warn: {local}: sources 5번째 항목의 id 형식이 잘못되어 제외",
            f"warn: {local}: sources 6번째 항목의 id 형식이 잘못되어 제외",
        ])

    def test_missing_folder_reports_path_as_author_mode(self):
        home = self.tmp / "none"
        reg = self.load(home)
        self.assertEqual((reg["path"], reg["mode"]), (str(home), "author"))
