"""meta_rules: source id 규칙과 meta.yaml 전체 검증. 문서 순서에서 처음 찾은 문제 하나를 정해진 문구로 돌려준다."""

import json

import yaml

from tests.helpers import PLUGIN, ScriptTestCase, run_module

PATH = "/data/meta.yaml"
CHECK = """
import json
from pathlib import Path
import yaml
from meta_rules import meta_problem
print(json.dumps([meta_problem(yaml.safe_load(text), Path({path!r})) for text in json.loads({docs!r})]))
"""


def source(sid="a/b", **fields):
    return {"id": sid, "url": "https://example.invalid/a/b.git", "include": ["skills/*/SKILL.md"], **fields}


class MetaProblemTest(ScriptTestCase):
    def problems(self, metas):
        docs = [m if isinstance(m, str) else yaml.safe_dump(m, sort_keys=False, allow_unicode=True) for m in metas]
        r = run_module(PLUGIN / "scripts", CHECK.format(path=PATH, docs=json.dumps(docs)), env=self.env)
        self.assertEqual(r.code, 0, r.err)
        return json.loads(r.out)

    def test_valid_documents(self):
        metas = [
            {"version": 1, "sources": []},
            {"version": 1},
            {"sources": None, "category_groups": None},
            # sources의 빈 값은 종류와 관계없이 빈 목록이다.
            {"sources": {}}, {"sources": ""}, {"sources": 0}, {"sources": False},
            {"category_groups": {"ui": ["web", "app"]}, "sources": [
                source("Own-er/re_po.x-1", branch="main", exclude=[], category="web", priority=-3),
                source("a/aliases", search_aliases={"skills/example/SKILL.md": ["offline", "shareable"]}),
                source("a/...", category_from_path=0, priority=0, exclude=["skills/x/SKILL.md"]),
            ]},
            # 선택 필드의 null은 없는 것과 같다.
            {"sources": [source(branch=None, exclude=None, category=None, category_from_path=None, priority=None)]},
            # ..로 시작하거나 끝나는 이름은 상위 폴더 구간이 아니다.
            {"sources": [source(include=["..skills/x../SKILL.md"])]},
        ]
        self.assertEqual(self.problems(metas), [None] * len(metas))

    def test_rejects_credentials_in_source_urls(self):
        urls = (
            "https://user:unit-secret@example.invalid/repo.git",
            "https://token@example.invalid/repo.git",
            "ssh://git:unit-secret@example.invalid/repo.git",
            "https://example.invalid/repo.git?access_token=unit-secret",
            "https://example.invalid/repo.git#unit-secret",
            "https://[::1/repo.git?access_token=unit-secret",
            "github.com/o/r?access_token=unit-secret",
            "github.com/o/r#unit-secret",
            "git:unit-secret@example.invalid/repo.git",
            "user:unit-secret@example.invalid:repo.git",
            "http://user:unit-linebreak-secret\n@127.0.0.1:1/repo.git",
            "git\n:unit-secret@example.invalid/repo.git",
            "git@example.invalid:repo.git?token=unit-secret",
        )
        problems = self.problems([{"sources": [source(url=url)]} for url in urls])
        for problem in problems:
            self.assertIn("URL에 사용자 이름", problem)
            self.assertNotIn("unit-secret", problem)
        self.assertEqual(self.problems([{"sources": [source(url="ssh://git@example.invalid/repo.git")]}]), [None])

    def test_invalid_source_id_error_does_not_echo_value(self):
        secret = "unit-meta-id-secret"
        problems = self.problems([
            {"sources": [source(f"https://user:{secret}@example.invalid/repo.git")]},
            {"sources": [source(include=[f"https://user:{secret}@example.invalid/../SKILL.md"])]},
            {"category_groups": {f"https://user:{secret}@example.invalid": []}},
        ])
        self.assertIn("<owner>/<repo>", problems[0])
        for problem in problems:
            self.assertNotIn(secret, problem)

    def test_each_field_reports_position_and_name(self):
        bad = {
            "id": ["../x", "a/..", "a/.", "a", "a/b/c", "/a/b", "a b/c", "a_b/c", "a/b\n", "a/", 5, ["a/b"]],
            "url": ["", "  ", 5, ["u"]],
            "branch": ["", 1.0, True, ["main"]],
            "include": [[], "skills/*/SKILL.md", [""], [5], ["/abs/SKILL.md"], ["../x/SKILL.md"], ["a/../b"], ["ok", "a/.."]],
            "exclude": ["skills/x/SKILL.md", [""], [None], ["/abs"], ["x/../y"], {"a": 1}],
            "category": [5, ["ui"], True],
            "category_from_path": [-1, True, "1", 1.0, [1]],
            "priority": [True, False, "5", 1.5, [1]],
            "search_aliases": ["skills/example/SKILL.md", [], {"/skills/example/SKILL.md": ["x"]},
                               {"skills//example/SKILL.md": ["x"]}, {"skills/../example/SKILL.md": ["x"]},
                               {"skills/example/README.md": ["x"]}, {"skills/example/SKILL.md": "offline"},
                               {"skills/example/SKILL.md": []}, {"skills/example/SKILL.md": ["", 5]}],
        }
        cases = [(field, value) for field, values in bad.items() for value in values]
        found = self.problems([{"sources": [source("ok/first"), source(**{field: value}) if field != "id" else source(value)]}
                               for field, value in cases])
        for (field, value), problem in zip(cases, found):
            with self.subTest(field=field, value=value):
                prefix = f"meta.yaml 의 sources 2번째 항목의 {field} 형식이 잘못됨 ({PATH}): "
                self.assertIsNotNone(problem)
                self.assertTrue(problem.startswith(prefix), problem)
                self.assertRegex(problem[len(prefix):], "[가-힣]")
                self.assertNotIn("\n", problem)

    def test_missing_required_field_keeps_existing_message(self):
        metas = []
        for field in ("id", "url", "include"):
            absent = source("c/d")
            del absent[field]
            metas += [{"sources": [source(), absent]}, {"sources": [source(), {**absent, field: None}]}]
        expected = [f"meta.yaml 의 sources 2번째 항목에 필수 필드 {f} 없음 ({PATH})"
                    for f in ("id", "url", "include") for _ in range(2)]
        self.assertEqual(self.problems(metas), expected)

    def test_shape_messages_match_sync(self):
        self.assertEqual(self.problems(["", "- a\n", "sources: x\n", "sources: [x]\n"]), [
            f"meta.yaml 의 최상위가 매핑이 아님 ({PATH})", f"meta.yaml 의 최상위가 매핑이 아님 ({PATH})",
            f"meta.yaml 의 sources 가 목록이 아님 ({PATH})", f"meta.yaml 의 sources 1번째 항목이 매핑이 아님 ({PATH})",
        ])

    def test_duplicate_id_ignores_case(self):
        self.assertEqual(
            self.problems([{"sources": [source("Own/Kit"), source("x/y"), source("own/kit")]}]),
            [f"meta.yaml 의 sources 1번째와 3번째 항목의 id 가 같음 ({PATH}): own/kit"])

    def test_category_groups(self):
        bad = ["category_groups: [a]\n", "category_groups: x\n", "category_groups: {ui: }\n", "category_groups: {ui: []}\n",
               "category_groups: {ui: web}\n", "category_groups: {ui: [1]}\n", "category_groups: {1: [web]}\n"]
        for text, problem in zip(bad, self.problems(bad)):
            with self.subTest(text):
                self.assertTrue((problem or "").startswith(f"meta.yaml 의 category_groups 형식이 잘못됨 ({PATH}): "), problem)

    def test_first_problem_in_document_order_wins(self):
        missing = source("c/d")
        del missing["url"]
        found = self.problems([
            {"sources": [source(priority="1"), missing]},
            {"sources": [missing, source(priority="1")]},
            {"category_groups": [], "sources": [source(priority="1")]},
            {"sources": [source(priority="1")], "category_groups": []},
            {"sources": [source(category=1, branch="")]},
        ])
        for problem, part in zip(found, ("1번째 항목의 priority", "1번째 항목에 필수 필드 url", "category_groups 형식",
                                         "1번째 항목의 priority", "1번째 항목의 category ")):
            self.assertIn(part, problem)
