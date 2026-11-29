"""Points for SAM painted on a layer: each green dot a point to take in, each red dot a point to
leave out, found as the centre of each dot, then scaled to the image SAM sees (pure Python)."""
import json
import unittest

from krita_atelier.workbench import mask_points as mpt


def layer(width, height, dots):
    """BGRA bytes of a transparent layer with square dots: [(x, y, side, (r, g, b))]."""
    data = bytearray(width * height * 4)
    for x0, y0, side, (r, g, b) in dots:
        for y in range(y0, y0 + side):
            for x in range(x0, x0 + side):
                i = (y * width + x) * 4
                data[i:i + 4] = bytes([b, g, r, 255])
    return bytes(data)


def near(test, points, expected):
    test.assertEqual(len(points), len(expected), points)
    for (x, y), (ex, ey) in zip(points, expected):
        test.assertTrue(abs(x - ex) <= 0.5 and abs(y - ey) <= 0.5, (points, expected))


class DotsTest(unittest.TestCase):
    def test_green_dots_take_in_and_red_dots_leave_out(self):
        data = layer(100, 60, [(10, 10, 6, mpt.POSITIVE), (70, 40, 6, mpt.NEGATIVE),
                               (40, 20, 4, mpt.POSITIVE)])
        positive, negative = mpt.dots(data, 100, 60)
        near(self, sorted(positive), [(12.5, 12.5), (41.5, 21.5)])  # each dot's middle
        near(self, negative, [(72.5, 42.5)])

    def test_an_empty_layer_has_no_points(self):
        self.assertEqual(mpt.dots(bytes(40 * 30 * 4), 40, 30), ([], []))

    def test_a_large_layer_is_read_on_a_grid_and_finds_every_dot(self):
        # a 4000 px photo: the layer is sampled, not read pixel by pixel
        width, height = 4000, 600
        data = layer(width, height, [(1000, 300, 40, mpt.POSITIVE), (3000, 100, 40, mpt.NEGATIVE)])
        positive, negative = mpt.dots(data, width, height)
        self.assertEqual(len(positive), 1)
        self.assertEqual(len(negative), 1)
        (px, py), = positive
        self.assertTrue(abs(px - 1020) <= 8 and abs(py - 320) <= 8, positive)

    def test_faint_paint_is_not_a_dot(self):
        data = bytearray(layer(20, 20, [(5, 5, 4, mpt.POSITIVE)]))
        for i in range(3, len(data), 4):
            data[i] = min(data[i], 60)
        self.assertEqual(mpt.dots(bytes(data), 20, 20), ([], []))


class CoordsTest(unittest.TestCase):
    def test_points_are_scaled_to_the_image_sam_sees_as_json(self):
        coords = json.loads(mpt.coords([(100, 50), (3, 7)], (0.5, 0.25)))
        self.assertEqual(coords, [{"x": 50, "y": 12}, {"x": 2, "y": 2}])


if __name__ == "__main__":
    unittest.main()
