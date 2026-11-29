"""The release archives: what Krita's "Import Python Plugin from File" needs, and the ComfyUI nodes."""
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

import krita_atelier
from scripts import build_release

REPO = Path(__file__).resolve().parents[1]


class ReleaseArchivesTest(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="atelier-release-"))
        self.addCleanup(shutil.rmtree, self.out, ignore_errors=True)
        self.plugin, self.nodes = build_release.build(REPO, self.out)

    def names(self, path):
        with zipfile.ZipFile(path) as archive:
            return archive.namelist()

    def test_the_archives_are_named_with_the_version(self):
        version = krita_atelier.__version__
        self.assertEqual(self.plugin.name, f"krita_atelier-{version}.zip")
        self.assertEqual(self.nodes.name, f"krita_atelier_comfyui_nodes-{version}.zip")

    def test_the_plugin_archive_is_what_krita_imports(self):
        names = self.names(self.plugin)
        # Krita's importer reads the .desktop file and the package folder at the archive's root
        self.assertIn("krita_atelier.desktop", names)
        self.assertIn("krita_atelier/__init__.py", names)
        self.assertEqual({n.split("/")[0] for n in names}, {"krita_atelier.desktop", "krita_atelier"})
        # the data the plugin reads at run time travels with it
        self.assertIn("krita_atelier/catalog/catalog.json", names)
        self.assertTrue(any(n.startswith("krita_atelier/assets/skies/") for n in names))

    def test_the_licence_and_credits_travel_with_the_plugin(self):
        names = self.names(self.plugin)
        self.assertIn("krita_atelier/LICENSE", names)
        self.assertIn("krita_atelier/CREDITS.md", names)
        with zipfile.ZipFile(self.plugin) as archive:
            self.assertEqual(archive.read("krita_atelier/LICENSE"), (REPO / "LICENSE").read_bytes())

    def test_no_bytecode_or_caches(self):
        for path in (self.plugin, self.nodes):
            for name in self.names(path):
                self.assertNotIn("__pycache__", name)
                self.assertFalse(name.endswith(".pyc"), name)

    def test_the_nodes_archive_holds_each_node_folder_and_the_licence(self):
        names = self.names(self.nodes)
        self.assertIn("atelier_geocalib/__init__.py", names)
        self.assertIn("atelier_birefnet/__init__.py", names)
        self.assertIn("LICENSE", names)

    def test_the_archives_are_reproducible(self):
        again = Path(tempfile.mkdtemp(prefix="atelier-release-"))
        self.addCleanup(shutil.rmtree, again, ignore_errors=True)
        plugin, nodes = build_release.build(REPO, again)
        self.assertEqual(plugin.read_bytes(), self.plugin.read_bytes())
        self.assertEqual(nodes.read_bytes(), self.nodes.read_bytes())



class ReleaseNotesTest(unittest.TestCase):
    def test_the_notes_are_the_version_section_of_the_changelog(self):
        notes = build_release.changelog_section(REPO, krita_atelier.__version__)
        self.assertTrue(notes.startswith("### Added"), notes[:40])
        self.assertIn("### Fixed", notes)
        self.assertNotIn("## [", notes)  # neither its own heading nor the next version's

    def test_a_version_without_a_section_is_an_error(self):
        with self.assertRaises(ValueError):
            build_release.changelog_section(REPO, "9.9.9")

    def test_the_tag_must_name_the_version(self):
        build_release.check_tag("v1.2.3", "1.2.3")
        for tag in ("1.2.3", "v1.2.4", "v1.2.3-rc1"):
            with self.assertRaises(ValueError):
                build_release.check_tag(tag, "1.2.3")


if __name__ == "__main__":
    unittest.main()
