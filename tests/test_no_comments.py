import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "no_comments.py"
sys.path.insert(0, str(REPO / "scripts"))
import no_comments as nc  # noqa: E402


def clean_env():
    env = os.environ.copy()
    for k in ("HERMES_HOME", "HERMES_PROFILE"):
        env.pop(k, None)
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    env["GIT_CONFIG_SYSTEM"] = "/dev/null"
    return env


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=clean_env())


class Scan(unittest.TestCase):
    def test_python_line_and_docstring_and_string_hash(self):
        src = 'x = "a # not comment"\n# real comment\ndef f():\n    """doc"""\n    return 1\n'
        comments = [nc.normalize(i) for _, _, i in nc.scan(src, "python")]
        self.assertIn("real comment", comments)
        self.assertIn("doc", comments)
        self.assertNotIn("not comment", comments)

    def test_js_url_inside_string_is_not_a_comment(self):
        src = 'const u = "http://example.com";\n// real\n/* block */\n'
        comments = [nc.normalize(i) for _, _, i in nc.scan(src, "slash")]
        self.assertEqual(comments, ["real", "block"])

    def test_html_comment(self):
        src = "<div><!-- hidden --></div>\n"
        self.assertEqual([nc.normalize(i) for _, _, i in nc.scan(src, "html")], ["hidden"])

    def test_directives_are_allowed(self):
        for text in ("# noqa: E501", "// eslint-disable-next-line", "/* prettier-ignore */", "@ts-expect-error"):
            self.assertTrue(nc.is_directive(text), text)
        self.assertFalse(nc.is_directive("explains the retry logic"))

    def test_shebang_is_a_directive(self):
        self.assertTrue(nc.is_directive("#!/usr/bin/env python3"))


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Path(self.tmp)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        (self.repo / ".no-comments.json").write_text('{"mode": "diff"}')
        (self.repo / "a.py").write_text("x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "init")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=self.repo, env=clean_env())

    def test_diff_mode_allows_existing_and_blocks_added(self):
        (self.repo / "a.py").write_text("x = 1\n# new note\n")
        git(self.repo, "add", "a.py")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("new note", r.stdout)

    def test_directive_passes_the_gate(self):
        (self.repo / "a.py").write_text("x = 1  # noqa: E501\n")
        git(self.repo, "add", "a.py")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_unchanged_old_comment_is_clean_in_diff_mode(self):
        (self.repo / ".no-comments.json").write_text('{"mode": "diff"}\n')
        (self.repo / "b.py").write_text("# old note\nx = 2\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "old comment")
        (self.repo / "b.py").write_text("# old note\nx = 3\n")
        git(self.repo, "add", "b.py")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_absolute_mode_blocks_existing_comment_in_touched_file(self):
        (self.repo / ".no-comments.json").write_text('{"mode": "absolute"}\n')
        (self.repo / "b.py").write_text("# old note\nx = 2\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "old comment")
        (self.repo / "b.py").write_text("# old note\nx = 3\n")
        git(self.repo, "add", "b.py")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 1)

    def test_exempt_file_is_skipped(self):
        (self.repo / ".no-comments.json").write_text('{"mode": "diff", "exempt": ["gen/*.py"]}\n')
        (self.repo / "gen").mkdir()
        (self.repo / "gen" / "x.py").write_text("# generated\n")
        git(self.repo, "add", "-A")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_missing_config_skips_unless_required(self):
        (self.repo / ".no-comments.json").unlink()
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 0)
        r = self.run_cli("check", "--staged", "--require-config")
        self.assertEqual(r.returncode, 1)

    def test_json_output(self):
        (self.repo / "a.py").write_text("x = 1\n# n\n")
        git(self.repo, "add", "a.py")
        r = self.run_cli("check", "--staged", "--json")
        data = json.loads(r.stdout)
        self.assertEqual(len(data["violations"]), 1)

    def test_hook_blocks_commit_and_no_verify_bypasses(self):
        r = self.run_cli("install-hook")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (self.repo / "a.py").write_text("x = 1\n# bad\n")
        git(self.repo, "add", "a.py")
        r = git(self.repo, "commit", "-qm", "try")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no-comments", r.stdout + r.stderr)
        r = git(self.repo, "commit", "-qm", "bypass", "--no-verify")
        self.assertEqual(r.returncode, 0, r.stderr)


    def test_hookspath_is_honoured(self):
        git(self.repo, "config", "core.hooksPath", ".githooks")
        r = self.run_cli("install-hook")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.repo / ".githooks" / "pre-commit").exists())
        self.assertFalse((self.repo / ".git" / "hooks" / "pre-commit").exists())
        (self.repo / "a.py").write_text("x = 1\n# bad\n")
        git(self.repo, "add", "a.py")
        r = git(self.repo, "commit", "-qm", "try")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no-comments", r.stdout + r.stderr)

    def test_existing_hook_is_chained(self):
        hooks = self.repo / ".git" / "hooks"
        hooks.mkdir(parents=True, exist_ok=True)
        other = hooks / "pre-commit"
        other.write_text("#!/bin/sh\necho inventory-hook-ran\n")
        other.chmod(0o755)
        r = self.run_cli("install-hook")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((hooks / "pre-commit.chained").exists())
        (self.repo / "a.py").write_text("x = 1  # noqa: E501\n")
        git(self.repo, "add", "a.py")
        r = git(self.repo, "commit", "-qm", "directive")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("inventory-hook-ran", r.stdout + r.stderr)
        (self.repo / "a.py").write_text("x = 1\n# comment\n")
        git(self.repo, "add", "a.py")
        r = git(self.repo, "commit", "-qm", "comment")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("inventory-hook-ran", r.stdout + r.stderr)

    def test_shell_hash_in_parameter_expansion_is_not_a_comment(self):
        script = self.repo / "branch.sh"
        body = "branch=${ref#origin/}\nfor x in ${list# }; do\n  echo \"$x\"\ndone\n"
        script.write_text(body)
        git(self.repo, "add", "branch.sh")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        src = body + "x=1 # nota\n"
        out, n = nc.strip_file(src, "shell", [])
        self.assertIn("${ref#origin/}", out)
        self.assertIn("${list# }", out)
        self.assertNotIn("nota", out)
        script.write_text(src)
        git(self.repo, "add", "branch.sh")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("nota", r.stdout)

    def test_vue_script_comments_are_detected(self):
        (self.repo / "Card.vue").write_text(
            "<template>\n  <!-- template note -->\n</template>\n"
            "<script setup>\n// script note\n</script>\n"
        )
        git(self.repo, "add", "Card.vue")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("script note", r.stdout)
        self.assertIn("template note", r.stdout)

    def test_rename_checks_new_path(self):
        (self.repo / "a.ts").write_text("export const a = 1;\n")
        git(self.repo, "add", "a.ts")
        git(self.repo, "commit", "-qm", "add a.ts")
        git(self.repo, "mv", "a.ts", "b.ts")
        (self.repo / "b.ts").write_text("export const a = 1;\n// nuevo\n")
        git(self.repo, "add", "b.ts")
        r = self.run_cli("check", "--staged")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("nuevo", r.stdout)


