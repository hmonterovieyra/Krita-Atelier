"""Sharpen: the methods and the Krita filters they become, and the edges-only area (pure
Python)."""
import unittest

from krita_atelier.imaging import sharpen as sh


class SettingsTest(unittest.TestCase):
    def test_methods_controls_and_ranges(self):
        self.assertEqual(sh.METHODS, ("high_pass", "unsharp", "edges"))
        self.assertEqual(sh.RANGES, {"amount": (0, 100), "radius": (1, 20), "threshold": (0, 50)})
        self.assertEqual(sh.Sharpen(), sh.Sharpen("high_pass", 50, 3, 0))
        with self.assertRaises(ValueError):
            sh.Sharpen("blur")
        with self.assertRaises(ValueError):
            sh.Sharpen(radius=0)

    def test_high_pass_is_an_overlay_layer_dosed_by_its_opacity(self):
        p = sh.layer(sh.Sharpen("high_pass", 40, 5, 0))
        self.assertEqual((p.filter, p.properties), ("gaussianhighpass", {"blurAmount": 5}))
        self.assertEqual((p.blend, p.opacity, p.area), ("overlay", 102, None))
        self.assertTrue(p.copy)  # a copy of the picture, filtered

    def test_unsharp_and_edges_are_live_filter_layers(self):
        p = sh.layer(sh.Sharpen("unsharp", 100, 4, 10))
        self.assertEqual(p.filter, "unsharp")
        self.assertEqual(p.properties, {"halfSize": 4, "amount": sh.UNSHARP_AMOUNT,
                                        "threshold": 10, "lightnessOnly": True})
        self.assertEqual((p.copy, p.area, p.opacity), (False, None, 255))
        e = sh.layer(sh.Sharpen("edges", 50, 2, 0))
        self.assertEqual((e.filter, e.area), ("unsharp", "edges"))
        self.assertEqual(e.properties["amount"], round(sh.UNSHARP_AMOUNT / 2, 3))

    def test_a_change_that_needs_the_picture_copied_again(self):
        base = sh.Sharpen("high_pass", 40, 5, 0)
        self.assertFalse(sh.rebuild(base, sh.Sharpen("high_pass", 80, 5, 0)))  # opacity only
        self.assertTrue(sh.rebuild(base, sh.Sharpen("high_pass", 40, 6, 0)))  # filter the copy
        self.assertTrue(sh.rebuild(base, sh.Sharpen("unsharp", 40, 5, 0)))
        self.assertFalse(sh.rebuild(sh.Sharpen("unsharp", 1, 2, 0),
                                    sh.Sharpen("unsharp", 9, 7, 30)))  # a filter change


class EdgesTest(unittest.TestCase):
    def test_edges_are_where_the_picture_differs_from_its_blur(self):
        gray = bytes([100, 100, 100, 200])
        blurred = bytes([100, 102, 130, 160])
        out = sh.edge_mask(gray, blurred)
        self.assertEqual(out[0], 0)  # flat: left alone (no noise sharpened in a sky)
        self.assertEqual(out[1], 0)  # a little grain is not an edge
        self.assertEqual(out[2], 255)  # a contour
        self.assertEqual(out[3], 255)

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            sh.edge_mask(bytes(2), bytes(3))


class SeparationTest(unittest.TestCase):
    def test_the_two_layers_rebuild_the_picture(self):
        low, high = sh.separation(6)
        self.assertEqual((low.filter, low.properties["horizRadius"]), ("gaussian blur", 6))
        self.assertEqual((high.filter, high.properties), ("gaussianhighpass", {"blurAmount": 6}))
        self.assertEqual((low.blend, high.blend), ("normal", "grain_merge"))


if __name__ == "__main__":
    unittest.main()
