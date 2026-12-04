"""The who mark's strokes grouped into one box per thing pointed at (workbench.strokes)."""
import unittest

from krita_atelier.workbench import strokes


def mask(width, height, rects):
    data = bytearray(width * height)
    for x, y, w, h in rects:
        for row in range(y, y + h):
            data[row * width + x:row * width + x + w] = b"\xff" * w
    return bytes(data)


def contains(outer, inner):
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return ox <= ix and oy <= iy and ix + iw <= ox + ow and iy + ih <= oy + oh


class StrokeBoxesTest(unittest.TestCase):
    def test_strokes_far_apart_are_one_box_each_left_to_right(self):
        rects = [(300, 40, 20, 5), (10, 40, 20, 5)]
        boxes = strokes.stroke_boxes(mask(400, 100, rects), 400, 100)
        self.assertEqual(len(boxes), 2)
        self.assertTrue(contains(boxes[0], rects[1]) and contains(boxes[1], rects[0]), boxes)
        for box in boxes:
            self.assertLess(box[2], 40)  # about the stroke, not the picture

    def test_strokes_close_together_point_at_one_thing(self):
        rects = [(100, 40, 20, 5), (124, 48, 20, 5)]
        boxes = strokes.stroke_boxes(mask(400, 100, rects), 400, 100)
        self.assertEqual(len(boxes), 1)
        self.assertTrue(all(contains(boxes[0], r) for r in rects), boxes)

    def test_no_stroke_no_box(self):
        self.assertEqual(strokes.stroke_boxes(bytes(400 * 100), 400, 100), [])

    def test_a_wrong_size_says_so(self):
        with self.assertRaises(ValueError):
            strokes.stroke_boxes(bytes(10), 400, 100)


if __name__ == "__main__":
    unittest.main()
