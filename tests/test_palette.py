import unittest

from krita_atelier.prompting import palette


class DominantColorsTest(unittest.TestCase):
    def test_the_most_common_colors_come_first(self):
        pixels = [(200, 30, 30)] * 60 + [(20, 40, 200)] * 30 + [(250, 250, 245)] * 10
        colors = palette.dominant_colors(pixels, count=3)
        self.assertEqual(len(colors), 3)
        self.assertEqual([palette.color_name(c) for c in colors], ["red", "blue", "white"])

    def test_near_shades_count_as_one_color(self):
        pixels = [(200, 30, 30), (205, 35, 28), (198, 28, 33)] * 20 + [(20, 40, 200)] * 10
        self.assertEqual([palette.color_name(c) for c in palette.dominant_colors(pixels, count=5)],
                         ["red", "blue"])

    def test_transparent_pixels_are_ignored(self):
        pixels = [(0, 0, 0, 0)] * 90 + [(30, 160, 60, 255)] * 10
        self.assertEqual([palette.color_name(c) for c in palette.dominant_colors(pixels)], ["green"])

    def test_no_pixels_no_colors(self):
        self.assertEqual(palette.dominant_colors([]), [])


class PalettePhraseTest(unittest.TestCase):
    def test_names_are_listed_once_with_the_weight(self):
        colors = [(200, 30, 30), (190, 20, 25), (20, 40, 200)]
        self.assertEqual(palette.palette_phrase(colors, 1.2), "(color palette of red, blue:1.2)")

    def test_weight_one_has_no_weight_syntax(self):
        self.assertEqual(palette.palette_phrase([(20, 40, 200)], 1.0), "color palette of blue")

    def test_zero_weight_or_no_colors_adds_nothing(self):
        self.assertEqual(palette.palette_phrase([(20, 40, 200)], 0), "")
        self.assertEqual(palette.palette_phrase([], 1.0), "")

    def test_with_phrases_appends_to_a_prompt(self):
        self.assertEqual(palette.with_phrases("a cat", ["color palette of blue", "", "misty"]),
                         "a cat, color palette of blue, misty")
        self.assertEqual(palette.with_phrases("a cat", []), "a cat")


if __name__ == "__main__":
    unittest.main()
