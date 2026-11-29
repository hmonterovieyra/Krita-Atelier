"""Back to photo: the texts each engine gets and how the strength becomes SDXL's denoise."""
import unittest

from krita_atelier.operations import plan
from krita_atelier.prompting import klein_text, photo_text


class PhotoPromptTest(unittest.TestCase):
    def test_the_sdxl_prompt_asks_for_a_camera_photo_and_refuses_the_drawn_look(self):
        positive, negative = photo_text.photo_prompt("")
        for word in ("photograph", "camera", "natural light"):
            self.assertIn(word, positive)
        for word in ("painting", "drawing", "illustration", "cartoon", "render"):
            self.assertIn(word, negative)

    def test_a_description_leads_the_prompt(self):
        positive, _ = photo_text.photo_prompt("  a woman on a  beach ")
        self.assertTrue(positive.startswith("a woman on a beach, "), positive)


class KleinPhotoTest(unittest.TestCase):
    def test_the_instruction_keeps_the_composition_and_removes_the_drawn_look(self):
        text = klein_text.photo_instruction("")
        self.assertIn("real photograph", text)
        self.assertIn("Keep the composition", text)
        self.assertIn("painted, drawn or pasted", text)

    def test_a_description_is_named(self):
        self.assertIn("It shows a red car.", klein_text.photo_instruction(" a red car "))


class PhotoStrengthTest(unittest.TestCase):
    def test_strength_becomes_a_denoise_that_keeps_the_picture(self):
        low, high = plan.PHOTO_STRENGTH_RANGE
        self.assertAlmostEqual(plan.photo_denoise(low), 0.2)
        self.assertAlmostEqual(plan.photo_denoise(high), 0.65)
        self.assertLess(plan.photo_denoise(0.3), plan.photo_denoise(0.6))
        self.assertTrue(low <= plan.DEFAULT_PHOTO_STRENGTH <= high)

    def test_strength_outside_the_range_is_refused(self):
        for bad in (0, 1.5, -0.2):
            with self.assertRaises(ValueError):
                plan.photo_denoise(bad)


if __name__ == "__main__":
    unittest.main()
