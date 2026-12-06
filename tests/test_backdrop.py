"""Background Studio's pure parts: the new background's sources, a gradient, placing a photo
behind the subject, and the tables that give the subject the new background's light."""
import unittest

from krita_atelier.prompting import klein_text as kt
from krita_atelier.workbench import backdrop as bd


def rgba(pixels):
    return bytes(v for r, g, b in pixels for v in (r, g, b, 255))


class SourceTest(unittest.TestCase):
    def test_the_four_sources(self):
        self.assertEqual(bd.SOURCES, ("colour", "gradient", "image", "generated"))

    def test_a_valid_source_of_each_kind_passes(self):
        bd.check(bd.Backdrop("colour", first=(255, 255, 255)))
        bd.check(bd.Backdrop("gradient", first=(10, 20, 30), second=(200, 210, 220)))
        bd.check(bd.Backdrop("image", path="/photos/beach.jpg"))
        bd.check(bd.Backdrop("generated", text="a quiet beach at sunset"))

    def test_refuses_what_cannot_be_made(self):
        for bad in (bd.Backdrop("video"),
                    bd.Backdrop("colour", first=(256, 0, 0)),
                    bd.Backdrop("gradient", first=(0, 0, 0), second=(0, -1, 0)),
                    bd.Backdrop("image", path=" "),
                    bd.Backdrop("generated", text="  ")):
            with self.assertRaises(ValueError, msg=bad):
                bd.check(bad)


class GradientTest(unittest.TestCase):
    def test_top_to_bottom_in_bgra(self):
        data = bd.gradient_bgra(3, 5, (200, 100, 0), (0, 100, 200))
        self.assertEqual(len(data), 3 * 5 * 4)
        self.assertEqual(data[:4], bytes((0, 100, 200, 255)))  # B, G, R, A of the top colour
        self.assertEqual(data[-4:], bytes((200, 100, 0, 255)))  # the bottom colour
        middle = data[2 * 3 * 4:2 * 3 * 4 + 4]
        self.assertEqual(middle, bytes((100, 100, 100, 255)))
        self.assertEqual(set(data[3::4]), {255})

    def test_one_colour_is_a_flat_gradient(self):
        data = bd.gradient_bgra(2, 2, (9, 8, 7), (9, 8, 7))
        self.assertEqual(data, bytes((7, 8, 9, 255)) * 4)

    def test_a_one_row_picture(self):
        self.assertEqual(bd.gradient_bgra(1, 1, (1, 2, 3), (250, 250, 250)), bytes((3, 2, 1, 255)))


class CoverTest(unittest.TestCase):
    def test_covers_the_picture_centred_and_in_proportion(self):
        self.assertEqual(bd.cover_box(100, 50, 100, 100), (-50, 0, 200, 100))
        self.assertEqual(bd.cover_box(400, 400, 200, 100), (0, -50, 200, 200))
        self.assertEqual(bd.cover_box(200, 100, 200, 100), (0, 0, 200, 100))

    def test_refuses_an_empty_photo(self):
        with self.assertRaises(ValueError):
            bd.cover_box(0, 10, 100, 100)


class LightTablesTest(unittest.TestCase):
    """The subject (mask >= 128) takes the colour of the new background in a ring around it."""

    def setUp(self):
        self.w = self.h = 12
        self.mask = bytes(255 if 4 <= x < 8 and 4 <= y < 8 else 0
                          for y in range(self.h) for x in range(self.w))
        self.subject = rgba([(100, 100, 100)] * (self.w * self.h))
        self.background = rgba([(220, 150, 60)] * (self.w * self.h))  # a warm sunset

    def test_the_subject_moves_towards_the_new_background(self):
        tables = bd.light_tables(self.subject, self.background, self.mask, self.w, self.h, 0.5)
        red, green, blue = (table[100] for table in tables)
        self.assertEqual((red, green, blue), (160, 125, 80))

    def test_amount_zero_changes_nothing(self):
        tables = bd.light_tables(self.subject, self.background, self.mask, self.w, self.h, 0)
        self.assertEqual(tables, [bytes(range(256))] * 3)

    def test_none_without_a_subject_or_without_room_around_it(self):
        empty = bytes(self.w * self.h)
        self.assertIsNone(bd.light_tables(self.subject, self.background, empty, self.w, self.h, 1))
        full = bytes([255]) * (self.w * self.h)
        self.assertIsNone(bd.light_tables(self.subject, self.background, full, self.w, self.h, 1))

    def test_sizes_must_agree(self):
        with self.assertRaises(ValueError):
            bd.light_tables(self.subject, self.background[:-4], self.mask, self.w, self.h, 1)


class InstructionTest(unittest.TestCase):
    def test_replaces_only_the_background(self):
        text = kt.background_instruction("a quiet beach at sunset")
        self.assertIn("Replace the background behind the main subject of image 1 with a quiet "
                      "beach at sunset", text)
        for kept in ("pose", "face", "clothes", "edges"):
            self.assertIn(kept, text)

    def test_needs_words(self):
        with self.assertRaises(ValueError):
            kt.background_instruction(" ")


if __name__ == "__main__":
    unittest.main()
