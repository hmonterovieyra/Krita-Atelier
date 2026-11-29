import unittest

from krita_atelier.prompting.enhancer import TECHNIQUES, enhance


class EnhancePhotoTest(unittest.TestCase):
    def test_keeps_user_subject_first_and_adds_photo_quality(self):
        result = enhance("a cat playing cards with a dog")
        self.assertTrue(result.positive.startswith("a cat playing cards with a dog"))
        self.assertIn("photorealistic", result.positive)
        self.assertIn("sharp focus", result.positive)

    def test_negative_prompt_rejects_common_defects(self):
        result = enhance("a cat")
        for term in ("blurry", "deformed", "watermark", "text"):
            self.assertIn(term, result.negative)

    def test_does_not_duplicate_terms_the_user_already_wrote(self):
        result = enhance("portrait, Sharp Focus, photorealistic")
        self.assertEqual(result.positive.lower().count("sharp focus"), 1)
        self.assertEqual(result.positive.lower().count("photorealistic"), 1)

    def test_empty_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            enhance("   ")


class EnhanceLanguageTest(unittest.TestCase):
    def test_spanish_prompt_is_flagged_and_kept(self):
        result = enhance("un gato jugando a las cartas con un perro")
        self.assertEqual(result.language, "es")
        self.assertIn("prompt_not_english", result.warnings)
        self.assertIn("un gato jugando a las cartas con un perro", result.positive)

    def test_english_prompt_has_no_warning(self):
        result = enhance("a ferret holding playing cards")
        self.assertEqual(result.language, "en")
        self.assertEqual(result.warnings, [])


class EnhancePaintingTest(unittest.TestCase):
    def test_painting_uses_technique_and_painter_instead_of_photo_terms(self):
        result = enhance("a lighthouse in a storm", style="painting", techniques=[("oil_impasto", 1.0)])
        self.assertIn(TECHNIQUES["oil_impasto"].phrase, result.positive)
        self.assertIn("Vincent van Gogh", result.positive)
        self.assertNotIn("photorealistic", result.positive)
        self.assertIn("photo", result.negative)

    def test_weighted_mix_of_techniques(self):
        result = enhance("a harbor", style="painting",
                         techniques=[("oil_impasto", 1.2), ("watercolor", 0.6)])
        self.assertIn(f"({TECHNIQUES['oil_impasto'].phrase}:1.2)", result.positive)
        self.assertIn(f"({TECHNIQUES['watercolor'].phrase}:0.6)", result.positive)

    def test_unknown_technique_is_rejected(self):
        with self.assertRaises(KeyError):
            enhance("a harbor", style="painting", techniques=[("crayon_party", 1.0)])

    def test_unknown_style_is_rejected(self):
        with self.assertRaises(ValueError):
            enhance("a harbor", style="sculpture")


if __name__ == "__main__":
    unittest.main()
