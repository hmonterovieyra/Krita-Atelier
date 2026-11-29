"""Change face inside the real Krita, with a fake engine. Skipped unless ATELIER_KRITA_IT=1."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaFaceSwapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-faceswap-"))
        cls.result = run_krita_module("faceswap", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_every_face_takes_the_reference_face_on_a_new_layer(self):
        a = self.r["all"]
        self.assertEqual(a["layer"], "Swapped face")
        self.assertEqual(a["uploads"][:2], [[200, 160], [64, 80]])  # the canvas, then the reference
        self.assertEqual(a["canvas_centre"], [10, 20, 30])  # the background's stripe, not the red mark
        self.assertTrue(a["mark_visible"])  # and it is shown again
        self.assertEqual(a["swap"]["input_faces_index"], "0,1,2,3,4,5,6,7")
        self.assertEqual(a["swap"]["face_restore_model"], "codeformer-v0.1.0.pth")
        self.assertEqual(a["mask"], [])  # every face: no mask
        self.assertTrue(a["unchanged"])  # the user's layers are never touched
        self.assertEqual(a["recipe"], ["face_swap"])

    def test_each_new_face_gets_a_detail_pass_at_full_resolution(self):
        # the swapped face is repainted lightly like Enhance details: texture and brushwork back
        d = self.r["detail"]
        self.assertIn("SAM3_Detect", d["after_swap"][0])  # the faces are found again
        self.assertEqual(d["denoises"], [0.35])
        self.assertIn("Enhanced face", self.r["original_look"]["order"])
        self.assertEqual(d["params"], {"strength": 0.35, "faces": 1})
        self.assertEqual(self.r["detail_aside"], 0)  # a face outside the chosen area is left alone
        self.assertEqual(self.r["no_detail"], [sorted(["LoadImage", "ReActorFaceBoost",
                                                       "ReActorFaceSwap", "SaveImage"])])

    def test_the_new_face_takes_the_tone_and_texture_of_the_original(self):
        # the original face is copied twice over the new one, limited to the faces: in Color
        # mode (its hue and saturation) and, high-passed, in Overlay mode (its fine texture)
        o = self.r["original_look"]
        self.assertEqual(o["order"], ["Swapped face", "Enhanced face", "Original tone",
                                      "Original texture"])
        self.assertEqual(o["tone"], ["color", ["Original tone area"]])
        self.assertEqual(o["texture"], ["overlay", ["Original texture area"]])
        self.assertEqual(o["tone_pixel"], [200, 180, 150])  # the original canvas
        self.assertTrue(all(abs(c - 128) < 12 for c in o["texture_flat"]), o["texture_flat"])
        self.assertEqual((o["inside"] > 200, o["outside"]), (True, 0))
        self.assertEqual(o["params"], {"tone": True, "texture": True})
        self.assertEqual(self.r["no_look"], "Swapped face")  # both off: no extra layer

    def test_only_the_selected_faces_change(self):
        s = self.r["selected"]
        self.assertEqual((s["mask"], s["type"]), ("Swapped face area", "transparencymask"))
        self.assertEqual((s["inside"], s["outside"]), (255, 0))

    def test_hyperswap_is_used_when_installed(self):
        self.assertEqual(self.result["hyperswap"], {"model": "hyperswap_1a_256.onnx",
                                                    "recipe": "hyperswap_1a_256.onnx"})

    def test_a_missing_reference_is_a_readable_error(self):
        self.assertIn("reference", self.r["no_reference"])
        self.assertIn("reference", self.r["empty_reference"])


if __name__ == "__main__":
    unittest.main()
