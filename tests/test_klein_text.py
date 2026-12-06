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


class CleanInstructionTest(unittest.TestCase):
    def test_lists_what_to_remove_and_names_what_stays(self):
        # a keep clause naming nothing made Klein leave the cables and repaint the sky
        text = kt.clean_instruction(["the utility poles", "the street lamps"],
                                    ["the buildings", "the people"])
        self.assertTrue(text.startswith("Remove from the photo: the utility poles; the street "
                                        "lamps. "), text)
        self.assertIn("what is behind them", text)
        self.assertIn("Keep everything else exactly as it is: the buildings, the people, the "
                      "sky, the colours, the light and the shadows.", text)
        self.assertIn("Do not add anything", text)

    def test_needs_something_to_remove(self):
        with self.assertRaises(ValueError):
            kt.clean_instruction([" ", ""])


class DevelopInstructionTest(unittest.TestCase):
    def test_the_ticked_goals_and_the_moved_sliders_become_one_instruction(self):
        from krita_atelier.imaging.tone import Develop
        text = kt.develop_instruction(["sky", "hdr"], Develop(brightness=-20, shadows=50,
                                                              highlights=80, vibrance=40))
        self.assertTrue(text.startswith("Develop image 1 as a photograph: a natural HDR look"),
                        text)
        hdr, sky = text.index("HDR"), text.index("recover the sky")
        self.assertLess(hdr, sky)  # in the order of DEVELOP_GOALS
        for phrase in ("make the exposure darker slightly", "open up the shadows",
                       "bring down the highlights strongly", "make the colours more vibrant"):
            self.assertIn(phrase, text)
        self.assertIn("Keep everything in the photo exactly as it is", text)
        self.assertIn("Change only the exposure, the tones and the colours.", text)

    def test_detail_stays_on_its_slider(self):
        # Klein's own detail is dropped: only its light is kept, the photo's detail comes back
        from krita_atelier.imaging.tone import Develop
        self.assertNotIn("detail", kt.develop_instruction([], Develop(contrast=-50, detail=60))
                         .split(":", 1)[1].split(".")[0])
        with self.assertRaises(ValueError):
            kt.develop_instruction([], Develop(detail=60))

    def test_needs_a_goal_or_a_slider_and_known_goals(self):
        from krita_atelier.imaging.tone import Develop
        with self.assertRaises(ValueError):
            kt.develop_instruction([], Develop())
        with self.assertRaises(ValueError):
            kt.develop_instruction(["sunset"], Develop())


class OtherInstructionsTest(unittest.TestCase):
    def test_style_instruction_keeps_the_picture_and_its_people(self):
        text = kt.style_instruction("watercolor painting, soft washes", "two kids on a beach")
        self.assertIn("watercolor painting, soft washes", text)
        self.assertIn("two kids on a beach", text)
        self.assertIn("Keep the composition", text)
        self.assertNotIn("Description", kt.style_instruction("pop art", ""))

    def test_painting_instruction_takes_only_the_paint_of_image_2(self):
        text = kt.painting_instruction("painting in the style of Claude Monet, broken brushstrokes",
                                       "a woman in a garden")
        self.assertTrue(text.startswith("Image 2 is a detail of a painting."), text)
        self.assertIn("brushwork, colour palette, texture and paint handling of image 2", text)
        self.assertIn("painting in the style of Claude Monet, broken brushstrokes", text)
        self.assertIn("Description of the picture: a woman in a garden.", text)
        self.assertIn("Keep the composition", text)
        self.assertIn("take nothing else from image 2", text)
        self.assertNotIn("Description", kt.painting_instruction("x", ""))

    def test_painting_instruction_drops_the_people_the_phrase_names(self):
        # "sensual stylized figures" made Klein paint Klimt's figures into a plain background,
        # with or without the painting (seeds 3, 7, 11); the detail already carries the paint
        text = kt.painting_instruction(
            "painting in the style of Gustav Klimt, gold leaf patterns, mosaic-like ornament, "
            "sensual stylized figures", "a woman, front")
        self.assertIn("(painting in the style of Gustav Klimt, gold leaf patterns, mosaic-like "
                      "ornament)", text)
        self.assertNotIn("figures", text)
        self.assertIn("Description of the picture: a woman, front.", text)  # the user's words stay
        for phrase, kept in (
                ("painting in the style of Edgar Degas, ballet dancers, pastel textures",
                 "painting in the style of Edgar Degas, pastel textures"),
                ("painting in the style of Rembrandt, introspective faces, thick impasto",
                 "painting in the style of Rembrandt, thick impasto"),
                ("painting in the style of Frida Kahlo, intense self-portraits, joined eyebrows, "
                 "lush plants", "painting in the style of Frida Kahlo, lush plants")):
            self.assertIn(f"({kept})", kt.painting_instruction(phrase))

    def test_the_text_only_style_instruction_keeps_the_whole_phrase(self):
        text = kt.style_instruction("painting in the style of Gustav Klimt, sensual stylized figures")
        self.assertIn("sensual stylized figures", text)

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


class SkinToneInstructionTest(unittest.TestCase):
    def test_the_tone_and_what_stays(self):
        text = kt.skin_tone_instruction("deep dark brown (Monk skin tone 8) with warm undertones")
        self.assertIn("Change the skin tone of the person in image 1 to deep dark brown", text)
        self.assertIn("realistic skin shading", text)
        for kept in ("features", "expression", "eyes", "teeth", "hair", "clothes"):
            self.assertIn(kept, text)

    def test_needs_words(self):
        with self.assertRaises(ValueError):
            kt.skin_tone_instruction("  ")


