import unittest

from krita_atelier.workbench import geometry as g
from krita_atelier.workbench.options import ComposeOptions


class PlacementTest(unittest.TestCase):
    def test_scales_bbox_to_target_height_and_puts_feet_on_surface(self):
        # Values from the proven ferret composition: bbox 642x1008 scaled to 330 px tall.
        p = g.place_object(bbox=(141, 139, 642, 1008), target_height=330, feet_x=600, feet_y=722)
        self.assertEqual((p.width, p.height), (210, 330))
        self.assertEqual((p.x, p.y), (495, 392))
        self.assertEqual(p.bottom, 722)
        self.assertAlmostEqual(p.scale, 330 / 1008)

    def test_feet_rel_x_moves_the_anchor_inside_the_object(self):
        p = g.place_object(bbox=(0, 0, 100, 100), target_height=100, feet_x=200, feet_y=300, feet_rel_x=0.25)
        self.assertEqual((p.x, p.y), (175, 200))

    def test_never_produces_an_empty_object(self):
        p = g.place_object(bbox=(0, 0, 1000, 10), target_height=1, feet_x=0, feet_y=0)
        self.assertGreaterEqual(p.width, 1)
        self.assertEqual(p.height, 1)

    def test_rejects_invalid_input(self):
        for kwargs in ({"bbox": (0, 0, 0, 10)}, {"bbox": (0, 0, 10, -1)}, {"target_height": 0},
                       {"feet_rel_x": 1.5}):
            args = dict(bbox=(0, 0, 10, 10), target_height=10, feet_x=0, feet_y=0)
            args.update(kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                g.place_object(**args)


class CastShadowTest(unittest.TestCase):
    def apply(self, m, u, v):
        m11, m12, m21, m22, dx, dy = m
        return (m11 * u + m21 * v + dx, m12 * u + m22 * v + dy)

    def test_feet_stay_on_the_surface(self):
        m = g.cast_shadow_matrix(x=100, feet_y=500, height=200, shear=1.6, squash=0.22, light_from="left")
        self.assertEqual(self.apply(m, 0, 200), (100, 500))
        self.assertEqual(self.apply(m, 50, 200), (150, 500))

    def test_shadow_falls_away_from_a_left_light(self):
        m = g.cast_shadow_matrix(x=100, feet_y=500, height=200, shear=1.6, squash=0.22, light_from="left")
        top_x, top_y = self.apply(m, 0, 0)
        self.assertAlmostEqual(top_x, 100 + 1.6 * 0.22 * 200)
        self.assertAlmostEqual(top_y, 500 - 0.22 * 200)

    def test_shadow_falls_away_from_a_right_light(self):
        m = g.cast_shadow_matrix(x=100, feet_y=500, height=200, shear=1.6, squash=0.22, light_from="right")
        top_x, _ = self.apply(m, 0, 0)
        self.assertAlmostEqual(top_x, 100 - 1.6 * 0.22 * 200)

    def test_a_light_from_above_casts_a_short_shadow_straight_behind(self):
        m = g.cast_shadow_matrix(x=100, feet_y=500, height=200, shear=1.6, squash=0.22,
                                 light_from="top")
        self.assertEqual(self.apply(m, 0, 200), (100, 500))  # the feet stay
        top_x, top_y = self.apply(m, 0, 0)
        self.assertAlmostEqual(top_x, 100)  # not sheared to a side
        self.assertAlmostEqual(top_y, 500 - g.TOP_SQUASH * 0.22 * 200)
        self.assertLess(g.TOP_SQUASH, 1)

    def test_a_backlight_casts_the_shadow_toward_the_viewer(self):
        m = g.cast_shadow_matrix(x=100, feet_y=500, height=200, shear=1.6, squash=0.22,
                                 light_from="behind")
        self.assertEqual(self.apply(m, 50, 200), (150, 500))
        top_x, top_y = self.apply(m, 0, 0)
        self.assertAlmostEqual(top_x, 100)
        self.assertAlmostEqual(top_y, 500 + 0.22 * 200)  # below the feet, in front

    def test_a_light_from_below_casts_no_ground_shadow(self):
        self.assertIsNone(g.cast_shadow_matrix(x=0, feet_y=0, height=10, shear=1, squash=1,
                                               light_from="bottom"))

    def test_rejects_unknown_light_side(self):
        with self.assertRaises(ValueError):
            g.cast_shadow_matrix(x=0, feet_y=0, height=1, shear=1, squash=1, light_from="below")

    def test_light_sides_and_their_phrases(self):
        self.assertEqual(g.LIGHT_SIDES, ("left", "right", "top", "bottom", "behind"))
        self.assertEqual(g.light_phrase("left"), "the left")  # as before: the left of the image
        self.assertEqual(g.light_phrase("right"), "the right")
        self.assertIn("above", g.light_phrase("top"))
        self.assertIn("below", g.light_phrase("bottom"))
        self.assertIn("backlit", g.light_phrase("behind"))
        with self.assertRaises(ValueError):
            g.light_phrase("front")


class ContactAndRimTest(unittest.TestCase):
    def test_contact_ellipse_is_centered_under_the_feet(self):
        cx, cy, w, h = g.contact_ellipse(feet_x=600, feet_y=722, object_width=200, height=30)
        self.assertEqual((cx, cy, w, h), (600, 722 - 7.5, 150, 30))

    def test_rim_gradient_starts_on_the_light_side(self):
        p = g.Placement(x=100, y=0, width=200, height=50, scale=1.0)
        self.assertEqual(g.rim_gradient(p, "left"), ((100, 25), (220, 25)))
        self.assertEqual(g.rim_gradient(p, "right"), ((300, 25), (180, 25)))
        self.assertEqual(g.rim_gradient(p, "top"), ((200, 0), (200, 30)))
        self.assertEqual(g.rim_gradient(p, "bottom"), ((200, 50), (200, 20)))

    def test_a_backlight_rims_the_whole_outline(self):
        p = g.Placement(x=100, y=0, width=200, height=50, scale=1.0)
        self.assertIsNone(g.rim_gradient(p, "behind"))  # a glow from the edges inward

    def test_a_backlit_object_is_darker(self):
        hsv = {"type": 1, "s": -12, "v": -10}
        self.assertEqual(g.lit_hsv(hsv, "left"), hsv)
        self.assertEqual(g.lit_hsv(hsv, "behind"), {"type": 1, "s": -12, "v": g.BACKLIT_VALUE})
        self.assertLess(g.BACKLIT_VALUE, -10)
        self.assertEqual(hsv["v"], -10)  # not changed in place


class OpacityTest(unittest.TestCase):
    def test_maps_fraction_to_krita_byte_and_clamps(self):
        self.assertEqual(g.opacity_byte(0.45), 115)
        self.assertEqual(g.opacity_byte(1.0), 255)
        self.assertEqual(g.opacity_byte(-1), 0)
        self.assertEqual(g.opacity_byte(2), 255)


class ComposeOptionsTest(unittest.TestCase):
    def test_defaults_match_the_proven_composition(self):
        o = ComposeOptions()
        self.assertEqual(o.light_from, "left")
        self.assertEqual((o.shadow_shear, o.shadow_squash, o.cast_opacity, o.cast_blur), (1.6, 0.22, 0.7, 7))
        self.assertEqual((o.contact_height, o.contact_opacity, o.rim_opacity), (30, 0.85, 0.45))
        self.assertTrue(o.color_balance["preserve_luminosity"])
        self.assertEqual(o.hsv, {"type": 1, "s": -12, "v": -10})

    def test_defaults_are_not_shared_between_instances(self):
        a, b = ComposeOptions(), ComposeOptions()
        a.hsv["s"] = 0
        self.assertEqual(b.hsv["s"], -12)

    def test_rejects_unknown_light_side(self):
        with self.assertRaises(ValueError):
            ComposeOptions(light_from="below")
        for side in g.LIGHT_SIDES:
            self.assertEqual(ComposeOptions(light_from=side).light_from, side)


class PureImportTest(unittest.TestCase):
    def test_workbench_package_imports_without_krita(self):
        import sys
        import krita_atelier.workbench  # noqa: F401
        self.assertNotIn("PyQt5", sys.modules)


if __name__ == "__main__":
    unittest.main()
