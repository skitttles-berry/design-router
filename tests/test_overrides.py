"""사용자 설정 overrides.yaml: 읽기와 형식 검사, 끄기와 우선순위의 적용, 작성자 모드에서 읽지 않음."""

import json

from tests.helpers import PLUGIN, SYNC, ScriptTestCase, run_module, write_yaml

LOAD = """
import json
from pathlib import Path
import data_folder_state as state
import registry
home = Path({home!r})
def dump(reg):
    return {{"mode": reg.mode, "overrides": reg.overrides._asdict(), "disabled": sorted(reg.disabled),
            "sources": {{s["id"]: s["priority"] for _, s in reg.sources}},
            "skills": {{k["id"]: k["priority"] for _, s in reg.sources for k in s["skills"]}},
            "see_also": {{k["id"]: k["see_also"] for _, s in reg.sources for k in s["skills"] if "see_also" in k}},
            "routes": {{r["id"]: r.get("priority") for _, r in reg.routes}}}}
full = registry.load_registry(home, include_disabled=True)
print(json.dumps({{"default": dump(registry.load_registry(home)), "full": dump(full), "dropped": dump(registry.drop_disabled(full)),
                  "settings": registry.read_overrides(home, state.home_mode(home))._asdict()}}))
"""
EMPTY = {"disabled_sources": [], "disabled_skills": [], "priority": {}, "usage_log": False, "problem": None, "unknown": []}
ALL = {"Dist/Kit/one": 3, "Dist/Kit/two": 3, "dist/other/one": 0, "own/kit/mine": 1}


def write_list(folder, sources):
    """sources는 {source id: (우선순위, {스킬 이름: 추천하는 스킬 id 목록})}다."""
    write_yaml(folder / "meta.yaml", {"version": 1, "sources": []})
    write_yaml(folder / "index.yaml", {"version": 2, "sources": [
        {"id": sid, "commit": "c", "priority": priority, "skills": [
            {"id": f"{sid}/{name}", "name": name, "path": f"{sid}/{name}", **({"see_also": see} if see else {})}
            for name, see in skills.items()]}
        for sid, (priority, skills) in sources.items()]})
    write_yaml(folder / "routes.yaml", {"version": 1, "skills": [
        {"id": f"{sid}/{name}", "priority": priority}
        for sid, (priority, skills) in sources.items() for name in skills]})


