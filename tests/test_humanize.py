"""Humanize's instruction (workbench.humanize): the ticked traits change at the chosen strength,
each trait in concrete words per level, animals and objects with their own words, and the
picture's style named (checked on real images)."""
import unittest

from krita_atelier.workbench import humanize as hz


class TraitsTest(unittest.TestCase):
    def test_the_ticked_traits_change_in_their_order(self):
        self.assertEqual(hz.ASPECTS, ("eyes", "expression", "face", "limbs", "legs", "posture",
                                      "proportions", "skin", "clothing"))
        self.assertEqual(hz.DEFAULT_ASPECTS, ("eyes", "expression", "face", "limbs"))
        self.assertEqual(hz.chosen("animal", ("clothing", "eyes", "limbs")),
                         ["eyes", "limbs", "clothing"])

    def test_an_object_has_no_skin(self):
        self.assertEqual(hz.chosen("object", hz.ASPECTS),
                         [a for a in hz.ASPECTS if a not in ("skin", "legs")])

    def test_the_strength_has_four_levels(self):
        self.assertEqual([hz.level(s) for s in (1, 25, 26, 50, 51, 75, 76, 100)],
                         [1, 1, 2, 2, 3, 3, 4, 4])

    def test_wrong_values_say_so(self):
        for strength in (0, 101, 2.5, True):
            with self.assertRaises(ValueError):
                hz.level(strength)
        with self.assertRaises(ValueError):
            hz.chosen("plant", hz.ASPECTS)
        with self.assertRaises(ValueError):
            hz.chosen("animal", ("wings",))


class InstructionTest(unittest.TestCase):
    def test_a_low_strength_gives_few_small_human_touches(self):
        text = hz.instruction("cat", "animal", 20)
        self.assertEqual(text, "Give the cat a few human touches: slightly rounder, more expressive "
                               "eyes, a faint smile, a slightly flatter muzzle and front paws with "
                               "longer, finger-like toes. " + hz.END)

    def test_the_same_traits_grow_stronger_with_the_strength(self):
        # degree words alone ("half human", "strongly") changed nothing between 50 and 100 % on
        # a real cat; the trait itself has to change (2026-12-04)
        self.assertTrue(hz.instruction("cat", "animal", 50).startswith(
            "Give the cat some human traits: human-like eyes with eyebrows, a clear smile, a "
            "small human-like nose and human arms with open human hands with five long fingers "
            "and a thumb in place of its front legs, the hands held up in front of its chest."))
        self.assertTrue(hz.instruction("cat", "animal", 75).startswith(
            "Turn the cat into a half-human cat character: human eyes with eyebrows and "
            "eyelashes, a wide human smile, a human-like face with a human nose and lips and "
            "human arms with open human hands with five fingers and a thumb in place of its front "
            "legs, the hands held up in front of its chest."))
        self.assertTrue(hz.instruction("cat", "animal", 100).startswith(
            "Turn the cat into a strongly humanized cat character: fully human eyes with white "
            "sclera, eyebrows and eyelashes, a broad human smile showing teeth,"))

    def test_only_the_ticked_traits_are_named(self):
        text = hz.instruction("cat", "animal", 50, enabled=("clothing",))
        self.assertTrue(text.startswith("Give the cat some human traits: a simple shirt."), text)
        for left_out in ("eyes", "smile", "hands"):
            self.assertNotIn(left_out, text)

    def test_standing_upright_names_an_anthropomorphic_character(self):
        text = hz.instruction("cat", "animal", 80, enabled=("posture", "limbs"))
        self.assertTrue(text.startswith("Turn the cat into an anthropomorphic cat character "
                                        "standing upright on its hind legs like a person, its "
                                        "body vertical: long human arms"), text)
        self.assertTrue(hz.instruction("cat", "animal", 40, enabled=("posture",)).startswith(
            "Give the cat some human traits: sitting upright like a person."))

    def test_the_traits_to_keep_are_the_user_s_once_the_body_changes(self):
        text = hz.instruction("dog", "animal", 100, enabled=hz.ASPECTS, keep=("ears",))
        self.assertIn("It keeps its ears.", text)
        self.assertNotIn("It keeps", hz.instruction("dog", "animal", 100, enabled=hz.ASPECTS,
                                                    keep=()))
        self.assertNotIn("keeps", hz.instruction("dog", "animal", 100))  # face and hands only

    def test_an_object_gets_object_words_and_stays_itself(self):
        text = hz.instruction("teapot", "object", 50)
        self.assertIn("two eyes", text)
        self.assertIn("two arms with hands coming out of its sides", text)
        self.assertIn("It stays the same teapot, made of the same material and colours.", text)
        for animal_word in ("fur", "tail", "paws", "ears", "muzzle"):
            self.assertNotIn(animal_word, text)  # they turned the teapot into a cat

    def test_the_picture_s_style_is_named(self):
        photo = hz.instruction("cat", "animal", 50, medium=hz.Medium(True, "digital photo"))
        self.assertTrue(photo.endswith(" The result is a real photograph: realistic textures, "
                                       "skin, fabric and light, as shot with a camera; not a "
                                       "cartoon, illustration or 3D render. " + hz.END), photo)
        drawing = hz.instruction("dog", "animal", 50, medium=hz.Medium(False, "pencil sketch"))
        self.assertTrue(drawing.endswith(" Draw the change in the same pencil sketch style as the "
                                         "rest of the image, with the same lines, colours and "
                                         "texture; not a photograph and not a different style. "
                                         + hz.END), drawing)
        self.assertNotIn("photograph", hz.instruction("dog", "animal", 50))

    def test_nothing_to_change_says_so(self):
        with self.assertRaises(ValueError):
            hz.instruction("cat", "animal", 100, enabled=())
        with self.assertRaises(ValueError):
            hz.instruction("teapot", "object", 50, enabled=("skin",))
        with self.assertRaises(ValueError):
            hz.instruction("  ", "animal", 50)
        with self.assertRaises(ValueError):
            hz.instruction("cat", "animal", 50, keep=("wings",))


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


