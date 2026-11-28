"""A contact shadow without a model: the object's mask cast on the ground away from the light,
plus a short dark contact at its base (pure Python, one byte per pixel)."""
import unittest

from krita_atelier.workbench import shadow

W, H = 120, 80


def post():
    """An upright object: columns 50-59, rows 10-49 (its base on row 49)."""
    mask = bytearray(W * H)
    for y in range(10, 50):
        for x in range(50, 60):
            mask[y * W + x] = 255
    return bytes(mask)


def dark(out, xs, ys):
    return max(out[y * W + x] for y in ys for x in xs)


class CastTest(unittest.TestCase):
    def test_light_from_the_left_casts_to_the_right_on_the_ground(self):
        out = shadow.cast(post(), W, H, "left")
        self.assertGreater(dark(out, range(62, 85), range(38, 50)), 0)  # to the right, low
        self.assertEqual(dark(out, range(0, 45), range(0, H)), 0)  # nothing toward the light
        self.assertEqual(dark(out, range(62, W), range(0, 30)), 0)  # flat on the ground

    def test_light_from_the_right_casts_to_the_left(self):
        out = shadow.cast(post(), W, H, "right")
        self.assertGreater(dark(out, range(25, 48), range(38, 50)), 0)
        self.assertEqual(dark(out, range(65, W), range(0, H)), 0)

    def test_light_from_behind_casts_toward_the_viewer(self):
        out = shadow.cast(post(), W, H, "behind")
        self.assertGreater(dark(out, range(50, 60), range(52, 62)), 0)  # below the base

    def test_light_from_above_leaves_only_the_contact(self):
        out = shadow.cast(post(), W, H, "top")
        self.assertGreater(dark(out, range(50, 60), range(48, 52)), 0)  # at the base
        self.assertEqual(dark(out, range(0, 46), range(0, H)), 0)
        self.assertEqual(dark(out, range(64, W), range(0, H)), 0)
        self.assertEqual(dark(out, range(50, 60), range(56, H)), 0)

    def test_the_contact_is_always_at_the_base(self):
        for light in ("left", "right", "bottom", "behind", "top"):
            out = shadow.cast(post(), W, H, light)
            self.assertEqual(dark(out, range(52, 58), range(49, 51)), 255, light)

    def test_an_empty_mask_or_an_unknown_side(self):
        self.assertEqual(shadow.cast(bytes(W * H), W, H, "left"), bytes(W * H))
        with self.assertRaises(ValueError):
            shadow.cast(post(), W, H, "north")
        with self.assertRaises(ValueError):
            shadow.cast(bytes(3), W, H, "left")



class ZoneTest(unittest.TestCase):
    """Where an object's shadow falls, whole (Remove takes it with the object)."""

    def test_the_zone_is_where_the_shadow_falls_at_any_strength(self):
        zone = shadow.zone(post(), W, H, "left")
        cast = shadow.cast(post(), W, H, "left")
        self.assertEqual(zone, bytes(255 if v else 0 for v in cast))
        self.assertEqual(dark(zone, range(62, 85), range(38, 50)), 255)
        self.assertEqual(dark(zone, range(0, 45), range(0, H)), 0)

    def test_light_from_above_leaves_only_the_base(self):
        zone = shadow.zone(post(), W, H, "top")
        self.assertEqual(dark(zone, range(50, 60), range(48, 52)), 255)
        self.assertEqual(dark(zone, range(64, W), range(0, H)), 0)


if __name__ == "__main__":
    unittest.main()
