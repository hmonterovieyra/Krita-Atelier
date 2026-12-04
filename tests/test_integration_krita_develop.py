"""Develop inside the real Krita: live filter layers in a pass-through group, checked on the
rendered projection at 8 and 16 bits per channel.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
LAYERS = ["Brightness and contrast", "Shadows", "Highlights", "Local contrast", "Detail",
          "Vibrance"]


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaDevelopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-develop-"))
        cls.result = run_krita_module("develop", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))

    def test_every_control_is_a_filter_layer_in_one_pass_through_group(self):
        for depth in ("U8", "U16"):
            d = self.result[depth]
            self.assertEqual(d["names"], LAYERS, depth)
            photo, group = d["stack"]
            self.assertEqual(photo["name"], "Photo")
            self.assertEqual((group["name"], group["type"], group["pass_through"]),
                             ("Atelier develop", "grouplayer", True))
            self.assertEqual([c[:2] for c in group["children"]],
                             [[name, "filterlayer"] for name in LAYERS])
            self.assertNotEqual(d["after"], d["before"], depth)

    def test_a_zone_limits_every_control_to_it_until_it_is_taken_off(self):
        # XS = 10, 40, 128, 220, 250; the zone is x < 128
        for depth in ("U8", "U16"):
            z = self.result[depth]["zone"]
            self.assertIn("Brightness and contrast", z["names"], depth)
            for i in (0, 1):  # inside: brighter
                self.assertGreater(sum(z["zoned"][i]), sum(z["before"][i]), (depth, z))
            for i in (3, 4):  # outside: untouched, also after a slider moved
                self.assertEqual(z["zoned"][i], z["before"][i], (depth, z))
                self.assertEqual(z["live"][i], z["before"][i], (depth, z))
            self.assertGreater(sum(z["live"][1]), sum(z["zoned"][1]), (depth, z))
            self.assertGreater(sum(z["whole"][3]), sum(z["before"][3]), (depth, z))  # zone off
            self.assertEqual(z["groups"], ["Atelier develop"], depth)  # rebuilt, never doubled

    def test_moving_a_control_changes_the_same_layers_live(self):
        for depth in ("U8", "U16"):
            d = self.result[depth]
            first, live = d["stack"][1], d["live"][1]
            self.assertEqual(live["ids"], first["ids"], depth)  # nothing rebuilt
            self.assertEqual(live["shown"], ["Shadows"])
            self.assertEqual(d["live_names"], ["Shadows"])
            self.assertGreater(d["live_row"][0][0], d["before"][0][0], depth)
            self.assertEqual(d["neutral"][1]["ids"], first["ids"])
            self.assertEqual((d["neutral_names"], d["neutral"][1]["shown"]), ([], []))
            self.assertEqual(d["neutral_row"], d["before"], depth)

    def test_reset_removes_the_group_and_zero_builds_nothing(self):
        for depth in ("U8", "U16"):
            d = self.result[depth]
            self.assertEqual((d["removed"], d["removed_again"]), (True, False))
            self.assertEqual(d["after_remove"], [{"name": "Photo", "type": "paintlayer"}])
            self.assertEqual(d["neutral_builds_nothing"], [])
            self.assertEqual(d["still_empty"], [{"name": "Photo", "type": "paintlayer"}])

    def test_shadows_lift_only_the_dark(self):
        for depth in ("U8", "U16"):
            before, row = self.result[depth]["before"], self.result[depth]["shadows"]["row"]
            self.assertGreater(row[0][0], before[0][0] + 15, depth)  # luminance 10
            self.assertEqual(row[3:], before[3:], depth)  # 220 and 250 untouched

    def test_highlights_recover_only_the_bright(self):
        for depth in ("U8", "U16"):
            before, row = self.result[depth]["before"], self.result[depth]["highlights"]["row"]
            self.assertLess(row[4][0], before[4][0] - 30, depth)  # luminance 250
            self.assertEqual(row[:3], before[:3], depth)  # 10, 40 and 128 untouched

    def test_vibrance_saturates(self):
        for depth in ("U8", "U16"):
            before, row = self.result[depth]["before"], self.result[depth]["vibrance"]["row"]
            spread = lambda rgb: max(rgb) - min(rgb)  # noqa: E731
            self.assertGreater(spread(row[2]), spread(before[2]), depth)

    def test_automatic_reads_the_picture(self):
        auto = self.result["U8"]["auto"]
        self.assertEqual(set(auto), {"brightness", "contrast", "shadows", "highlights",
                                     "local_contrast", "detail", "vibrance"})
        self.assertEqual(auto, self.result["U16"]["auto"])


if __name__ == "__main__":
    unittest.main()
