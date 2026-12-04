"""The people studios' pure parts: their catalogues, the Klein instructions that change only one
region, and Wardrobe's refusal to remove or reduce clothing."""
import unittest

from krita_atelier.catalog import looks
from krita_atelier.prompting import klein_text as kt


class CatalogueTest(unittest.TestCase):
    def test_each_studio_has_a_catalogue_of_english_phrases(self):
        self.assertGreaterEqual(len(looks.HAIRSTYLES), 20)
        self.assertGreaterEqual(len(looks.OUTFITS), 15)
        self.assertGreaterEqual(len(looks.EXPRESSIONS), 9)
        self.assertGreaterEqual(len(looks.HAIR_COLOURS), 10)
        for table in (looks.HAIRSTYLES, looks.OUTFITS, looks.EXPRESSIONS, looks.HAIR_COLOURS):
            for key, phrase in table.items():
                self.assertRegex(key, r"^[a-z_]+$")
                self.assertTrue(phrase and phrase == phrase.strip(), key)

    def test_the_brief_s_hair_families_are_there(self):
        for key in ("pixie", "bob", "long_waves", "curly", "braids", "bun", "buzz_cut",
                    "undercut", "fringe", "grey"):
            self.assertIn(key, {**looks.HAIRSTYLES, **looks.HAIR_COLOURS}, key)

    def test_the_brief_s_expressions_are_there(self):
        for key in ("smile", "sad", "surprised", "angry", "calm", "look_left", "raised_eyebrows",
                    "eyes_closed", "mouth_open"):
            self.assertIn(key, looks.EXPRESSIONS, key)

    def test_wardrobe_garments_for_the_region(self):
        self.assertEqual(looks.GARMENTS[0], "clothes")  # the whole outfit first
        self.assertIn("jacket", looks.GARMENTS)

    def test_a_look_is_its_phrase_and_the_users_words(self):
        self.assertEqual(looks.look(looks.HAIRSTYLES, "bob", ""), looks.HAIRSTYLES["bob"])
        self.assertEqual(looks.look(looks.HAIRSTYLES, "bob", " with a side part "),
                         looks.HAIRSTYLES["bob"] + ", with a side part")
        self.assertEqual(looks.look(looks.HAIRSTYLES, None, "short and spiky"), "short and spiky")
        with self.assertRaises(ValueError):
            looks.look(looks.HAIRSTYLES, None, "  ")
        with self.assertRaises(ValueError):
            looks.look(looks.HAIRSTYLES, "no_such_style", "")


class WardrobeLimitTest(unittest.TestCase):
    def test_refuses_words_that_remove_or_reduce_clothing_in_english_and_spanish(self):
        for text in ("naked", "a NUDE figure", "lingerie", "a bikini", "topless", "see-through dress",
                     "underwear", "remove the shirt", "desnuda", "en ropa interior",
                     "sin camisa", "transparente"):
            self.assertTrue(looks.reduces_clothing(text), text)

    def test_ordinary_clothes_pass(self):
        for text in ("a navy business suit", "a red winter coat", "traje de baño completo de "
                     "manga larga", "un vestido largo de fiesta", "shorts and a t-shirt", "a striped shirt"):
            self.assertFalse(looks.reduces_clothing(text), text)

    def test_every_catalogue_outfit_passes(self):
        for key, phrase in looks.OUTFITS.items():
            self.assertFalse(looks.reduces_clothing(phrase), key)


