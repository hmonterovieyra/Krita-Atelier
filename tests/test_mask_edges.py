"""Refine edge: how a mask's edge is feathered, hardened and shifted (pure Python)."""
import unittest

from krita_atelier.workbench import mask_edges as me


class StepsTest(unittest.TestCase):
    def test_nothing_to_do_at_zero(self):
        self.assertEqual(me.steps({}, 1000), [])
        self.assertEqual(me.steps({"feather": 0, "hardness": 0, "shift": 0}, 1000), [])

    def test_order_shift_then_feather_then_hardness(self):
        # hardness last: it hardens a feathered or brushed-soft edge (before the feather it
        # changed nothing on a hard mask)
        kinds = [s[0] for s in me.steps({"feather": 50, "hardness": 50, "shift": 50}, 1000)]
        self.assertEqual(kinds, ["blur", "table", "blur", "table"])

    def test_feather_grows_with_the_value_and_the_mask(self):
        small = me.steps({"feather": 20}, 1000)[0]
        big = me.steps({"feather": 100}, 1000)[0]
        bigger_mask = me.steps({"feather": 20}, 4000)[0]
        self.assertEqual(small[0], "blur")
        self.assertLess(small[1], big[1])
        self.assertLess(small[1], bigger_mask[1])
        self.assertGreaterEqual(me.steps({"feather": 1}, 50)[0][1], 2)  # never below Qt's 2

    def test_out_of_range(self):
        for values in ({"feather": -1}, {"hardness": 101}, {"shift": 101}, {"other": 1}):
            with self.assertRaises(ValueError):
                me.steps(values, 1000)


class TablesTest(unittest.TestCase):
    def test_hardness_steepens_around_the_middle(self):
        table = me.hardness_table(100)
        self.assertEqual(len(table), 256)
        self.assertEqual((table[0], table[255]), (0, 255))
        self.assertEqual(table[100], 0)  # the soft part of the edge is gone
        self.assertEqual(table[160], 255)
        self.assertEqual(me.hardness_table(0), bytes(range(256)))
        half = me.hardness_table(50)
        self.assertTrue(table[110] <= half[110] < 110)
        self.assertEqual(list(half), sorted(half))  # never turns an edge inside out

    def test_grow_and_shrink(self):
        grow, shrink = me.shift_table(50), me.shift_table(-50)
        self.assertEqual((grow[0], shrink[0]), (0, 0))
        self.assertEqual((grow[255], shrink[255]), (255, 255))
        self.assertEqual(grow[64], 255)  # a little covered after the blur: inside
        self.assertEqual(shrink[192], 0)  # not almost fully covered: outside
        self.assertEqual(list(grow), sorted(grow))
        self.assertEqual(list(shrink), sorted(shrink))
        self.assertEqual(me.steps({"shift": -50}, 1000)[1], ("table", shrink))


if __name__ == "__main__":
    unittest.main()


class FollowTest(unittest.TestCase):
    """Follow the photo: BiRefNet's alpha takes over in the band around the mask's edge (where
    the blurred mask is neither fully in nor fully out); the core and the far outside stay."""

    def test_the_band_takes_the_alpha_and_the_rest_stays(self):
        base = bytes([255, 255, 255, 0, 0, 0])
        near = bytes([255, 200, 150, 100, 50, 0])  # the blurred mask: a band in the middle
        alpha = bytes([250, 240, 30, 220, 10, 5])
        self.assertEqual(list(me.follow(base, near, alpha)), [255, 240, 30, 220, 10, 0])

    def test_a_mask_of_the_background_takes_the_alpha_inverted(self):
        # BiRefNet finds the salient object; when the mask is what surrounds it (a sky), the
        # inverted alpha agrees with the mask, so it is used
        base = bytes([255, 255, 0, 0])
        near = bytes([255, 180, 70, 0])
        alpha = bytes([0, 20, 240, 255])
        self.assertEqual(list(me.follow(base, near, alpha)), [255, 235, 15, 0])

    def test_no_band_leaves_the_mask(self):
        base = bytes([255, 0])
        self.assertEqual(me.follow(base, base, bytes([0, 255])), base)

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            me.follow(bytes([1, 2]), bytes([1]), bytes([1, 2]))

    def test_the_band_grows_with_the_mask(self):
        self.assertEqual(me.follow_band(1000), 20)
        self.assertEqual(me.follow_band(50), me.MIN_BLUR)


class CropBoxTest(unittest.TestCase):
    """Follow the photo looks only around the mask: its box grown by a share of its size."""

    def test_the_box_around_the_mask_grown_and_kept_inside(self):
        mask = bytearray(10 * 10)
        for y in range(3, 6):
            for x in range(2, 5):
                mask[y * 10 + x] = 255
        self.assertEqual(me.crop_box(bytes(mask), 10, 10, grow=1.0), (0, 0, 8, 9))
        self.assertEqual(me.crop_box(bytes(mask), 10, 10, grow=0), (2, 3, 3, 3))

    def test_an_empty_mask_has_no_box(self):
        self.assertIsNone(me.crop_box(bytes(100), 10, 10))
