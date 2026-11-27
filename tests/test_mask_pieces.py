"""The pieces a mask was found as (each detection on its own): their names, taking one out of
or back into the mask, and which ones the user touched with the eraser (pure Python)."""
import unittest

from krita_atelier.workbench import mask_pieces as mp


class NamesTest(unittest.TestCase):
    def test_numbered_per_kind_only_when_there_are_several(self):
        self.assertEqual(mp.names(["tree", "grass", "tree", "sky"]),
                         ["tree 1", "grass", "tree 2", "sky"])
        self.assertEqual(mp.names([]), [])


class ToggleTest(unittest.TestCase):
    def test_taking_a_piece_out_keeps_the_rest(self):
        alpha = bytes([255, 255, 255, 0, 128])
        piece = bytes([255, 0, 128, 255, 255])
        self.assertEqual(mp.toggled(alpha, piece, False), bytes([0, 255, 127, 0, 0]))

    def test_putting_it_back_adds_it(self):
        alpha = bytes([0, 255, 127, 0, 0])
        piece = bytes([255, 0, 128, 255, 255])
        self.assertEqual(mp.toggled(alpha, piece, True), bytes([255, 255, 128, 255, 255]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            mp.toggled(bytes(3), bytes(4), True)


class TouchedTest(unittest.TestCase):
    def test_an_erased_pixel_on_the_piece_touches_it(self):
        piece = bytes([0, 255, 255, 0])
        before = bytes([255, 255, 255, 255])
        self.assertTrue(mp.touched(before, bytes([255, 0, 255, 255]), piece))
        self.assertFalse(mp.touched(before, bytes([0, 255, 255, 0]), piece))  # erased beside it
        self.assertFalse(mp.touched(before, bytes([255, 230, 255, 255]), piece))  # barely


if __name__ == "__main__":
    unittest.main()