class Sweep(unittest.TestCase):
    def test_strip_keeps_strings_and_directives(self):
        src = 'u = "http://x # y"\n# gone\nx = 1  # trailing\nx = 2  # noqa: E501\ndef f():\n    """doc"""\n    return "a//b"\n'
        out, n = nc.strip_file(src, "python", [])
        self.assertNotIn("gone", out)
        self.assertNotIn("trailing", out)
        self.assertIn("noqa: E501", out)
        self.assertIn("http://x # y", out)
        self.assertIn('"a//b"', out)
        self.assertGreaterEqual(n, 3)

    def test_indented_comment_line_keeps_indentation(self):
        src = "def f():\n    # note\n    return 1\n"
        out, n = nc.strip_file(src, "python", [])
        self.assertEqual(out, "def f():\n    return 1\n")
        compile(out, "x", "exec")

    def test_docstring_only_block_becomes_pass(self):
        src = 'def f():\n    """doc"""\n'
        out, n = nc.strip_file(src, "python", [])
        self.assertEqual(out, "def f():\n    pass\n")
        compile(out, "x", "exec")

    def test_class_docstring_with_body_is_removed(self):
        src = 'class A:\n    """doc"""\n    x = 1\n'
        out, n = nc.strip_file(src, "python", [])
        self.assertEqual(out, "class A:\n    x = 1\n")
        compile(out, "x", "exec")

    def test_triple_quoted_argument_is_not_a_docstring(self):
        src = 'def f(conn):\n    conn.executescript(\n        """\n        CREATE TABLE t (id INTEGER);\n        """\n    )\n'
        out, n = nc.strip_file(src, "python", [])
        self.assertIn("CREATE TABLE t", out)
        compile(out, "x", "exec")

    def test_sweep_dry_run_then_apply(self):
        tmp = Path(tempfile.mkdtemp())
        git(tmp, "init", "-q", "-b", "main")
        git(tmp, "config", "user.email", "t@example.com")
        git(tmp, "config", "user.name", "t")
        (tmp / ".no-comments.json").write_text('{"mode": "absolute"}')
        (tmp / "j.ts").write_text("// header\nconst a = 1; // tail\nconst b = '// inside';\n")
        git(tmp, "add", "-A")
        git(tmp, "commit", "-qm", "init")
        r = subprocess.run([sys.executable, str(SCRIPT), "sweep", "--repo", str(tmp)], capture_output=True, text=True)
        self.assertIn("dry run", r.stdout)
        self.assertIn("// header", (tmp / "j.ts").read_text())
        r = subprocess.run([sys.executable, str(SCRIPT), "sweep", "--repo", str(tmp), "--apply"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = (tmp / "j.ts").read_text()
        self.assertNotIn("header", text)
        self.assertNotIn("tail", text)
        self.assertIn("'// inside'", text)


if __name__ == "__main__":
    unittest.main()
