"""Packaging metadata stays consistent: one version, a changelog entry for it, a CI workflow."""
import re
import unittest
from pathlib import Path

import krita_atelier

REPO = Path(__file__).resolve().parent.parent


class PackagingTest(unittest.TestCase):
    def test_the_pyproject_reads_the_version_from_the_package(self):
        pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('dynamic = ["version"]', pyproject)
        self.assertIn('version = { attr = "krita_atelier.__version__" }', pyproject)
        self.assertIn('include = ["krita_atelier*"]', pyproject)

    def test_the_version_is_semantic(self):
        self.assertRegex(krita_atelier.__version__, r"^\d+\.\d+\.\d+$")

    def test_the_changelog_documents_the_current_version(self):
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(changelog, r"(?m)^## \[%s\]" % re.escape(krita_atelier.__version__))

    def test_ci_runs_the_unit_suite(self):
        workflow = (REPO / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        self.assertIn("python -m unittest discover -s tests -t .", workflow)
        self.assertIn("pull_request", workflow)

    def test_build_output_and_tool_state_are_ignored(self):
        ignored = (REPO / ".gitignore").read_text(encoding="utf-8").split()
        for entry in (".atl/", "build/", "dist/", "*.egg-info/"):
            self.assertIn(entry, ignored)

    def test_the_desktop_file_names_the_plugin_package(self):
        desktop = (REPO / "krita_atelier.desktop").read_text(encoding="utf-8")
        self.assertIn("X-KDE-Library=krita_atelier", desktop)
        self.assertTrue((REPO / "krita_atelier" / "__init__.py").is_file())


if __name__ == "__main__":
    unittest.main()
