"""common의 작은 규칙: BOM으로 시작하는 frontmatter, 쓸 수 있는 스킬 이름, 저장소 주소 비교."""

import json

from tests.helpers import PLUGIN, ScriptTestCase, run_module


class CommonRulesTest(ScriptTestCase):
    def call(self, function, args):
        code = (f"import json\nfrom common import {function}\n"
                f"print(json.dumps([{function}(*a) for a in json.loads({json.dumps(args)!r})]))")
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual(r.code, 0, r.err)
        return json.loads(r.out)

    def test_frontmatter_with_bom(self):
        text = "---\nname: foo\ndescription: Foo.\n---\nbody\n"
        broken = "---\nname: foo\ndescription: a: b: c\n---\n"
        self.assertEqual(self.call("parse_frontmatter", [["\ufeff" + text], [text], ["\ufeff" + broken], ["\ufeffbody"]]), [
            {"name": "foo", "description": "Foo."}, {"name": "foo", "description": "Foo."},
            {"name": "foo", "description": "a: b: c"}, {}])

    def test_frontmatter_with_unloadable_value(self):
        """PyYAML이 YAMLError가 아닌 예외를 내는 값이 있어도 나머지 필드를 읽는다."""
        for value in ("2026-13-45", "!!bool maybe", "!!int ''", "!!timestamp foo"):
            with self.subTest(value):
                found, = self.call("parse_frontmatter", [[f"---\nname: foo\ndate: {value}\n---\n"]])
                self.assertEqual((found["name"], sorted(found)), ("foo", ["date", "name"]))

    def test_unparsable_yaml_is_a_value_or_yaml_error(self):
        texts = ["a: [", "a: 2026-13-45", "a: !!bool x", "a: !!int ''", "a: !!timestamp foo", "[" * 5000]
        code = f"""
import yaml
from common import parse_yaml
for text in {texts!r}:
    try:
        print("loaded", parse_yaml(text))
    except (ValueError, yaml.YAMLError):
        pass
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.out), (0, ""), r.err)

    def test_usable_names(self):
        good = ["foo", "Foo Bar", "ui.kit", "...", "한국어", "a:b"]
        bad = ["", ".", "..", "a/b", "/a", "a\\b", " a", "a ", "a\n", "a\tb", "a\x00b", "a\x7fb", "a\x85b", "\u3000a"]
        self.assertEqual(self.call("is_usable_name", [[n] for n in good]), [True] * len(good))
        self.assertEqual(self.call("is_usable_name", [[n] for n in bad]), [False] * len(bad))

    def test_same_address(self):
        url = "https://github.com/a/b"
        same = [[url, url + ".git"], [url + "/", url], [url + ".git/", url], ["/tmp/x/", "/tmp/x"]]
        other = [[url, "https://github.com/A/b"], [url, "git@github.com:a/b.git"], [url, "http://github.com/a/b"],
                 [url, url + "?x"], [url, " " + url], [url, url + "git"]]
        self.assertEqual(self.call("same_address", same), [True] * len(same))
        self.assertEqual(self.call("same_address", other), [False] * len(other))

    def test_safe_path_rejects_symlink_components(self):
        root = self.tmp / "root"
        root.mkdir()
        valid = root / "owner" / "repo"
        valid.mkdir(parents=True)
        outside = self.tmp / "outside"
        outside.mkdir()
        direct = root / "owner" / "direct"
        direct.symlink_to(valid, target_is_directory=True)
        parent = root / "linked"
        parent.symlink_to(outside, target_is_directory=True)
        code = f"""
import json
from pathlib import Path
from common import is_safe_path
root = Path({str(root)!r})
paths = [{str(valid)!r}, {str(outside)!r}, {str(direct)!r}, {str(parent / "repo")!r}]
print(json.dumps([is_safe_path(Path(path), root) for path in paths]))
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual(json.loads(r.out), [True, False, False, False])

    def test_open_regular_nofollow_rejects_leaf_and_parent_links(self):
        root = self.tmp / "root"
        root.mkdir()
        outside = self.tmp / "outside"
        outside.mkdir()
        leaf = root / "leaf"
        leaf.symlink_to(outside / "leaf")
        linked = self.tmp / "linked"
        linked.symlink_to(outside, target_is_directory=True)
        code = f"""
import json, os
from pathlib import Path
from common import open_regular_nofollow
def blocked(folder, name):
    try:
        fd = open_regular_nofollow(Path(folder), name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NONBLOCK)
    except OSError:
        return True
    os.close(fd)
    return False
print(json.dumps([blocked({str(root)!r}, "leaf"), blocked({str(linked)!r}, "new")] ))
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual(json.loads(r.out), [True, True])
        self.assertFalse((outside / "leaf").exists())
        self.assertFalse((outside / "new").exists())
        self.assertTrue(leaf.is_symlink())
        self.assertTrue(linked.is_symlink())

    def test_safe_clone_rejects_git_metadata_symlinks(self):
        code = """