class ArmsReplaceFrontLegsTest(unittest.TestCase):
    """User: "si un animal como gato o perro genera brazos y manos en la humanización entonces no
    debieran aparecer sus extremidades superiores ya que pasan a ser brazos y manos"."""

    REPLACE = ("The arms replace its front legs: it has no front legs or front paws left, "
               "only the two arms and the two back legs.")

    def test_arms_and_hands_replace_the_front_legs(self):
        for strength in (26, 51, 76, 100):
            with self.subTest(strength=strength):
                self.assertIn(self.REPLACE, hz.instruction("cat", "animal", strength))

    def test_longer_toes_add_no_arms_so_nothing_is_replaced(self):
        self.assertNotIn(self.REPLACE, hz.instruction("cat", "animal", 25))

    def test_without_the_arms_trait_or_for_an_object_nothing_is_replaced(self):
        self.assertNotIn(self.REPLACE, hz.instruction("dog", "animal", 100, enabled=("eyes",)))
        self.assertNotIn(self.REPLACE, hz.instruction("teapot", "object", 100))


class LegsReplaceHindLegsTest(unittest.TestCase):
    """User: "y si salehn piernas deben salir las piernas y patas traseras obviamente"."""

    LEGS = ("The legs replace its hind legs: it has no hind legs or hind paws left, "
            "only the two human legs and the two front legs.")
    BOTH = ("The arms replace its front legs and the legs replace its hind legs: it has no "
            "animal legs or paws left, only two arms and two legs.")

    def test_human_legs_are_a_trait_of_an_animal_only(self):
        self.assertIn("legs", hz.ASPECTS)
        self.assertNotIn("legs", hz.DEFAULT_ASPECTS)
        self.assertEqual(hz.chosen("object", ("legs", "eyes")), ["eyes"])

    def test_human_legs_replace_the_hind_legs(self):
        for strength in (26, 51, 76, 100):
            with self.subTest(strength=strength):
                text = hz.instruction("dog", "animal", strength, enabled=("legs",))
                self.assertIn(self.LEGS, text)
                self.assertIn("in place of its hind legs", text)

    def test_longer_toes_add_no_legs_so_nothing_is_replaced(self):
        self.assertNotIn("replace", hz.instruction("dog", "animal", 25, enabled=("legs",)))

    def test_arms_and_legs_leave_no_animal_legs(self):
        text = hz.instruction("cat", "animal", 80, enabled=("limbs", "legs"))
        self.assertIn(self.BOTH, text)
        self.assertNotIn(ArmsReplaceFrontLegsTest.REPLACE, text)
        self.assertNotIn(self.LEGS, text)


class NoExtraLimbsTextTest(unittest.TestCase):
    def test_arms_hold_open_hands_in_front_of_the_chest(self):
        # User: "revisa acabo de humanizar un gato y quedó con tre patas delanteras". On a real
        # cat lying on a table "front legs lifted off the ground" kept the paws and added a third
        # leg; hands "raised" left a lying dog's front legs on the ground beside new arms; open
        # hands held in front of the chest drew two hands and no front legs on both (2026-12-05)
        for strength in (50, 75, 100):
            text = hz.instruction("dog", "animal", strength)
            self.assertIn("open human hands with five", text)
            self.assertIn("the hands held up in front of its chest", text)
            self.assertNotIn("lifted off the ground", text)
            self.assertNotIn("the hands raised", text)

    def test_standing_on_human_legs_does_not_say_hind_legs(self):
        text = hz.instruction("cat", "animal", 100, enabled=("legs", "posture"))
        self.assertIn("standing upright on its two human legs like a person", text)
        self.assertNotIn("on its hind legs", text)
        self.assertIn("standing upright on its hind legs",
                      hz.instruction("cat", "animal", 100, enabled=("posture",)))


