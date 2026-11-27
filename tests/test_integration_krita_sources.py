"""Several images in one document, inside the real Krita. Skipped unless ATELIER_KRITA_IT=1."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaSourcesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-sources-"))
        cls.result = run_krita_module("sources", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_new_layers_are_tagged_with_the_visible_image(self):
        self.assertEqual(self.r["sources_start"], ["Background"])
        self.assertEqual(self.r["tagged"], ["Removed object · Background"])
        self.assertIn("Atelier mark: remove", self.r["names_after_first"])  # marks keep their name

    def test_the_image_follows_what_is_visible(self):
        self.assertEqual(self.r["sources_second"], ["foto dos"])
        self.assertEqual(self.r["sources_from_tag"], ["foto dos"])  # from a derived layer's tag
        self.assertEqual(self.r["images"], ["Background", "foto dos"])
        self.assertEqual(self.r["both"], ["Swapped face · Background+foto dos"])

    def test_one_image_is_consolidated_with_only_its_own_changes(self):
        f = self.r["final"]
        self.assertEqual((f["name"], f["top"]), ("Final image · Background", "Final image · Background"))
        self.assertEqual(f["pixel"], [200, 0, 0])
        self.assertFalse(f["background_visible"])  # what went into it is hidden, never deleted
        self.assertFalse(f["removed_visible"])
        self.assertTrue(f["goya_visible"])  # the other image is left as it was
        self.assertTrue(f["photo2_visible"])
        self.assertEqual(self.r["final_count"], 1)  # consolidating again replaces the final
        self.assertIn("nope", self.r["unknown"])


    def test_what_is_visible_is_flattened_into_one_layer_without_the_helpers(self):
        f = self.r["flat"]["first"]
        self.assertEqual(f["name"], "Flat image")
        self.assertEqual(f["pixel"], [200, 0, 0])  # the photo as seen, no mark colour in it
        # under the helpers, which stay on top and shown
        self.assertEqual(f["names"][-3:], ["Flat image", "Atelier mark: remove", "Atelier points"])
        self.assertEqual(f["visible"], ["Flat image", "Atelier mark: remove", "Atelier points"])
        self.assertTrue(f["hidden_untouched"])
        self.assertEqual(f["sources"], ["Flat image"])  # the flat image is the image now
        s = self.r["flat"]["second"]
        self.assertEqual((s["name"], s["pixel"], s["first_visible"]),
                         ("Flat image 2", [0, 150, 0], False))
        self.assertTrue(self.r["flat"]["nothing"].startswith("NothingVisible"),
                        self.r["flat"]["nothing"])


    def test_flatten_completely_leaves_one_layer_with_everything_seen(self):
        f = self.r["flat_all"]
        self.assertEqual(f["layers"], ["Flat image"])  # hidden layers, marks and points gone
        self.assertEqual(f["name"], "Flat image")
        self.assertEqual(f["left"], [0, 150, 0])  # the live preview is part of it
        self.assertEqual(f["right"], [200, 0, 0])  # no mark colour in it
        self.assertEqual(f["size"], [60, 40])
        self.assertEqual(f["sources"], ["Flat image"])
        self.assertTrue(f["nothing"].startswith("NothingVisible"), f["nothing"])


if __name__ == "__main__":
    unittest.main()
