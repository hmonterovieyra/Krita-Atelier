"""Object Transfer's pure part: where an object cut from a reference goes in the picture."""
import unittest

from krita_atelier.workbench import transfer as tf


class PlacementTest(unittest.TestCase):
    def test_inside_a_box_it_fits_standing_on_its_bottom_centred(self):
        # a tall object (100 x 200) in a wide box (300 x 100): as tall as the box
        self.assertEqual(tf.placement(100, 200, 1000, 800, box=(100, 500, 300, 100)),
                         (225, 500, 50, 100))
        # a wide object in a tall box: as wide as the box, on its bottom
        self.assertEqual(tf.placement(400, 100, 1000, 800, box=(0, 0, 200, 400)),
                         (0, 350, 200, 50))

    def test_a_box_may_make_it_larger(self):
        self.assertEqual(tf.placement(10, 10, 1000, 800, box=(0, 0, 100, 100)), (0, 0, 100, 100))

    def test_without_a_box_it_stands_low_in_the_middle_at_most_its_own_size(self):
        # 40 % of the picture's height at most, 80 % of its width at most, never larger
        self.assertEqual(tf.placement(200, 400, 1000, 1000), (400, 500, 200, 400))
        self.assertEqual(tf.placement(50, 50, 1000, 1000), (475, 850, 50, 50))
        self.assertEqual(tf.placement(4000, 100, 1000, 1000), (100, 880, 800, 20))

    def test_refuses_an_empty_object_or_picture(self):
        for args in ((0, 10, 100, 100), (10, 10, 0, 100)):
            with self.assertRaises(ValueError):
                tf.placement(*args)
        with self.assertRaises(ValueError):
            tf.placement(10, 10, 100, 100, box=(0, 0, 0, 5))


if __name__ == "__main__":
    unittest.main()
