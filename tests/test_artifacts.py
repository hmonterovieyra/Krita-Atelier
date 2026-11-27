"""Smooth artifacts: which pixels are spots on a smooth surface, and the grain put back."""
import unittest

from krita_atelier.imaging import artifacts as art


class TextureTest(unittest.TestCase):
    def test_fine_detail_is_clipped_to_a_share(self):
        self.assertEqual(art.texture_bytes(bytes([0, 1, 2, 4, 200])), bytes([0, 63, 127, 255, 255]))


class SpotsTest(unittest.TestCase):
    def test_a_spot_is_strong_detail_on_a_smooth_surface(self):
        detail = bytes([30, 30, 5, 30])
        texture = bytes([0, 200, 0, 50])
        self.assertEqual(art.spots(detail, texture), bytes([255, 0, 0, 255]))

    def test_the_thresholds_are_strict(self):
        detail = bytes([art.DETAIL_MIN, art.DETAIL_MIN + 1, art.DETAIL_MIN + 1])
        texture = bytes([0, art.TEXTURE_MAX - 1, art.TEXTURE_MAX])
        self.assertEqual(art.spots(detail, texture), bytes([0, 255, 0]))

    def test_only_inside_the_area(self):
        detail, texture = bytes([30] * 3), bytes([0] * 3)
        self.assertEqual(art.spots(detail, texture, bytes([255, 127, 128])), bytes([255, 0, 255]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            art.spots(b"\x00\x00", b"\x00")
        with self.assertRaises(ValueError):
            art.spots(b"\x00", b"\x00", b"\x00\x00")

    def test_empty(self):
        self.assertEqual(art.spots(b"", b""), b"")


class RoughAndUnionTest(unittest.TestCase):
    def test_rough_is_any_visible_detail(self):
        limit = art.SOURCE_DETAIL_MAX
        self.assertLess(limit, art.DETAIL_MIN)  # a line's halo is not a source either
        self.assertEqual(art.rough(bytes([0, limit, limit + 1, 255])), bytes([0, 0, 255, 255]))

    def test_union(self):
        self.assertEqual(art.union(bytes([0, 255, 0]), bytes([0, 0, 255])), bytes([0, 255, 255]))


class GrainTest(unittest.TestCase):
    def test_amount_is_the_median_fine_detail_of_the_smooth_parts(self):
        fine = bytes([2, 3, 3, 9, 60])
        texture = bytes([0, 0, 0, 0, 255])  # the last one is texture: not counted
        self.assertEqual(art.grain_amount(fine, texture), 3)

    def test_no_smooth_part_no_grain(self):
        self.assertEqual(art.grain_amount(bytes([9, 9]), bytes([255, 255])), 0)

    def test_grain_is_grey_around_the_middle_and_repeatable(self):
        grain = art.grain_bytes(2000, 6, seed=3)
        self.assertEqual(len(grain), 2000)
        self.assertEqual((min(grain), max(grain)), (122, 134))
        self.assertAlmostEqual(sum(grain) / len(grain), 128, delta=1)
        self.assertEqual(grain, art.grain_bytes(2000, 6, seed=3))
        self.assertEqual(set(art.grain_bytes(10, 0)), {128})


if __name__ == "__main__":
    unittest.main()