class InstructionTest(unittest.TestCase):
    def test_wardrobe_changes_only_the_clothes_and_keeps_them_covering(self):
        text = kt.wardrobe_instruction("a navy business suit")
        self.assertTrue(text.startswith("Change the clothes of the person in image 1 to a navy "
                                        "business suit."))
        for kept in ("face", "hair", "hands", "skin", "pose", "background"):
            self.assertIn(kept, text)
        self.assertIn("at least as much", text)
        self.assertNotIn("image 2", text)
        with_ref = kt.wardrobe_instruction("", reference=True)
        self.assertIn("the garment shown in image 2", with_ref)
        with self.assertRaises(ValueError):
            kt.wardrobe_instruction(" ")

    def test_wardrobe_names_the_garment_it_changes(self):
        # without it Klein repainted the whole outfit and the garment's mask cut a piece of it
        text = kt.wardrobe_instruction("a black leather jacket over a t-shirt", garment="skirt")
        self.assertTrue(text.startswith("Change only the skirt of the person in image 1 to a "
                                        "black leather jacket over a t-shirt."), text)
        self.assertIn("Keep the rest of the clothes", text)
        self.assertIn("The new skirt covers the body at least as much as the original one.", text)
        self.assertEqual(kt.wardrobe_instruction("a red coat", garment="clothes"),
                         kt.wardrobe_instruction("a red coat"))  # all the clothes: as before
        with_ref = kt.wardrobe_instruction("", reference=True, garment="jacket")
        self.assertIn("Change only the jacket of the person in image 1 to the garment shown in "
                      "image 2.", with_ref)

    def test_hair_changes_only_the_hair(self):
        text = kt.hair_instruction("a short pixie cut, platinum blonde")
        self.assertTrue(text.startswith("Change only the hair of the person in image 1 to a short "
                                        "pixie cut, platinum blonde."))
        for kept in ("face", "expression", "head position", "light", "background"):
            self.assertIn(kept, text)

    def test_expression_changes_only_the_expression(self):
        text = kt.expression_instruction("a warm, gentle smile")
        self.assertTrue(text.startswith("Change only the facial expression of the person in "
                                        "image 1: a warm, gentle smile."))
        for kept in ("identity", "hair", "head position", "background"):
            self.assertIn(kept, text)
        with self.assertRaises(ValueError):
            kt.expression_instruction("")

    def test_the_expression_s_intensity_is_said_in_words(self):
        # Klein's distilled model cannot change a face part way: the strength is in the words
        smile = "a warm, gentle smile"
        self.assertEqual(kt.expression_instruction(smile, intensity=3),
                         kt.expression_instruction(smile))  # the middle is today's instruction
        self.assertEqual(kt.EXPRESSION_INTENSITIES, (1, 2, 3, 4, 5))
        self.assertIn(f"a barely visible hint of {smile}", kt.expression_instruction(smile, 1))
        self.assertIn(f"a subtle, slight version of {smile}", kt.expression_instruction(smile, 2))
        self.assertIn(f"a clear, pronounced version of {smile}",
                      kt.expression_instruction(smile, 4))
        self.assertIn(f"a strong, exaggerated, very intense version of {smile}",
                      kt.expression_instruction(smile, 5))
        for wrong in (0, 6, 2.5, "3"):
            with self.assertRaises(ValueError):
                kt.expression_instruction(smile, wrong)



class ExpressionCoherenceTest(unittest.TestCase):
    """An emotion and an eye or mouth action are two choices; an action that contradicts or
    repeats the emotion is not offered (a sad face does not wink)."""

    def test_emotions_and_face_actions_are_apart(self):
        self.assertEqual(set(looks.EMOTIONS) & set(looks.FACE_ACTIONS), set())
        self.assertEqual(looks.EXPRESSIONS, {**looks.EMOTIONS, **looks.FACE_ACTIONS})
        for key in ("smile", "sad", "surprised", "angry", "calm"):
            self.assertIn(key, looks.EMOTIONS)
        for key in ("look_left", "raised_eyebrows", "eyes_closed", "mouth_open", "wink"):
            self.assertIn(key, looks.FACE_ACTIONS)

    def test_an_action_that_contradicts_the_emotion_is_not_offered(self):
        self.assertEqual(looks.face_actions(None), tuple(looks.FACE_ACTIONS))
        self.assertNotIn("wink", looks.face_actions("sad"))
        self.assertIn("look_left", looks.face_actions("sad"))
        for repeated in ("raised_eyebrows", "mouth_open", "eyes_wide"):  # surprise has them
            self.assertNotIn(repeated, looks.face_actions("surprised"))
        self.assertNotIn("raised_eyebrows", looks.face_actions("angry"))  # a frown
        self.assertNotIn("mouth_open", looks.face_actions("big_smile"))  # the teeth show
        for emotion in looks.EMOTIONS:
            self.assertTrue(set(looks.face_actions(emotion)) <= set(looks.FACE_ACTIONS))

    def test_mixes_checked_on_klein_are_emotions_named_as_mixes(self):
        from krita_atelier.ui.i18n import tr
        self.assertEqual(looks.MIXES, ("bittersweet", "nervous_smile", "tears_of_joy",
                                       "menacing_smile"))
        for key in looks.MIXES:
            self.assertIn(key, looks.EMOTIONS)
            self.assertTrue(tr("look." + key, "en").startswith("Mix: "), key)
            self.assertTrue(tr("look." + key, "es").startswith("Mezcla: "), key)
            self.assertNotIn("wink", looks.face_actions(key))

    def test_the_words_are_the_emotion_and_the_rest(self):
        self.assertEqual(looks.expression_words("sad", "look_left", " head tilted "),
                         (looks.EMOTIONS["sad"], "the eyes looking to the left, head tilted"))
        self.assertEqual(looks.expression_words(None, "wink", ""), ("", "a playful wink"))
        self.assertEqual(looks.expression_words("calm", None, ""), (looks.EMOTIONS["calm"], ""))
        with self.assertRaises(ValueError):
            looks.expression_words("sad", "wink", "")  # never offered together
        with self.assertRaises(ValueError):
            looks.expression_words(None, None, "  ")

    def test_the_strength_applies_to_the_emotion_only(self):
        text = kt.expression_instruction("a sad expression", 5, extra="the eyes looking left")
        self.assertIn("a strong, exaggerated, very intense version of a sad expression; the eyes "
                      "looking left.", text)
        only = kt.expression_instruction("", 5, extra="the eyes gently closed")
        self.assertTrue(only.startswith("Change only the facial expression of the person in "
                                        "image 1: the eyes gently closed."), only)
        self.assertNotIn("exaggerated", only)
        with self.assertRaises(ValueError):
            kt.expression_instruction("", 3, extra=" ")