class OverridesTest(ScriptTestCase):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.path = self.home / "overrides.yaml"
        write_list(self.home / ".distributed", {
            "Dist/Kit": (3, {"one": ["Dist/Kit/two"], "two": []}), "dist/other": (0, {"one": []})})
        write_list(self.home, {"own/kit": (1, {"mine": []})})

    def load(self, text=None):
        if text is not None:
            self.path.write_text(text, encoding="utf-8")
        r = run_module(PLUGIN / "scripts", LOAD.format(home=str(self.home)), env=self.env)
        self.assertEqual(r.code, 0, r.err)
        data = json.loads(r.out)
        self.assertEqual(data["default"], data["dropped"])
        self.assertEqual(data["default"]["routes"], data["default"]["skills"])
        self.assertEqual(data["full"]["routes"], data["full"]["skills"])
        self.assertEqual(data["default"]["overrides"], data["full"]["overrides"])
        return data, r.err

    def test_no_file(self):
        data, err = self.load()
        self.assertEqual((data["default"]["overrides"], data["default"]["skills"], err), (EMPTY, ALL, ""))
        self.assertEqual(data["settings"], {"disable": [], "priority": {}, "usage_log": False, "problem": None})
        self.assertEqual(data["default"]["disabled"], [])

    def test_empty_settings(self):
        for text in ("version: 1\n", "version: 1\ndisable:\npriority:\nusage_log:\n",
                     "version: 1\ndisable: []\npriority: {}\nusage_log: false\n"):
            with self.subTest(text):
                data, err = self.load(text)
                self.assertEqual((data["default"]["overrides"], data["default"]["skills"], err), (EMPTY, ALL, ""))

    def test_disable_source_and_skill(self):
        data, err = self.load("version: 1\ndisable:\n- DIST/other\n- dist/kit/TWO\nusage_log: true\n")
        self.assertEqual(err, "")
        self.assertEqual(data["default"]["overrides"], {
            **EMPTY, "disabled_sources": ["DIST/other"], "disabled_skills": ["dist/kit/TWO"], "usage_log": True})
        self.assertEqual(data["default"]["skills"], {"Dist/Kit/one": 3, "own/kit/mine": 1})
        self.assertEqual(data["default"]["see_also"], {"Dist/Kit/one": []})
        self.assertEqual(data["full"]["skills"], ALL)
        self.assertEqual(data["full"]["see_also"], {"Dist/Kit/one": ["Dist/Kit/two"]})
        for key in ("default", "full"):
            self.assertEqual(data[key]["disabled"], ["dist/kit/two", "dist/other/one"])

    def test_disable_local_source(self):
        data, _ = self.load("version: 1\ndisable: [own/kit]\n")
        self.assertNotIn("own/kit/mine", data["default"]["skills"])
        self.assertNotIn("own/kit", data["default"]["sources"])

    def test_priority_skill_wins_over_source(self):
        data, err = self.load("version: 1\npriority:\n  dist/kit/ONE: 9\n  dist/kit: 0\n  own/kit: -2\n")
        self.assertEqual(err, "")
        self.assertEqual(data["default"]["skills"],
                         {"Dist/Kit/one": 9, "Dist/Kit/two": 0, "dist/other/one": 0, "own/kit/mine": -2})
        self.assertEqual(data["default"]["sources"], {"Dist/Kit": 0, "dist/other": 0, "own/kit": -2})
        self.assertEqual(data["default"]["overrides"]["priority"], {"dist/kit/ONE": 9, "dist/kit": 0, "own/kit": -2})

    def test_later_case_variant_wins(self):
        data, _ = self.load("version: 1\ndisable: [own/kit, OWN/kit]\npriority: {dist/kit: 5, dist/other: 1, Dist/KIT: 7}\n")
        self.assertEqual(data["full"]["overrides"]["priority"], {"dist/other": 1, "Dist/KIT": 7})
        self.assertEqual(data["full"]["overrides"]["disabled_sources"], ["own/kit"])
        self.assertEqual(data["full"]["skills"]["Dist/Kit/one"], 7)

    def test_unknown_ids_are_listed_without_warning(self):
        data, err = self.load("version: 1\ndisable: [gone/repo, dist/kit, dist/kit/gone]\npriority: {gone/two: 1, Gone/Repo: 2}\n")
        self.assertEqual(err, "")
        self.assertEqual(data["default"]["overrides"]["unknown"], ["gone/repo", "dist/kit/gone", "gone/two"])
        self.assertEqual(data["default"]["overrides"]["disabled_sources"], ["dist/kit"])
        self.assertEqual(data["default"]["overrides"]["disabled_skills"], ["gone/repo", "dist/kit/gone"])

    def test_format_problem_disables_all_settings_and_warns_once(self):
        ok = "disable: [dist/kit]\npriority: {own/kit: 8}\nusage_log: true\n"
        cases = [
            "", "- a\n", "text\n", ok, "version: 2\n" + ok, "version: true\n" + ok, "version: '1'\n" + ok, "version: 1.0\n" + ok,
            "version: 1\ndisable: dist/kit\n", "version: 1\ndisable: {dist/kit: 1}\n", "version: 1\ndisable: [1]\n",
            "version: 1\ndisable: [dist/kit, null]\n",
            "version: 1\ndisable: [dist/kit]\npriority: [own/kit]\n", "version: 1\npriority: {own/kit: true}\n",
            "version: 1\npriority: {own/kit: '1'}\n", "version: 1\npriority: {own/kit: 1.5}\n", "version: 1\npriority: {1: 1}\n",
            "version: 1\ndisable: [dist/kit]\nusage_log: 'yes'\n", "version: 1\nusage_log: 1\n",
            "version: 1\ndisable: [\n", "version: 1\nnote: 2024-13-45\n",
            # PyYAML이 YAMLError가 아닌 예외를 내는 입력
            "version: 1\nusage_log: !!bool maybe\n", "version: !!int ''\n", "version: 1\nnote: !!timestamp x\n",
            "version: 1\nnote: " + "[" * 3000 + "\n",
        ]
        for text in cases:
            with self.subTest(text):
                data, err = self.load(text)
                problem = data["settings"]["problem"]
                self.assertRegex(problem, "[가-힣]")
                self.assertEqual(err, f"warn: overrides.yaml 을 적용하지 않음 ({self.path}): {problem}\n")
                self.assertEqual(data["settings"], {"disable": [], "priority": {}, "usage_log": False, "problem": problem})
                self.assertEqual(data["default"]["overrides"], {**EMPTY, "problem": problem})
                self.assertEqual(data["default"]["skills"], ALL)

    def test_yaml_error_does_not_echo_secrets(self):
        secret = "unit-overrides-yaml-secret"
        for text in (f'version: 1\nnote: "https://x/?token={secret}', f"version: !!int '?token={secret}'\n"):
            with self.subTest(text=text):
                data, err = self.load(text)
                self.assertNotIn(secret, err + json.dumps(data))
                self.assertIn("YAML 로 해석할 수 없음", data["settings"]["problem"])

    def test_unreadable_file(self):
        def not_utf8():
            self.path.write_bytes(b"version: 1\n# \xff\n")
        for make in (self.path.mkdir, not_utf8, lambda: self.path.symlink_to("gone")):
            make()
            data, err = self.load()
            self.assertEqual(err, f"warn: overrides.yaml 을 적용하지 않음 ({self.path}): {data['settings']['problem']}\n")
            self.assertEqual(data["default"]["skills"], ALL)
            self.path.rmdir() if self.path.is_dir() else self.path.unlink()

    def test_author_mode_never_opens_file(self):
        home = self.tmp / "author"
        write_list(home, {"a/b": (2, {"x": []})})
        (home / "overrides.yaml").write_text("version: 1\ndisable: [a/b]\nusage_log: true\n", encoding="utf-8")
        code = """
import sys
def hook(event, args):
    assert not (event == "open" and "overrides.yaml" in str(args[0])), args
sys.addaudithook(hook)
"""
        r = run_module(PLUGIN / "scripts", code + LOAD.format(home=str(home)), env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        data = json.loads(r.out)
        self.assertEqual((data["default"]["mode"], data["default"]["skills"]), ("author", {"a/b/x": 2}))
        self.assertEqual((data["default"]["overrides"], data["settings"]["usage_log"]), (EMPTY, False))

    def test_sync_ignores_file(self):
        outputs = []
        for text in (None, "version: 1\ndisable: [own/kit]\n", "- broken\n"):
            if text:
                self.path.write_text(text, encoding="utf-8")
            r = self.run_script(SYNC, "--offline", "--home", self.home)
            outputs.append((r.code, r.out, r.err, [(self.home / n).read_bytes() for n in ("index.yaml", "routes.yaml")]))
        self.assertEqual(outputs[0][0], 0, outputs[0][2])
        self.assertEqual(outputs, outputs[:1] * 3)

    def test_resolve_without_registry(self):
        """목록 일부를 읽지 못해도 현황을 내는 registry_status.py가 쓴다."""
        r = run_module(PLUGIN / "scripts", """
import json
from overrides import parse_overrides, resolve_overrides
settings = parse_overrides("version: 1\\ndisable: [A/b, a/b/x, c/d]\\npriority: {a/B/X: 1}\\n")
print(json.dumps(resolve_overrides(settings, ["a/b"], ["a/b/x"])._asdict()))
""", env=self.env)
        self.assertEqual(json.loads(r.out), {**EMPTY, "disabled_sources": ["A/b"], "disabled_skills": ["a/b/x", "c/d"],
                                             "priority": {"a/B/X": 1}, "unknown": ["c/d"]}, r.err)
