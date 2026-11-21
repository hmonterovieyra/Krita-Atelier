import unittest

from krita_atelier.prompting import klein_text as kt


class MarkedInstructionsTest(unittest.TestCase):
    def test_each_marked_operation_names_the_red_area_of_image_2_and_keeps_the_rest(self):
        texts = {
            "remove": kt.marked_instruction("remove", ""),
            "replace": kt.marked_instruction("replace", "a vase of tulips"),
            "modify": kt.marked_instruction("modify", "make the shirt red"),
            "add": kt.marked_instruction("add", "a small ferret"),
        }
        for kind, text in texts.items():
            self.assertIn("image 1", text, kind)
            self.assertIn("red area of image 2", text, kind)
            self.assertIn("Keep everything outside it unchanged", text, kind)
        self.assertIn("Remove", texts["remove"])
        self.assertIn("a vase of tulips", texts["replace"])
        self.assertIn("make the shirt red", texts["modify"])
        self.assertIn("a small ferret", texts["add"])

    def test_a_remove_hint_is_added(self):
        self.assertIn("the lamp", kt.marked_instruction("remove", " the lamp "))

    def test_unknown_kind_or_missing_text_raises(self):
        with self.assertRaises(ValueError):
            kt.marked_instruction("paint", "x")
        for kind in ("replace", "modify", "add"):
            with self.assertRaises(ValueError):
                kt.marked_instruction(kind, "  ")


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
