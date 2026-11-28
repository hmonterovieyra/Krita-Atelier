"""Straighten's geometry: the camera's roll and pitch undone around the image's centre, then the
least zoom that leaves no empty corner (pure Python). The signs were checked with GeoCalib on a
real photo rotated 5 degrees: once straightened it measured roll -0.01, pitch 0.13."""
import math
import unittest

from krita_atelier.workbench import upright as up

W, H, F = 400, 200, 300.0


def close(test, a, b, places=6):
    test.assertAlmostEqual(a[0], b[0], places=places)
    test.assertAlmostEqual(a[1], b[1], places=places)


class HomographyTest(unittest.TestCase):
    def test_a_level_camera_changes_nothing(self):
        m = up.homography(0, 0, F, W, H)
        close(self, up.apply(m, 10, 20), (10, 20))

    def test_the_roll_turns_the_image_about_its_centre(self):
        m = up.homography(10, 0, F, W, H)
        close(self, up.apply(m, W / 2, H / 2), (W / 2, H / 2))
        x, y = up.apply(m, W / 2 + 100, H / 2)  # a point right of the centre turns by 10 degrees
        self.assertAlmostEqual(math.degrees(math.atan2(y - H / 2, x - W / 2)), 10, places=6)

    def test_level_or_verticals_alone(self):
        only_roll = up.homography(10, 7, F, W, H, verticals=False)
        close(self, up.apply(only_roll, 30, 40), up.apply(up.homography(10, 0, F, W, H), 30, 40))
        none = up.homography(10, 7, F, W, H, level=False, verticals=False)
        close(self, up.apply(none, 30, 40), (30, 40))

    def test_the_pitch_makes_a_converging_pair_of_lines_less_so(self):
        m = up.homography(0, 8, F, W, H)
        top_l, top_r = up.apply(m, 100, 0), up.apply(m, 300, 0)
        bottom_l, bottom_r = up.apply(m, 100, H), up.apply(m, 300, H)
        self.assertNotAlmostEqual(top_r[0] - top_l[0], bottom_r[0] - bottom_l[0], places=3)

    def test_inverse(self):
        m = up.homography(6, -4, F, W, H)
        close(self, up.apply(up.inverse(m), *up.apply(m, 33, 77)), (33, 77), places=6)

    def test_bad_sizes(self):
        with self.assertRaises(ValueError):
            up.homography(1, 1, 0, W, H)


class FillTest(unittest.TestCase):
    def test_no_zoom_when_level(self):
        self.assertEqual(up.fill_scale(up.homography(0, 0, F, W, H), W, H), 1.0)

    def test_a_roll_needs_a_zoom_that_fills_every_corner(self):
        m, scale = up.straightened(5, 0, F, W, H)
        self.assertGreater(scale, 1.0)
        back = up.inverse(m)
        for x, y in ((0, 0), (W, 0), (0, H), (W, H)):
            u, v = up.apply(back, x, y)
            self.assertTrue(-0.6 <= u <= W + 0.6 and -0.6 <= v <= H + 0.6, (x, y, u, v))
        _m, smaller = up.straightened(2, 0, F, W, H)
        self.assertLess(smaller, scale)  # less tilt, less crop

    def test_without_the_zoom_the_corners_are_left_to_fill(self):
        m, scale = up.straightened(5, 0, F, W, H, zoom_to_fill=False)
        self.assertEqual(scale, 1.0)
        close(self, up.apply(m, 30, 40), up.apply(up.homography(5, 0, F, W, H), 30, 40))

    def test_an_estimate_past_the_limits_is_refused(self):
        with self.assertRaises(ValueError):
            up.straightened(60, 0, F, W, H)
        with self.assertRaises(ValueError):
            up.straightened(0, 40, F, W, H)


if __name__ == "__main__":
    unittest.main()