class WardrobeCoherenceTest(unittest.TestCase):
    """A whole outfit is offered only for all the clothes; one garment offers its own kinds (a hat
    never becomes a business suit), and a garment photo is not mixed with an outfit."""

    def test_all_the_clothes_offers_the_outfits_and_a_garment_its_own_kinds(self):
        from krita_atelier.ui.i18n import tr
        self.assertEqual(looks.wardrobe_choices("clothes"), looks.OUTFITS)
        for garment in looks.GARMENTS[1:]:
            choices = looks.wardrobe_choices(garment)
            self.assertGreaterEqual(len(choices), 3, garment)
            for key, phrase in choices.items():
                self.assertRegex(key, r"^[a-z_]+$")
                self.assertTrue(phrase and phrase == phrase.strip(), key)
                for language in ("en", "es"):
                    self.assertNotEqual(tr("look." + key, language), "look." + key, key)
        self.assertNotIn("business_suit", looks.wardrobe_choices("hat"))
        self.assertIn("fedora", looks.wardrobe_choices("hat"))
        with self.assertRaises(ValueError):
            looks.wardrobe_choices("gloves")

    def test_a_garment_photo_comes_first_and_the_words_only_describe_it(self):
        text = kt.wardrobe_instruction("in navy blue", reference=True, garment="jacket")
        self.assertIn("Change only the jacket of the person in image 1 to the garment shown in "
                      "image 2, in navy blue.", text)
        self.assertNotIn(" and the garment shown", text)



class HairCoherenceTest(unittest.TestCase):
    """A colour that needs length (an ombre, a balayage) is not offered with a short cut."""

    def test_colours_that_need_length_are_not_offered_with_short_cuts(self):
        self.assertEqual(looks.hair_colours(None), tuple(looks.HAIR_COLOURS))  # length unknown
        self.assertEqual(looks.hair_colours("long_waves"), tuple(looks.HAIR_COLOURS))
        for cut in ("buzz_cut", "crew_cut"):
            for colour in ("highlights", "balayage", "ombre"):
                self.assertNotIn(colour, looks.hair_colours(cut), (cut, colour))
        for cut in ("pixie", "undercut", "mohawk", "quiff", "side_part", "kids_bowl"):
            self.assertIn("highlights", looks.hair_colours(cut), cut)
            for colour in ("balayage", "ombre"):
                self.assertNotIn(colour, looks.hair_colours(cut), (cut, colour))
        self.assertIn("blue", looks.hair_colours("buzz_cut"))
        with self.assertRaises(ValueError):
            looks.hair_colours("dreadlocks")


if __name__ == "__main__":
    unittest.main()
