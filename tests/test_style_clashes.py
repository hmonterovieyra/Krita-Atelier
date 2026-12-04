"""Painters and styles: styles that FLUX.2 Klein cannot mix are not offered together. On a real
portrait (seed 7) each of these pairs came out as one of the two styles only: oil impasto +
watercolour, grisaille + fauvism, pixel art + fresco, charcoal + stained glass, photorealism +
cubism."""
import unittest

from krita_atelier.catalog import style_clashes as sc
from krita_atelier import catalog


class StyleClashTest(unittest.TestCase):
    def test_the_pairs_klein_could_not_mix_clash(self):
        for a, b in (("oil_impasto", "watercolor"), ("grisaille", "fauvism"),
                     ("pixel_art", "fresco"), ("charcoal", "stained_glass"),
                     ("photorealism", "cubism")):
            self.assertTrue(sc.clash(a, b), (a, b))
            self.assertTrue(sc.clash(b, a), (b, a))

    def test_styles_that_go_together_do_not_clash(self):
        for a, b in (("oil_impasto", "chiaroscuro"), ("watercolor", "ink_drawing"),
                     ("charcoal", "pastel"), ("impressionism", "oil_impasto"),
                     ("cubism", "fauvism"), ("oil_impasto", "oil_impasto")):
            self.assertFalse(sc.clash(a, b), (a, b))

    def test_painters_bring_their_hand_and_never_clash(self):
        self.assertFalse(sc.clash("vincent_van_gogh", "watercolor"))
        self.assertFalse(sc.clash("rembrandt", "pixel_art"))

    def test_the_first_clash_with_the_chosen_ones_is_named(self):
        self.assertEqual(sc.first_clash("watercolor", ["chiaroscuro", "oil_impasto"]),
                         "oil_impasto")
        self.assertIsNone(sc.first_clash("chiaroscuro", ["oil_impasto", "watercolor"]))

    def test_every_style_in_the_table_exists(self):
        styles = set(catalog.load().styles)
        for group in sc.GROUPS.values():
            for side in group:
                self.assertTrue(set(side) <= styles, set(side) - styles)


if __name__ == "__main__":
    unittest.main()
