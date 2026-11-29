import unittest

from krita_atelier.prompting import klein_text as kt


class MarkedInstructionsTest(unittest.TestCase):
    """Klein follows plain instructions that name the thing; it ignores a mark painted on a second
    image (checked on real images), so the crop is centred on the mark and the mask keeps only it."""

    def test_each_marked_operation_is_a_plain_instruction_that_keeps_the_rest(self):
        texts = {
            "remove": kt.marked_instruction("remove", "the fox"),
            "replace": kt.marked_instruction("replace", "a snowy owl"),
            "modify": kt.marked_instruction("modify", "make the shirt red"),
            "add": kt.marked_instruction("add", "a small red lantern"),
        }
        for kind, text in texts.items():
            self.assertTrue(text.endswith(kt.KEEP), kind)
            self.assertNotIn("red area", text, kind)
            self.assertNotIn("image 2", text, kind)
        self.assertTrue(texts["remove"].startswith("Remove the fox from the image"))
        self.assertIn("in the center of the image with a snowy owl", texts["replace"])
        self.assertTrue(texts["modify"].startswith("make the shirt red."))
        self.assertIn("Add a small red lantern in the center of the image", texts["add"])

    def test_every_marked_operation_needs_its_text(self):
        for kind in ("remove", "replace", "modify", "add"):
            with self.assertRaises(ValueError):
                kt.marked_instruction(kind, "  ")

    def test_unknown_kind_raises(self):
        with self.assertRaises(ValueError):
            kt.marked_instruction("paint", "x")


class OtherInstructionsTest(unittest.TestCase):
    def test_style_instruction_keeps_the_picture_and_its_people(self):
        text = kt.style_instruction("watercolor painting, soft washes", "two kids on a beach")
        self.assertIn("watercolor painting, soft washes", text)
        self.assertIn("two kids on a beach", text)
        self.assertIn("Keep the composition", text)
        self.assertNotIn("Description", kt.style_instruction("pop art", ""))

    def test_face_instruction_takes_the_face_of_image_2(self):
        text = kt.face_instruction()
        self.assertIn("image 2", text)
        self.assertIn("image 1", text)

    def test_create_prompt_appends_the_technique_phrases(self):
        self.assertEqual(kt.create_prompt("  un zorro  en la nieve ", ["watercolor", ""]),
                         "un zorro en la nieve, watercolor")
        self.assertEqual(kt.create_prompt("a fox", []), "a fox")
        with self.assertRaises(ValueError):
            kt.create_prompt(" ", ["watercolor"])


if __name__ == "__main__":
    unittest.main()
