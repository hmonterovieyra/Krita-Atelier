"""Move the camera inside the real Krita (fake engine): the reprojected view over FLUX.2 Klein's
fill of what the move uncovered, in a group over the untouched photo.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
KLEIN = "flux-2-klein-4b-Q4_K_M.gguf"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaCameraTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-camera-"))
        cls.result = run_krita_module("camera", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result.get("ok"), self.result.get("error"))
        self.r = self.result

    def test_the_moved_view_sits_over_klein_s_fill_of_the_holes(self):
        m = self.r["move"]
        self.assertEqual(m["tree"], [["Photo", []],
                                     ["Atelier camera", [["Filled", []],
                                                         ["Moved view", [["Seen area", []]]]]]])
        self.assertEqual(m["hole"], self.r["generated"])  # Klein where the camera saw nothing
        self.assertEqual(m["seen"], self.r["moved"])  # the reprojected photo elsewhere
        # Klein got the moved view with its holes filled by MAT or LaMa first, never black
        self.assertEqual(m["klein_upload_centre"], self.r["filled_by_model"])
        self.assertEqual(m["params"]["fill_model"], "MAT_Places512_G_fp16.safetensors")
        self.assertEqual((m["node"]["yaw"], m["node"]["dolly"], m["node"]["fov"]),
                         (-12.0, 0.1, 50.0))
        self.assertEqual(m["edits"], 1)
        self.assertEqual((m["operation"], m["model"], m["seed"]), ("camera_move", KLEIN, 3))
        self.assertEqual(m["params"]["move"]["yaw"], -12.0)
        self.assertAlmostEqual(m["params"]["holes"], 0.25, places=2)
        self.assertEqual(m["params"]["working_size"], [200, 120])
        self.assertTrue(m["kept"])

    def test_without_holes_klein_is_not_asked(self):
        n = self.r["no_holes"]
        self.assertEqual(n["tree"], [["Photo", []],
                                     ["Atelier camera", [["Moved view", [["Seen area", []]]]]]])
        self.assertEqual((n["model"], n["edits"]), ("", 0))
        self.assertEqual(n["seen"], self.r["moved"])

    def test_wrong_or_missing_inputs_say_so_and_add_nothing(self):
        self.assertEqual(self.r["still"], "ValueError: the camera did not move")
        missing = ("CameraMissing: Move the camera needs the plugin's AtelierReproject node and "
                   "Depth Anything 3 Small in ComfyUI")
        self.assertEqual(self.r["no_node"], missing)
        self.assertEqual(self.r["no_depth"], missing)
        self.assertEqual(self.r["tree_after"], [["Photo", []]])

    def test_the_photo_is_never_changed(self):
        self.assertTrue(self.r["photo_kept"])


if __name__ == "__main__":
    unittest.main()
