"""Humanize's instruction (workbench.humanize): the percentage adds concrete changes in order, each
aspect can be switched off, animals and objects have their own words (checked on real images)."""
import unittest

from krita_atelier.workbench import humanize as hz


class LadderTest(unittest.TestCase):
    def test_the_percentage_adds_the_aspects_in_order(self):
        self.assertEqual(hz.ASPECTS, ("eyes", "expression", "face", "limbs", "posture",
                                      "proportions", "skin", "clothing"))
        self.assertEqual(hz.included(5, "animal"), [])
        self.assertEqual(hz.included(25, "animal"), ["eyes", "expression"])
        self.assertEqual(hz.included(50, "animal"), ["eyes", "expression", "face", "limbs"])
        self.assertEqual(hz.included(75, "animal"),
                         ["eyes", "expression", "face", "limbs", "posture"])
        self.assertEqual(hz.included(100, "animal"), list(hz.ASPECTS))

    def test_a_switched_off_aspect_is_left_out(self):
        self.assertEqual(hz.included(100, "animal", enabled=("eyes", "limbs", "clothing")),
                         ["eyes", "limbs", "clothing"])

    def test_an_object_has_no_skin(self):
        self.assertNotIn("skin", hz.included(100, "object"))
        self.assertEqual(hz.included(100, "object"),
                         [a for a in hz.ASPECTS if a != "skin"])

    def test_wrong_values_say_so(self):
        for percent in (-1, 101, 2.5):
            with self.assertRaises(ValueError):
                hz.included(percent, "animal")
        with self.assertRaises(ValueError):
            hz.included(50, "plant")
        with self.assertRaises(ValueError):
            hz.included(50, "animal", enabled=("wings",))


class InstructionTest(unittest.TestCase):
    def test_a_little_humanizing_changes_only_the_eyes_and_the_smile(self):
        text = hz.instruction("cat", "animal", 25)
        self.assertTrue(text.startswith("Change the cat's eyes into human eyes with eyebrows."),
                        text)
        self.assertIn("Give the cat a human smile.", text)
        self.assertNotIn("hands", text)
        self.assertNotIn("keeps its", text)  # "keep" words stopped the small changes
        self.assertTrue(text.endswith("Keep the background and the light unchanged."), text)

    def test_half_way_names_a_half_human_character_with_raised_hands(self):
        # the separate sentences hardly changed a real cat at 50 %; one named result did (L11)
        text = hz.instruction("cat", "animal", 50)
        self.assertTrue(text.startswith("Turn the cat into a half-human cat character: human eyes "
                                        "with eyebrows, a human smile, a human-like face with a "
                                        "human nose and mouth and human arms with hands with five "
                                        "fingers in place of its front legs, the hands raised and "
                                        "clearly visible."), text)
        self.assertNotIn("upright", text)
        self.assertTrue(text.endswith("Keep the background and the light unchanged."), text)

    def test_more_humanizing_stands_the_character_upright(self):
        text = hz.instruction("cat", "animal", 75)
        self.assertTrue(text.startswith("Turn the cat into an anthropomorphic cat character "
                                        "standing upright on its hind legs like a person, its body "
                                        "vertical: human eyes"), text)
        self.assertIn("human arms with hands with five fingers", text)
        self.assertIn("It keeps its fur and colours, its ears and its tail.", text)
        self.assertNotIn("clothes", text)

    def test_the_traits_to_keep_are_the_user_s(self):
        text = hz.instruction("dog", "animal", 100, keep=("ears",))
        self.assertIn("It keeps its ears.", text)
        self.assertIn("simple everyday clothes", text)
        self.assertIn("human skin", text)
        self.assertNotIn("It keeps", hz.instruction("dog", "animal", 100, keep=()))

    def test_an_object_gets_object_words_and_stays_itself(self):
        text = hz.instruction("teapot", "object", 50)
        self.assertIn("two eyes", text)
        self.assertIn("two arms with hands coming out of its sides", text)
        self.assertIn("It stays the same teapot, made of the same material and colours.", text)
        for animal_word in ("fur", "tail", "paws", "ears"):
            self.assertNotIn(animal_word, text)  # they turned the teapot into a cat

    def test_nothing_to_change_says_so(self):
        with self.assertRaises(ValueError):
            hz.instruction("cat", "animal", 5)
        with self.assertRaises(ValueError):
            hz.instruction("cat", "animal", 100, enabled=())
        with self.assertRaises(ValueError):
            hz.instruction("  ", "animal", 50)
        with self.assertRaises(ValueError):
            hz.instruction("cat", "animal", 50, keep=("wings",))

    def test_the_summary_lists_what_this_level_changes(self):
        self.assertEqual(hz.included(50, "object", enabled=("face", "clothing")), ["face"])


class SharedSubjectTest(unittest.TestCase):
    """The names the vision model gave each marked thing, as the one word Humanize looks for."""

    def test_the_same_name_is_the_subject(self):
        self.assertEqual(hz.shared_subject(["Cat", " the cat. "]), "cat")

    def test_names_that_share_the_kind_keep_the_kind(self):
        self.assertEqual(hz.shared_subject(["orange cat", "grey cat"]), "cat")

    def test_different_kinds_have_no_shared_subject(self):
        self.assertIsNone(hz.shared_subject(["cat", "teapot"]))
        self.assertIsNone(hz.shared_subject([]))
        self.assertIsNone(hz.shared_subject(["", "  "]))


if __name__ == "__main__":
    unittest.main()