import json
import tempfile
from pathlib import Path
from common import is_safe_clone_path
with tempfile.TemporaryDirectory() as temp:
    root, outside = Path(temp) / "root", Path(temp) / "outside"
    root.mkdir()
    outside.mkdir()
    def unsafe(name, rel, directory=False):
        clone = root / name
        clone.mkdir()
        target = outside / name
        if directory:
            target.mkdir()
        else:
            target.write_text("kept", encoding="utf-8")
        path = clone / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target, target_is_directory=directory)
        return not is_safe_clone_path(clone, root)
    print(json.dumps([
        unsafe("gitdir", ".git", True),
        unsafe("index", ".git/index"),
        unsafe("attributes", ".git/info/attributes"),
        unsafe("ref", ".git/refs/heads/main"),
        unsafe("reflog", ".git/logs/HEAD"),
        unsafe("pack", ".git/objects/pack", True),
        unsafe("loose-object", ".git/objects/aa/object"),
    ]))
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual(json.loads(r.out), [True] * 7)

    def test_safe_clone_rejects_external_common_git_directory(self):
        code = """
import json
import tempfile
from pathlib import Path
from common import is_safe_clone_path
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "root"
    clone = root / "clone"
    clone.mkdir(parents=True)
    (clone / ".git").mkdir()
    (clone / ".git" / "commondir").write_text("/outside/.git", encoding="utf-8")
    print(json.dumps(is_safe_clone_path(clone, root)))
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual(json.loads(r.out), False)

    def test_git_error_redacts_url_credentials(self):
        code = """
import json
import subprocess
from common import git_error, redact_url, redact_url_credentials
from meta_rules import has_url_credentials
url = "https://user:secret@example.invalid/repo.git"
with_stderr = subprocess.CalledProcessError(1, ["git", "fetch", url],
    stderr=f"fatal: unable to access '{url}': denied")
without_stderr = subprocess.CalledProcessError(1, ["git", "fetch", url])
print(json.dumps([
    git_error(with_stderr), git_error(without_stderr),
    has_url_credentials(url), has_url_credentials("https://token@example.invalid/repo.git"),
    has_url_credentials("ssh://git@example.invalid/repo.git"),
    has_url_credentials("ssh://git:secret@example.invalid/repo.git"),
    has_url_credentials("https://example.invalid/repo.git?access_token=secret"),
    has_url_credentials("https://[::1/repo.git?access_token=secret"),
    has_url_credentials("github.com/o/r?access_token=secret"),
    has_url_credentials("github.com/o/r#secret"),
    has_url_credentials("git:secret@example.invalid/repo.git"),
    has_url_credentials("git@github.com:owner/repo.git"),
    has_url_credentials("git:secret@github.com:owner/repo.git"),
    has_url_credentials("git@github.com:owner/repo.git?token=secret"),
    redact_url_credentials("git:secret@github.com:owner/repo.git"),
    redact_url("https://example.invalid/repo.git?token=secret#fragment-secret"),
    redact_url("https://[::1/repo.git?access_token=secret"),
    redact_url_credentials("git:secret@example.invalid/repo.git"),
]))
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        values = json.loads(r.out)
        self.assertNotIn("secret", r.out)
        self.assertIn("<redacted>@example.invalid", r.out)
        self.assertEqual(values[2:], [True, True, False, True, True, True, True, True, True, False, True, True,
                                      "<redacted>@github.com:owner/repo.git",
                                      "https://example.invalid/repo.git?<redacted>",
                                      "https://[::1/repo.git?<redacted>",
                                      "<redacted>@example.invalid/repo.git"])

    def test_git_error_redacts_credentials_split_by_newline(self):
        code = """
import json
import subprocess
from common import git_error, redact_url, redact_url_credentials
from meta_rules import has_url_credentials
url = "http://user:unit-linebreak-secret\\n@127.0.0.1:1/repo.git"
before_colon = "git\\n:unit-before-colon-secret@example.invalid/repo.git"
query = "https://example.invalid/repo?token=unit-query-first\\nunit-query-second"
fragment = "https://example.invalid/repo#unit-fragment-first\\nunit-fragment-second"
query_only = "?token=unit-query-only-secret"
scheme_relative = "//github.com/o/r?token=unit-relative-secret"
error = subprocess.CalledProcessError(1, ["git", "ls-remote", url],
    stderr=f"fatal: unable to access '{url}': denied")
plain_error = subprocess.CalledProcessError(1, ["git", "fetch"],
    stderr="fatal: dev@example.invalid? retry with credential helper")
print(json.dumps([has_url_credentials(url), redact_url_credentials(url), git_error(error),
    has_url_credentials(before_colon), redact_url_credentials(before_colon),
    redact_url_credentials(query), redact_url_credentials(fragment), git_error(plain_error),
    redact_url(query_only), redact_url(scheme_relative)]))
"""
        r = run_module(PLUGIN / "scripts", code, env=self.env)
        self.assertEqual((r.code, r.err), (0, ""))
        for secret in ("unit-linebreak-secret", "unit-before-colon-secret", "unit-query-first", "unit-query-second", "unit-fragment-first",
                       "unit-fragment-second", "unit-query-only-secret", "unit-relative-secret"):
            self.assertNotIn(secret, r.out)
        marked, url, error, before_colon_marked, before_colon_safe, query, fragment, plain_error, query_only, scheme_relative = json.loads(r.out)
        self.assertTrue(marked)
        self.assertIn("<redacted>@127.0.0.1:1/repo.git", url)
        self.assertIn("<redacted>@127.0.0.1:1/repo.git", error)
        self.assertTrue(before_colon_marked)
        self.assertEqual(before_colon_safe, "<redacted>@example.invalid/repo.git")
        self.assertEqual(query, "https://example.invalid/repo?<redacted>")
        self.assertEqual(fragment, "https://example.invalid/repo#<redacted>")
        self.assertEqual(plain_error, "fatal: dev@example.invalid? retry with credential helper")
        self.assertEqual(query_only, "?<redacted>")
        self.assertEqual(scheme_relative, "//github.com/o/r?<redacted>")
