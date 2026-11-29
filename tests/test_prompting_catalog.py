import unittest

from krita_atelier import catalog
from krita_atelier.prompting.enhancer import TECHNIQUES, enhance

PROMPT = "a bull in an arena"


class EnhanceCatalogIdsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = catalog.load()

    def test_artist_adds_phrase_and_style_of_name(self):
        result = enhance(PROMPT, style="painting", techniques=[("salvador_dali", 1.0)])
        dali = self.cat.artists["salvador_dali"]
        self.assertIn(dali.phrase, result.positive)
        self.assertIn("in the style of Salvador Dalí", result.positive)
        self.assertTrue(result.positive.startswith(PROMPT))
        self.assertIn("fine art painting", result.positive)

    def test_facet_adds_phrase_and_artist_with_facet_name(self):
        result = enhance(PROMPT, style="painting", techniques=[("pablo_picasso:tauromaquia", 1.0)])
        facet = self.cat.facets["pablo_picasso:tauromaquia"]
        self.assertIn(facet.phrase, result.positive)
        self.assertIn(f"in the style of Pablo Picasso, {facet.name}", result.positive)

    def test_style_adds_only_its_phrase(self):
        result = enhance(PROMPT, style="painting", techniques=[("surrealism", 1.0)])
        surrealism = self.cat.styles["surrealism"]
        self.assertIn(surrealism.phrase, result.positive)
        self.assertNotIn("in the style of", result.positive)

    def test_weights_use_prompt_weight_syntax(self):
        result = enhance(PROMPT, style="painting",
                         techniques=[("roberto_matta", 1.3), ("cubism", 0.7), ("pablo_picasso:blue_period", 0.9)])
        self.assertIn(f"({self.cat.artists['roberto_matta'].phrase}:1.3)", result.positive)
        self.assertIn(f"({self.cat.styles['cubism'].phrase}:0.7)", result.positive)
        self.assertIn(f"({self.cat.facets['pablo_picasso:blue_period'].phrase}:0.9)", result.positive)
        self.assertIn("in the style of Roberto Matta", result.positive)

    def test_legacy_keys_mixed_with_catalog_ids(self):
        result = enhance(PROMPT, style="painting", techniques=[("oil_impasto", 1.2), ("fauvism", 1.0)])
        self.assertIn(f"({TECHNIQUES['oil_impasto'].phrase}:1.2)", result.positive)
        self.assertIn("in the style of Vincent van Gogh", result.positive)
        self.assertIn(self.cat.styles["fauvism"].phrase, result.positive)

    def test_legacy_output_is_unchanged(self):
        result = enhance("a harbor", style="painting", techniques=[("glazing", 1.0), ("watercolor", 0.6)])
        self.assertEqual(
            result.positive,
            "a harbor, old master oil glazing, warm luminous layers, rich shadows, in the style of Rembrandt, "
            "(loose watercolor washes, soft bleeding edges, paper texture:0.6), in the style of J. M. W. Turner, "
            "fine art painting, masterpiece, rich color harmony")
        self.assertEqual(len(TECHNIQUES), 8)

    def test_unknown_ids_raise_key_error(self):
        for bad in ("crayon_party", "pablo_picasso:no_such_facet", "nobody:blue_period"):
            with self.assertRaises(KeyError):
                enhance(PROMPT, style="painting", techniques=[(bad, 1.0)])

    def test_photo_style_ignores_techniques_as_before(self):
        result = enhance(PROMPT, style="photo", techniques=[("salvador_dali", 1.0)])
        self.assertNotIn("Dalí", result.positive)


if __name__ == "__main__":
    unittest.main()
