"""플러그인 구성: 공용 모듈을 쓰는 스크립트를 실행해도 플러그인 폴더에 __pycache__가 생기지 않는다."""

from tests.helpers import (
    DATA_HOME, FIND_SKILLS, INSPECT_CLONE, PLUGIN, REGISTRY_STATUS, SYNC, ScriptTestCase, make_env, make_home, skill_md,
)

SID = "acme/repo"
META = {"version": 1, "category_groups": {"ui": ["ui"]},
        "sources": [{"id": SID, "url": "u", "include": ["skills/*/SKILL.md"], "category": "ui"}]}


class NoBytecodeTest(ScriptTestCase):
    def setUp(self):
        super().setUp()
        # helpers의 기본 환경은 PYTHONDONTWRITEBYTECODE를 켜므로 빼야 스크립트 자체의 설정을 확인할 수 있다.
        self.env = {k: v for k, v in make_env(self.tmp).items() if k != "PYTHONDONTWRITEBYTECODE"}
        self.home = self.tmp / "home"
        make_home(self.home, META, {SID: {"skills/a/SKILL.md": skill_md("a", "A.")}}, self.env)

    def assertNoPycache(self):
        self.assertEqual(sorted(str(p) for p in PLUGIN.rglob("__pycache__")), [])

    def test_five_scripts_leave_no_pycache(self):
        calls = [
            (SYNC, "--offline", "--home", self.home),
            (DATA_HOME, "status", "--home", self.home, "--json"),
            (FIND_SKILLS, "groups", "--home", self.home, "--json"),
            (REGISTRY_STATUS, "--home", self.home, "--json"),
            (INSPECT_CLONE, SID, "--home", self.home, "--json"),
        ]
        for script, *args in calls:
            r = self.run_script(script, *args)
            self.assertEqual(r.code, 0, f"{script.name}: {r.err}")
        self.assertNoPycache()

    def test_skill_script_through_symlinked_plugin(self):
        self.assertEqual(self.run_script(SYNC, "--offline", "--home", self.home).code, 0)
        link = self.tmp / "linked-plugin"
        link.symlink_to(PLUGIN, target_is_directory=True)
        for script, *args in [
            (FIND_SKILLS, "groups", "--home", self.home, "--json"),
            (REGISTRY_STATUS, "--home", self.home, "--json"),
            (INSPECT_CLONE, SID, "--home", self.home, "--json"),
        ]:
            r = self.run_script(link / script.relative_to(PLUGIN), *args)
            self.assertEqual(r.code, 0, f"{script.name}: {r.err}")
        self.assertNoPycache()