class ClothesWithoutLegsTest(unittest.TestCase):
    """Trousers and shoes on an animal whose hind legs stay drew a second, standing body in front
    of the lying one (a real cat and dog at 75 and 100 %, 2026-12-05)."""

    def test_clothes_stay_above_the_waist_without_human_legs(self):
        self.assertIn("a shirt and a jacket",
                      hz.instruction("cat", "animal", 75, enabled=("clothing",)))
        text = hz.instruction("cat", "animal", 100, enabled=("eyes", "clothing"))
        self.assertIn("a shirt, a jacket and a tie", text)
        for word in ("trousers", "shoes"):
            self.assertNotIn(word, text)

    def test_human_legs_wear_trousers_and_shoes(self):
        self.assertIn("a shirt and trousers", hz.instruction(
            "cat", "animal", 75, enabled=("legs", "clothing")))
        self.assertIn("a full outfit with a shirt, trousers and shoes", hz.instruction(
            "cat", "animal", 100, enabled=("legs", "clothing")))

    def test_subtle_legs_keep_the_clothes_above_the_waist(self):
        text = hz.instruction("cat", "animal", {"legs": 20, "clothing": 100})
        self.assertNotIn("trousers", text)

    def test_an_object_still_gets_its_own_clothes(self):
        self.assertIn(hz._OBJECT["clothing"][3],
                      hz.instruction("teapot", "object", 100, enabled=("clothing",)))


class StrengthPerTraitTest(unittest.TestCase):
    """User: "los ,check box del humanizador, debieran ser cada uno por separado una linea de
    fuerza, es decir, que porcentaje de esa característica quiero en el resultado final"."""

    def test_each_trait_takes_the_words_of_its_own_strength(self):
        text = hz.instruction("cat", "animal", {"eyes": 100, "expression": 10})
        self.assertIn(hz._ANIMAL["eyes"][3], text)
        self.assertIn(hz._ANIMAL["expression"][0], text)
        self.assertNotIn(hz._ANIMAL["expression"][3], text)

    def test_the_strongest_trait_sets_the_lead(self):
        self.assertTrue(hz.instruction("cat", "animal", {"eyes": 10, "face": 60}).startswith(
            "Turn the cat into a half-human cat character:"))

    def test_the_traits_given_are_the_ones_that_change(self):
        self.assertEqual(hz.strengths({"limbs": 30, "eyes": 80}, "animal"),
                         {"eyes": 80, "limbs": 30})
        self.assertEqual(hz.strengths(40, "animal", ("face", "skin")), {"face": 40, "skin": 40})
        self.assertEqual(hz.strengths({"skin": 40, "eyes": 5}, "object"), {"eyes": 5})

    def test_a_bad_strength_of_one_trait_is_refused(self):
        with self.assertRaises(ValueError):
            hz.instruction("cat", "animal", {"eyes": 0})
        with self.assertRaises(ValueError):
            hz.instruction("cat", "animal", {"wings": 50})

    def test_arms_replace_the_front_legs_by_their_own_strength(self):
        self.assertNotIn(hz.ARMS_REPLACE, hz.instruction("cat", "animal",
                                                         {"eyes": 100, "limbs": 20}))
        self.assertIn(hz.ARMS_REPLACE, hz.instruction("cat", "animal", {"eyes": 10, "limbs": 40}))

    def test_it_stands_up_only_when_its_posture_is_strong(self):
        self.assertNotIn("standing upright", hz.instruction(
            "cat", "animal", {"eyes": 100, "posture": 30}))
        self.assertIn("standing upright", hz.instruction("cat", "animal",
                                                         {"eyes": 10, "posture": 60}))


class BodyTraitsChangeTheShapeTest(unittest.TestCase):
    """Review: the shape warning and the kept traits follow how strong the body traits are."""

    def test_the_shape_changes_only_from_a_strong_posture_or_proportions(self):
        self.assertFalse(hz.changes_shape("animal", {"posture": 10, "proportions": 50}))
        self.assertTrue(hz.changes_shape("animal", {"eyes": 10, "posture": 60}))
        self.assertTrue(hz.changes_shape("object", {"proportions": 80}))
        self.assertTrue(hz.changes_shape("animal", 60, ("posture",)))

    def test_the_kept_traits_are_named_only_when_the_body_really_changes(self):
        self.assertNotIn("It keeps", hz.instruction("cat", "animal", {"eyes": 100, "clothing": 10}))
        self.assertIn("It keeps", hz.instruction("cat", "animal", {"eyes": 10, "clothing": 60}))
