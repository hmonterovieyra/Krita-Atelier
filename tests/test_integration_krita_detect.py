"""The Detect tab's engine side inside the real Krita (SAM 3.1 faked per concept).

Skipped unless ATELIER_KRITA_IT=1.
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaDetectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-detect-"))
        cls.result = run_krita_module("detect", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_a_large_photo_is_segmented_smaller_and_masked_at_full_size(self):
        # a 4288x2848 photo ran the 6 GB GPU out of memory: SAM gets the long side at 1536
        big = self.r["big"]
        self.assertEqual(big["uploaded"], [[1536, 768]])
        self.assertEqual(big["mask"], [2000, 1000])
        for got, want in zip(big["box"], [400, 200, 600, 700]):
            self.assertLessEqual(abs(got - want), 3, big["box"])

    def test_people_objects_and_their_parts_form_a_tree(self):
        self.assertEqual(self.r["tree"], [
            ["person-1", "person", None, [10, 5, 40, 70]],
            ["face-1", "face", "person-1", [20, 8, 15, 15]],
            ["hand-1", "hand", "person-1", [12, 50, 8, 8]],
            ["dog-1", "dog", None, [80, 40, 30, 30]],
            ["face-2", "face", "dog-1", [85, 42, 10, 10]]])
        self.assertEqual(self.r["mask_box"], [12, 50, 8, 8])

    def test_the_canvas_is_uploaded_once_and_every_concept_runs_in_one_graph(self):
        self.assertEqual(self.r["uploads"], 1)
        self.assertEqual(self.r["runs"], [["person", "face", "hand", "foot", "dog"]])
        self.assertEqual(self.r["empty"], 0)

    def test_a_concept_that_matches_nothing_is_skipped_not_fatal(self):
        self.assertEqual(self.r["no_match"], ["person-1", "face-1", "hand-1", "dog-1", "face-2"])
        # ComfyUI stopped at "foot": only what had not finished runs again
        self.assertEqual(self.r["no_match_runs"], [["person", "face", "hand", "foot", "dog"], ["dog"]])
        self.assertEqual(self.r["down"], "ComfyError")  # a real failure still stops the job
        self.assertIn("CUDA out of memory", self.r["failing"])

    def test_chosen_items_become_the_operations_mark(self):
        m = self.r["mark"]
        self.assertEqual(m["name"], "Atelier mark: replace")
        self.assertEqual(m["inside"], [40, 110, 230, 255])  # the replace mark's blue
        self.assertEqual((m["hand"], m["outside"]), (255, 0))
        self.assertIn(m["active"], ("Atelier mark: replace", None))  # None: headless has no view
        self.assertEqual(self.r["mark_added"], [255, 255])  # new items add to what is painted

    def test_the_chosen_items_are_coloured_on_the_canvas(self):
        p = self.r["preview"]
        self.assertEqual((p["name"], p["top"]), ("Atelier preview", "Atelier preview"))
        self.assertEqual(p["inside"], [230, 0, 230, 255])  # magenta: no mark uses it
        self.assertEqual(p["outside"], 0)
        self.assertTrue(p["locked"])  # nobody paints on it by mistake
        self.assertFalse(p["is_mark"])  # it is never taken for a mark
        self.assertEqual(self.r["preview_replaced"], [0, 255, 1])
        self.assertEqual(self.r["preview_cleared"], [True, True, False])
        self.assertTrue(self.r["preview_empty_clears"])

    def test_chosen_items_can_become_the_selection(self):
        self.assertEqual(self.r["selection"], [12, 8, 23, 50])


if __name__ == "__main__":
    unittest.main()
