"""Phase 11 tests: packaging, CI, docs, and the architecture rules that keep
the beginner version pure standard-library Python (Amendment A).  Everything
here reads files only - no network, no display, no installs."""

from __future__ import annotations

import ast
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "vyrel"
PY_FILES = sorted(PACKAGE.rglob("*.py"))
NEW_MODULES = ("os", "csv", "datetime", "re")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class TestPyproject(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read("pyproject.toml")

    def test_basic_metadata(self) -> None:
        self.assertRegex(self.text, r'(?m)^name = "vyrel"$')
        self.assertRegex(self.text, r'(?m)^requires-python = ">=3\.10"$')
        self.assertRegex(self.text, r'(?m)^readme = "README\.md"$')

    def test_no_runtime_dependencies(self) -> None:
        self.assertRegex(self.text, r'(?m)^dependencies = \[\]$')

    def test_console_script_points_at_main(self) -> None:
        self.assertRegex(self.text, r'(?m)^vyrel = "vyrel\.main:main"$')

    def test_version_is_read_from_the_package_not_repeated(self) -> None:
        self.assertIn('dynamic = ["version"]', self.text)
        self.assertIn('attr = "vyrel.__version__"', self.text)
        self.assertNotRegex(self.text, r'(?m)^version = "')

    def test_only_the_vyrel_package_is_shipped(self) -> None:
        self.assertIn('include = ["vyrel", "vyrel.*"]', self.text)

    def test_parses_as_toml_when_the_parser_exists(self) -> None:
        try:
            import tomllib  # Python 3.11+; tests also run on 3.10
        except ImportError:
            self.skipTest("tomllib needs Python 3.11+")
        data = tomllib.loads(self.text)
        self.assertEqual(data["project"]["name"], "vyrel")
        self.assertEqual(data["project"]["scripts"]["vyrel"],
                         "vyrel.main:main")
        self.assertEqual(data["build-system"]["build-backend"],
                         "setuptools.build_meta")

    def test_readme_file_named_in_pyproject_exists(self) -> None:
        self.assertTrue((ROOT / "README.md").is_file())

    def test_gitignore_covers_build_output(self) -> None:
        text = read(".gitignore")
        for entry in ("*.egg-info/", "build/", "dist/"):
            self.assertIn(entry, text)


class TestLauncherScript(unittest.TestCase):
    def test_has_a_shebang_and_a_docstring(self) -> None:
        text = read("bin/vyrel")
        self.assertTrue(text.startswith("#!/usr/bin/env python3\n"))
        self.assertIn('"""', text)

    def test_is_valid_python(self) -> None:
        ast.parse(read("bin/vyrel"))

    @unittest.skipUnless(os.name == "posix", "executable bit is POSIX-only")
    def test_is_executable(self) -> None:
        self.assertTrue(os.access(ROOT / "bin" / "vyrel", os.X_OK),
                        "run: chmod +x bin/vyrel")

    def test_follows_symlinks_to_find_the_project(self) -> None:
        self.assertIn("resolve()", read("bin/vyrel"))


class TestCiWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(".github/workflows/ci.yml")

    def test_runs_on_every_supported_python(self) -> None:
        for version in ("3.10", "3.11", "3.12", "3.13"):
            self.assertIn(f'"{version}"', self.text)

    def test_runs_the_project_test_command(self) -> None:
        self.assertIn("python tests/run_tests.py", self.text)

    def test_runs_on_push_and_pull_request(self) -> None:
        self.assertRegex(self.text, r"(?m)^on:\n  push:\n  pull_request:")

    def test_checks_the_installed_command(self) -> None:
        self.assertIn("python -m pip install .", self.text)
        self.assertIn("vyrel --version", self.text)

    def test_installs_nothing_but_the_project(self) -> None:
        # Pure stdlib: the only pip command is installing this project.
        pips = re.findall(r"pip install (.*)", self.text)
        self.assertEqual(pips, ["."])

    def test_does_not_try_to_open_a_display(self) -> None:
        self.assertNotIn("xvfb", self.text.lower())


class TestDocs(unittest.TestCase):
    def test_spec_extensions_exists_and_covers_phase_11(self) -> None:
        text = read("docs/SPEC_EXTENSIONS.md")
        for needle in ("input(", "sys.argv", "sys.exit", "import os",
                       "import csv", "import datetime", "import re",
                       "Grammar changes"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_decisions_log_has_a_phase_11_entry(self) -> None:
        text = read("docs/DECISIONS.md")
        self.assertIn("### Phase 11", text)
        for needle in ("input()", "sys.argv", "sys.exit", "text first"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_readme_documents_the_new_features(self) -> None:
        text = read("README.md")
        for needle in ("pip install -e .", "bin/vyrel", "sys.argv",
                       "sys.exit", "input(", "csv", "datetime"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_every_example_is_listed_in_the_examples_readme(self) -> None:
        readme = read("examples/README.md")
        for name in ("cli_args.vyr", "guess_number.vyr", "text_tools.vyr"):
            with self.subTest(example=name):
                self.assertIn(name, readme)
                self.assertTrue((ROOT / "examples" / name).is_file())


class TestArchitectureRules(unittest.TestCase):
    """Rules 3 and 4 from the handoff, enforced mechanically."""

    @staticmethod
    def imports(path: Path) -> list:
        """(top-level module name, is_inside_a_function) for absolute imports."""
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found = []

        def walk(node: ast.AST, in_func: bool) -> None:
            for child in ast.iter_child_nodes(node):
                inner = in_func or isinstance(
                    child, (ast.FunctionDef, ast.AsyncFunctionDef))
                if isinstance(child, ast.Import):
                    for alias in child.names:
                        found.append((alias.name.split(".")[0], inner))
                elif isinstance(child, ast.ImportFrom):
                    if child.level == 0 and child.module:
                        found.append((child.module.split(".")[0], inner))
                walk(child, inner)

        walk(tree, False)
        return found

    def test_there_are_files_to_check(self) -> None:
        self.assertGreater(len(PY_FILES), 30)

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"),
                         "needs Python 3.10+ sys.stdlib_module_names")
    def test_only_the_standard_library_is_imported(self) -> None:
        allowed = set(sys.stdlib_module_names) | {"vyrel"}
        for path in PY_FILES:
            for name, _ in self.imports(path):
                with self.subTest(file=str(path.relative_to(ROOT)),
                                  module=name):
                    self.assertIn(name, allowed)

    def test_tkinter_only_in_tk_backend_and_only_inside_functions(self) -> None:
        for path in PY_FILES:
            for name, in_func in self.imports(path):
                if name not in ("tkinter", "_tkinter"):
                    continue
                with self.subTest(file=str(path.relative_to(ROOT))):
                    self.assertEqual(path, PACKAGE / "gfx" / "tk_backend.py")
                    self.assertTrue(in_func, "tkinter must be imported lazily")

    def test_stdlib_modules_never_import_the_interpreter(self) -> None:
        for path in sorted((PACKAGE / "stdlib").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""] + [a.name for a in node.names]
                for name in names:
                    with self.subTest(file=path.name, imported=name):
                        self.assertNotIn("interpreter", name)
                        self.assertNotIn("repl", name.split("."))
                        self.assertNotIn("main", name.split("."))

    def test_every_module_has_a_docstring_and_future_annotations(self) -> None:
        for path in PY_FILES:
            text = path.read_text(encoding="utf-8")
            if not text.strip():
                continue
            rel = str(path.relative_to(ROOT))
            with self.subTest(file=rel):
                tree = ast.parse(text)
                self.assertTrue(ast.get_docstring(tree), "module docstring")
                if path.name != "__main__.py" or "from" in text:
                    self.assertIn("from __future__ import annotations", text)

    def test_new_modules_are_registered(self) -> None:
        from vyrel.stdlib import load_module
        for name in NEW_MODULES:
            with self.subTest(module=name):
                attrs = load_module(name)
                self.assertIsInstance(attrs, dict)
                self.assertTrue(attrs)

    def test_stdlib_files_use_the_x_suffix_to_avoid_shadowing(self) -> None:
        for stem in ("osx", "csvx", "datetimex", "rex"):
            self.assertTrue((PACKAGE / "stdlib" / f"{stem}.py").is_file())

    def test_no_new_module_calls_a_shell(self) -> None:
        banned = ("os.system", "subprocess", "os.popen", "shell=True")
        for stem in ("osx", "csvx", "datetimex", "rex", "sysx"):
            text = (PACKAGE / "stdlib" / f"{stem}.py").read_text(
                encoding="utf-8")
            code = "\n".join(line for line in text.splitlines()
                             if not line.lstrip().startswith("#"))
            # Strip the module docstring (it explains what is *absent*).
            code = re.sub(r'^""".*?"""', "", code, count=1, flags=re.S)
            for word in banned:
                with self.subTest(module=stem, banned=word):
                    self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
