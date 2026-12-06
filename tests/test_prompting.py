import unittest

from krita_atelier.prompting.enhancer import (TECHNIQUES, detect_language, emphasis, enhance, fix_bare_weights,
                                              restore_emphasis)


class EmphasisTest(unittest.TestCase):
    """(phrase:1.4), (phrase) and ((phrase)) weigh a phrase more (ComfyUI's prompt syntax)."""

    def test_the_weighted_phrases_of_a_text(self):
        self.assertEqual(emphasis("un gato con un (sombrero rojo:1.5) en un jardín"),
                         [("sombrero rojo", 1.5)])
        self.assertEqual(emphasis("mujer, ((ojos verdes)), (luz suave), (fondo:0.7)"),
                         [("ojos verdes", 1.21), ("luz suave", 1.1), ("fondo", 0.7)])
        self.assertEqual(emphasis("a cat"), [])
        self.assertEqual(emphasis(r"a \(literal\) bracket"), [])

    def test_a_weight_is_put_back_on_the_phrase_or_in_front(self):
        self.assertEqual(restore_emphasis("a cat with a red hat", [("red hat", 1.5)]),
                         "a cat with a (red hat:1.5)")
        self.assertEqual(restore_emphasis("a cat with a (red hat:1.5)", [("red hat", 1.5)]),
                         "a cat with a (red hat:1.5)")
        self.assertEqual(restore_emphasis("a cat", [("red hat", 1.3)]), "(red hat:1.3), a cat")
        self.assertEqual(restore_emphasis("a Red Hat", [("red hat", 1.2)]), "a (Red Hat:1.2)")


class BareWeightTest(unittest.TestCase):
    def test_a_weight_written_without_brackets_gets_them(self):
        # the local model wrote "without collar:0.8", which ComfyUI reads as plain text
        self.assertEqual(fix_bare_weights("a dog running, without collar:0.8, beach"),
                         "a dog running, (without collar:0.8), beach")
        self.assertEqual(fix_bare_weights("a (red hat:1.5), 16:9 frame"), "a (red hat:1.5), 16:9 frame")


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


class DetectLanguageTest(unittest.TestCase):
    """detect_language weighs Spanish against English evidence; short fields count too."""

    def test_short_spanish_fields_are_spanish(self):
        for text in ("camisa azul", "el gato gris", "pelo corto rizado", "mirando hacia abajo",
                     "sonrisa triste", "un vestido rojo", "corriendo", "chaqueta de cuero negra"):
            self.assertEqual(detect_language(text), "es", text)

    def test_english_stays_english(self):
        for text in ("a ferret holding playing cards", "blue shirt", "red dress", "cat",
                     "a woman with a red dress on the beach", "looking down", "",
                     "a portrait of Frida Kahlo in Coyoacán", "golden hour, soft light"):
            self.assertEqual(detect_language(text), "en", text)

    def test_mixed_text_follows_the_stronger_side(self):
        self.assertEqual(detect_language("the old cantina with a taco stand on the street"), "en")
        self.assertEqual(detect_language("un gato con un sombrero, cinematic"), "es")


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
