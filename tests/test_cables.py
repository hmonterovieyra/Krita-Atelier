"""Cables SAM misses, found without a model: dark thin lines over a light background (the sky),
kept when long; pure Python on one byte per pixel."""
import unittest

from krita_atelier.workbench import cables


def plane(width, height, value):
    return bytearray([value] * (width * height))


class RidgesTest(unittest.TestCase):
    def test_dark_on_light_is_a_candidate_dark_on_dark_is_not(self):
        gray = bytes([200, 120, 200, 60, 40, 60])
        local = bytes([200, 190, 200, 60, 70, 60])  # the light sky around, a dark wall around
        self.assertEqual(cables.ridges(gray, local), bytes([0, 255, 0, 0, 0, 0]))

    def test_a_faint_line_is_not_a_candidate(self):
        self.assertEqual(cables.ridges(bytes([185]), bytes([200])), bytes([0]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            cables.ridges(bytes(2), bytes(3))


class LongPartsTest(unittest.TestCase):
    def test_long_lines_stay_and_specks_go(self):
        w, h = 60, 20
        mask = plane(w, h, 0)
        for x in range(5, 55):  # a line 50 px long, crossing the sky
            mask[(10 + x // 25) * w + x] = 255
        for y, x in ((2, 2), (2, 3), (3, 2)):  # a speck
            mask[y * w + x] = 255
        kept, parts = cables.long_parts(bytes(mask), w, h, 30)
        self.assertEqual(kept[2 * w + 2], 0)
        self.assertEqual(kept[10 * w + 6], 255)
        self.assertEqual(len(parts), 1)
        (x, y, bw, bh), = parts
        self.assertEqual((x, bw), (5, 50))

    def test_a_diagonal_line_is_one_part(self):
        w = h = 40
        mask = plane(w, h, 0)
        for i in range(35):
            mask[i * w + i] = 255  # touching only by corners
        _kept, parts = cables.long_parts(bytes(mask), w, h, 30)
        self.assertEqual(len(parts), 1)


if __name__ == "__main__":
    unittest.main()
