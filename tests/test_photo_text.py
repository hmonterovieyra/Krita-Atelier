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

    def test_klein_keeps_what_people_wear_or_do_not_wear(self):
        # it dressed the nude figures of a drawing while turning it into a photo
        text = klein_text.photo_instruction("")
        self.assertIn("Keep exactly what each person wears, or does not wear", text)
        self.assertIn("do not add, remove or change clothing", text)

    def test_the_sdxl_prompt_does_not_name_clothing(self):
        # naming clothing in an SDXL prompt brings clothing in
        positive, negative = photo_text.photo_prompt("")
        for word in ("cloth", "dress", "wear", "nude", "naked"):
            self.assertNotIn(word, positive.lower())
            self.assertNotIn(word, negative.lower())

    def test_a_description_is_named(self):
        self.assertIn("It shows a red car.", klein_text.photo_instruction(" a red car "))

    def test_an_instruction_written_as_the_description_is_kept_as_an_instruction(self):
        # seen in real use: "It shows Remove the vehicles, keeping the rest of the scene intact."
        text = klein_text.photo_instruction("remove the vehicles, keeping the rest intact")
        self.assertTrue(text.endswith(" Also: remove the vehicles, keeping the rest intact."), text)
        self.assertNotIn("It shows", text)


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


class PhotoPassesTest(unittest.TestCase):
    def test_passes_repeat_the_chosen_model(self):
        self.assertEqual(plan.photo_passes("sdxl", 1, alternate=False), ["sdxl"])
        self.assertEqual(plan.photo_passes("klein", 3, alternate=False), ["klein"] * 3)

    def test_alternating_each_pass_runs_both_models_from_the_chosen_one(self):
        # "5 debieran ser 5 pasadas por SDXL y 5 por KLEIN"
        self.assertEqual(plan.photo_passes("sdxl", 5, alternate=True), ["sdxl", "klein"] * 5)
        self.assertEqual(plan.photo_passes("klein", 2, alternate=True),
                         ["klein", "sdxl", "klein", "sdxl"])

    def test_the_count_and_the_model_are_checked(self):
        low, high = plan.PHOTO_PASSES_RANGE
        self.assertEqual((low, high), (1, 10))
        for bad in (0, 11):
            with self.assertRaises(ValueError):
                plan.photo_passes("sdxl", bad)
        with self.assertRaises(ValueError):
            plan.photo_passes("flux", 2)


if __name__ == "__main__":
    unittest.main()
