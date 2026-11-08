"""Green-screen keying on raw RGBA bytes (pure Python, runs inside Krita without numpy)."""
import unittest

from krita_atelier.imaging.key import key_green

GREEN = (40, 180, 60)
BROWN = (120, 80, 40)
W, H = 120, 100
BLOB = (40, 20, 40, 50)  # x, y, w, h of the object
HOLE = (57, 40, 6, 6)  # green hole inside the object
SPECK = (5, 5, 4, 4)  # small separate object that must be dropped


def synthetic():
    data = bytearray(bytes((*GREEN, 255)) * (W * H))

    def paint(rect, rgb):
        x0, y0, w, h = rect
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                i = (y * W + x) * 4
                data[i:i + 3] = bytes(rgb)

    paint(BLOB, BROWN)
    paint(HOLE, GREEN)
    paint(SPECK, BROWN)
    return bytes(data)


def pixel(result, x, y):
    i = (y * W + x) * 4
    return tuple(result.rgba[i:i + 4])


class KeyGreenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = key_green(synthetic(), W, H)

    def test_output_has_same_size(self):
        self.assertEqual(len(self.result.rgba), W * H * 4)

    def test_green_background_becomes_transparent(self):
        self.assertEqual(pixel(self.result, 100, 90)[3], 0)
        self.assertEqual(pixel(self.result, 0, 0)[3], 0)

    def test_object_interior_is_opaque_and_keeps_color(self):
        self.assertEqual(pixel(self.result, 50, 30), (*BROWN, 255))

    def test_small_separate_blob_is_dropped(self):
        self.assertEqual(pixel(self.result, 6, 6)[3], 0)

    def test_hole_inside_object_is_filled_and_despilled(self):
        r, g, b, a = pixel(self.result, 59, 42)
        self.assertEqual(a, 255)
        self.assertLessEqual(g, int(1.02 * max(r, b)))

    def test_edge_is_eroded_one_pixel_with_soft_alpha(self):
        x0, y0, w, h = BLOB
        self.assertEqual(pixel(self.result, x0, 30)[3], 0)  # eroded 1 px
        self.assertTrue(0 < pixel(self.result, x0 + 1, 30)[3] < 255)  # soft edge
        self.assertEqual(pixel(self.result, x0 + 3, 30)[3], 255)

    def test_bbox_is_the_kept_object(self):
        x0, y0, w, h = BLOB
        self.assertEqual(self.result.bbox, (x0 + 1, y0 + 1, w - 2, h - 2))

    def test_dark_pixels_are_background(self):
        data = bytearray(bytes((*GREEN, 255)) * (W * H))
        for y in range(20, 70):
            for x in range(40, 80):
                i = (y * W + x) * 4
                data[i:i + 3] = bytes(BROWN)
        for x in range(0, W):  # near-black line and dark greenish line touching the border
            data[(95 * W + x) * 4:(95 * W + x) * 4 + 3] = bytes((5, 6, 5))
            data[(97 * W + x) * 4:(97 * W + x) * 4 + 3] = bytes((60, 70, 60))
        result = key_green(bytes(data), W, H)
        self.assertEqual(result.bbox, (41, 21, 38, 48))

    def test_all_background_has_no_bbox(self):
        result = key_green(bytes((*GREEN, 255)) * 64, 8, 8)
        self.assertIsNone(result.bbox)
        self.assertEqual(set(result.rgba[3::4]), {0})

    def test_rejects_wrong_buffer_size(self):
        with self.assertRaises(ValueError):
            key_green(b"\x00" * 10, 2, 2)


if __name__ == "__main__":
    unittest.main()
