"""Integration tests that drive the real Krita (AppImage, headless kritarunner).

Skipped unless ATELIER_KRITA_IT=1. They need a display (DISPLAY) because Krita uses xcb.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ENABLED = os.environ.get("ATELIER_KRITA_IT") == "1"


def run_krita_module(module, out_dir):
    """Run tests/krita/<module>.py in Krita through atelier_runner; an exception anywhere in it,
    a button's slot included, fails the caller."""
    result_path = Path(out_dir) / "result.json"
    errors_path = Path(out_dir) / "errors.txt"
    env = dict(os.environ, KRITA_EXTRA_PATH=str(REPO / "tests" / "krita"),
               ATELIER_RESULT=str(result_path), ATELIER_OUT_DIR=str(out_dir),
               ATELIER_MODULE=module, ATELIER_ERRORS=str(errors_path),
               ATELIER_PICTURES=str(Path(out_dir) / "pictures"))  # never the user's Pictures
    proc = subprocess.run(["bash", str(REPO / "scripts" / "krita-headless.sh"), "atelier_runner"],
                          env=env, capture_output=True, text=True, timeout=300)
    errors = errors_path.read_text() if errors_path.exists() else ""
    if errors.strip():
        raise AssertionError(f"uncaught exception in {module}:\n{errors}")
    if not result_path.exists():
        raise AssertionError(f"no result from {module} (exit {proc.returncode}): {proc.stderr}")
    return json.loads(result_path.read_text())


def children(node):
    return [c["name"] for c in node["children"]]


def child(node, name):
    return next(c for c in node["children"] if c["name"] == name)


@unittest.skipUnless(ENABLED, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class WorkbenchComposeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-it-"))
        cls.result = run_krita_module("workbench_compose", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.root = self.result["tree"]

    def test_top_level_layer_order(self):
        self.assertEqual(children(self.root), ["Background", "Ferret", "AI refine"])
        self.assertEqual(child(self.root, "Ferret")["type"], "grouplayer")
        self.assertEqual(self.result["group"], "Ferret")

    def test_object_group_stack(self):
        group = child(self.root, "Ferret")
        self.assertEqual(children(group), ["Cast shadow", "Contact shadow", "Ferret", "Lamp rim light"])

    def test_shadows_multiply_with_requested_opacity(self):
        group = child(self.root, "Ferret")
        cast, contact = child(group, "Cast shadow"), child(group, "Contact shadow")
        self.assertEqual((cast["blend"], cast["opacity"]), ("multiply", 178))  # 0.7
        self.assertEqual((contact["blend"], contact["opacity"]), ("multiply", 217))  # 0.85
        self.assertFalse(cast["inherit_alpha"])

    def test_rim_light_is_overlay_clipped_to_object(self):
        rim = child(child(self.root, "Ferret"), "Lamp rim light")
        self.assertEqual((rim["blend"], rim["opacity"]), ("overlay", 115))  # 0.45
        self.assertTrue(rim["inherit_alpha"])

    def test_object_layer_has_krita_filter_masks(self):
        obj = child(child(self.root, "Ferret"), "Ferret")
        self.assertEqual(obj["type"], "paintlayer")
        self.assertEqual([(m["name"], m["type"], m.get("filter")) for m in obj["children"]],
                         [("Match lamp color", "filtermask", "colorbalance"),
                          ("Match scene exposure", "filtermask", "hsvadjustment")])

    def test_refine_layer_has_transparency_mask(self):
        refine = child(self.root, "AI refine")
        self.assertEqual((refine["type"], refine["blend"], refine["opacity"]), ("paintlayer", "normal", 255))
        self.assertEqual([(m["name"], m["type"]) for m in refine["children"]],
                         [("Refine area", "transparencymask")])

    def test_saves_kra_and_exports_png(self):
        self.assertTrue(self.result["kra_exists"])
        self.assertTrue(self.result["png_exists"])
        self.assertEqual(self.result["png_size"], [160, 120])
        self.assertEqual(self.result["reopened_top_level"], ["Background", "Ferret", "AI refine"])

    def test_exported_png_renders_the_stack(self):
        px = self.result["pixels"]
        self.assertEqual(px["corner"], [200, 180, 150])
        self.assertNotEqual(px["object"], [200, 180, 150])
        self.assertLess(sum(px["object"]), sum(px["corner"]))  # dark cutout through its masks
        self.assertEqual(px["refine"], [120, 90, 60])  # white transparency mask shows the patch

    def test_each_light_shapes_the_shadow_rim_and_exposure(self):
        lights = self.result["lights"]
        feet = 110
        left = lights["left"]["cast_rows"]
        self.assertLess(left[0], feet)  # a side light: the shadow lies behind, up the image
        top = lights["top"]["cast_rows"]
        self.assertGreater(top[0], left[0])  # from above: shorter
        self.assertLessEqual(top[1], feet + 1)
        self.assertIsNone(lights["bottom"]["cast_rows"])  # from below: none on the ground
        behind = lights["behind"]["cast_rows"]
        self.assertGreaterEqual(behind[0], feet - 1)  # backlit: in front of the feet
        self.assertGreater(behind[1], feet + 5)
        rims = {side: lights[side]["rim"] for side in lights}
        self.assertGreater(rims["left"]["left"], rims["left"]["right"])
        self.assertGreater(rims["right"]["right"], rims["right"]["left"])
        self.assertGreater(rims["top"]["top"], rims["top"]["bottom"])
        self.assertGreater(rims["bottom"]["bottom"], rims["bottom"]["top"])
        behind_rim = rims["behind"]
        self.assertEqual(behind_rim["middle"], 0)  # a glow from the outline inwards
        self.assertGreater(min(behind_rim["left"], behind_rim["top"], behind_rim["bottom"]), 0)
        self.assertEqual(lights["left"]["exposure_v"], -10)
        self.assertEqual(lights["behind"]["exposure_v"], -35)  # a backlit object is darker

    def test_pixel_helpers_drop_row_padding(self):
        self.assertEqual(self.result["gray_bytes_len"], 13 * 3)
        self.assertEqual(self.result["bgra_bytes_len"], 13 * 3 * 4)


if __name__ == "__main__":
    unittest.main()