class SkyInstructionTest(unittest.TestCase):
    def test_the_sky_and_what_stays(self):
        text = kt.sky_instruction("a warm orange and pink sunset sky")
        self.assertIn("Replace the sky in image 1 with a warm orange and pink sunset sky", text)
        for kept in ("poles", "trees", "buildings", "water"):
            self.assertIn(kept, text)
        # told to keep the cables, Klein drew them through the new sky (reported on a real photo)
        self.assertIn("Remove the cables and wires that cross the sky", text)
        self.assertNotIn("trees, cables", text)

    def test_needs_words(self):
        with self.assertRaises(ValueError):
            kt.sky_instruction("")


class WaterInstructionTest(unittest.TestCase):
    def test_the_water_and_what_stays(self):
        text = kt.water_instruction("a rough sea with whitecaps")
        self.assertIn("Replace the water in image 1 with a rough sea with whitecaps", text)
        for kept in ("coast", "rocks", "boats", "sky"):
            self.assertIn(kept, text)


if __name__ == "__main__":
    unittest.main()


class IntegrateInstructionTest(unittest.TestCase):
    def test_names_the_object_the_light_and_what_to_fix(self):
        text = kt.integrate_instruction("the red armchair", "right")
        self.assertTrue(text.startswith("Make the red armchair belong to the scene"))
        for phrase in ("coming from the right", "contact shadows", "malformed", "Keep its shape"):
            self.assertIn(phrase, text)

    def test_without_a_name_it_is_the_object_in_the_center(self):
        self.assertTrue(kt.integrate_instruction("", "left").startswith(
            "Make the object in the center of the image belong to the scene"))

    def test_light_side_is_checked(self):
        with self.assertRaises(ValueError):
            kt.integrate_instruction("x", "below")

    def test_light_from_above_below_and_behind(self):
        self.assertIn("coming from above", kt.integrate_instruction("x", "top"))
        self.assertIn("coming from below", kt.integrate_instruction("x", "bottom"))
        self.assertIn("backlit", kt.integrate_instruction("x", "behind"))


class AddLightTest(unittest.TestCase):
    """Add object with Klein says where the light comes from (it used to ignore the menu)."""

    def test_the_chosen_light_is_in_the_instruction(self):
        text = kt.marked_instruction("add", "a robot", light_from="right")
        self.assertIn("lit from the right of the image", text)
        self.assertIn("its shadow", text)
        self.assertIn("backlit", kt.marked_instruction("add", "a robot", light_from="behind"))
        self.assertIn("from above", kt.marked_instruction("add", "a robot", light_from="top"))

    def test_without_a_light_it_is_as_before(self):
        self.assertEqual(kt.marked_instruction("add", "a robot"),
                         "Add a robot in the center of the image, standing naturally in the scene "
                         "with matching light and shadows. " + kt.KEEP)

    def test_the_height_is_a_share_of_the_image(self):
        text = kt.marked_instruction("add", "a robot", light_from="left", height_share=0.62)
        self.assertIn("about 62% of the image height tall", text)
        self.assertIn("its feet near the bottom of the middle", text)
        self.assertIn("about 40%", kt.marked_instruction("add", "a robot", height_share=0.4))
        with self.assertRaises(ValueError):
            kt.marked_instruction("add", "a robot", height_share=1.5)
        with self.assertRaises(ValueError):
            kt.marked_instruction("remove", "a robot", height_share=0.5)

    def test_only_add_takes_a_light(self):
        with self.assertRaises(ValueError):
            kt.marked_instruction("remove", "a robot", light_from="left")
        with self.assertRaises(ValueError):
            kt.marked_instruction("add", "a robot", light_from="front")


class FillInstructionTest(unittest.TestCase):
    """Remove without naming: the mark is covered by a flat grey patch and Klein fills it (checked
    on a real photo: an arm cut by the frame, which the vision model could not name)."""

    def test_fills_the_grey_patch_with_the_background_and_keeps_the_rest(self):
        text = kt.fill_instruction()
        self.assertTrue(text.startswith("Fill the flat grey patch in image 1 with a seamless "
                                        "continuation of the surrounding background"))
        self.assertTrue(text.endswith(kt.KEEP))

    def test_fill_with_names_what_goes_there_and_keeps_people_out(self):
        text = kt.fill_instruction("  la pared   beige. ")
        self.assertTrue(text.startswith("Fill the flat grey patch in image 1 with la pared beige; "
                                        "do not extend people, hair or clothes into the patch."))
        self.assertTrue(text.endswith(kt.KEEP))


class LimbsInstructionTest(unittest.TestCase):
    def test_draws_the_limb_as_the_user_says_with_correct_anatomy(self):
        text = kt.limbs_instruction("  both legs together, raised straight up. ")
        self.assertEqual(text, "Draw the person's missing limbs exactly as described: both legs "
                               "together, raised straight up. Correct human anatomy, matching "
                               "the person's body, skin and clothes. " + kt.KEEP)

    def test_needs_to_be_told_how_the_limb_should_be(self):
        with self.assertRaises(ValueError):
            kt.limbs_instruction("   ")



class LimbsOrderTest(unittest.TestCase):
    def test_an_order_from_the_local_model_still_reads_as_one_sentence(self):
        # gemma3 kept the user's order: "correct the legs to be together and stretched upwards"
        text = kt.limbs_instruction("correct the legs to be together and stretched upwards")
        self.assertNotIn("person's correct", text)
        self.assertIn(": correct the legs to be together and stretched upwards.", text)
