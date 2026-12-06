"""Light Lab's pure parts: lights and their colour, the presets by family, the field a light
casts on the picture and the words of the AI relight."""
import unittest

from krita_atelier.workbench import light as lt


def at(field, w, x, y):
    return field[y * w + x]


class LightTest(unittest.TestCase):
    def test_kelvin_colours_go_from_warm_to_cold(self):
        self.assertTrue(all(c >= 250 for c in lt.kelvin_rgb(6600)))  # about white
        warm, cold = lt.kelvin_rgb(2000), lt.kelvin_rgb(10000)
        self.assertGreater(warm[0], warm[2])
        self.assertGreater(cold[2], cold[0])

    def test_a_light_checks_its_values(self):
        for bad in ({"direction": "north"}, {"role": "hair"}, {"elevation": 91},
                    {"intensity": 1.5}, {"kelvin": 500}, {"colour": (300, 0, 0)}):
            with self.assertRaises(ValueError, msg=bad):
                lt.Light(**bad)
        self.assertEqual(lt.Light(colour=(10, 20, 30)).rgb(), (10, 20, 30))
        with self.assertRaises(ValueError):
            lt.Setup(lights=())

    def test_a_side_light_is_brighter_on_its_side(self):
        w, h = 20, 10
        left = lt.light_field(lt.Light(direction="left", elevation=0), w, h)
        self.assertEqual(len(left), w * h)
        self.assertGreater(at(left, w, 0, 5), at(left, w, 19, 5))
        top = lt.light_field(lt.Light(direction="top", elevation=0), w, h)
        self.assertGreater(at(top, w, 10, 0), at(top, w, 10, 9))

    def test_elevation_flattens_and_hardness_steepens(self):
        w, h = 20, 10

        def spread(**kw):
            f = lt.light_field(lt.Light(direction="left", **kw), w, h)
            return at(f, w, 0, 5) - at(f, w, 19, 5)
        self.assertLess(spread(elevation=90), spread(elevation=0))
        self.assertGreater(spread(elevation=0, hardness=1.0), spread(elevation=0, hardness=0.0))

    def test_depth_gives_near_things_more_light(self):
        w, h = 4, 1
        depth = bytes([255, 0, 255, 0])
        f = lt.light_field(lt.Light(direction="front", elevation=90), w, h, depth=depth)
        self.assertGreater(f[0], f[1])
        with self.assertRaises(ValueError):
            lt.light_field(lt.Light(), w, h, depth=bytes(3))

    def test_back_light_is_a_rim_around_the_subject(self):
        w, h = 30, 30
        subject = bytes(255 if 5 <= x < 25 and 5 <= y < 25 else 0 for y in range(h) for x in range(w))
        f = lt.light_field(lt.Light(role="rim", direction="back"), w, h, subject=subject)
        self.assertEqual(at(f, w, 5, 15), 255)  # the outline
        self.assertEqual(at(f, w, 15, 15), 0)  # the middle of the subject
        self.assertEqual(at(f, w, 1, 1), 0)  # outside
        cut = bytes(255 if 5 <= x < 25 and y >= 10 else 0 for y in range(h) for x in range(w))
        f = lt.light_field(lt.Light(role="rim", direction="back"), w, h, subject=cut)
        self.assertEqual(at(f, w, 15, 29), 0)  # the frame cuts the subject: no rim there
        self.assertEqual(at(f, w, 15, 10), 255)  # its top is an outline

    def test_shadow_is_where_less_than_average_of_the_key_light_arrives(self):
        self.assertEqual(lt.shadow_field(bytes([255, 0]), 0.5), bytes([0, 128]))
        self.assertEqual(lt.shadow_field(bytes([200, 100, 0]), 1.0), bytes([0, 0, 255]))
        self.assertEqual(lt.shadow_field(bytes([255, 0]), 1.0, ambient=0.5), bytes([0, 128]))

    def test_a_field_splits_around_its_mean(self):
        bright, dark = lt.split_field(bytes([200, 100, 0]))
        self.assertEqual((bright, dark), (bytes([255, 0, 0]), bytes([0, 0, 255])))
        flat = lt.split_field(bytes([90, 90]))
        self.assertEqual(flat, (bytes(2), bytes(2)))  # an even light changes nothing

    def test_field_size_keeps_the_proportions(self):
        self.assertEqual(lt.field_size(4000, 2000), (256, 128))
        self.assertEqual(lt.field_size(100, 50), (100, 50))


class PresetTest(unittest.TestCase):
    def test_the_brief_s_families_and_presets_are_there(self):
        self.assertEqual(tuple(lt.PRESETS), ("time", "weather", "studio", "indoor", "cinematic",
                                             "gels"))
        expected = {"time": ("sunrise", "morning", "midday", "golden_hour", "sunset", "blue_hour",
                             "moonlight", "street_lights"),
                    "weather": ("clear_sun", "overcast", "fog", "rain", "storm", "snow"),
                    "studio": ("rembrandt", "butterfly", "loop", "split", "broad", "short",
                               "clamshell", "rim", "back", "high_key", "low_key"),
                    "indoor": ("window", "lamp", "candle", "fireplace", "office", "spotlight"),
                    "cinematic": ("noir", "neon", "teal_orange", "horror", "scifi", "chiaroscuro"),
                    "gels": ("amber", "blue", "magenta", "green", "red")}
        for family, names in expected.items():
            self.assertEqual(tuple(lt.PRESETS[family]), names, family)
        with self.assertRaises(ValueError):
            lt.preset("time", "noon")

    def test_controls_change_the_key_light_only(self):
        setup = lt.preset("studio", "loop")
        changed = lt.with_key(setup, direction="right", kelvin=3200)
        self.assertEqual((changed.key().direction, changed.key().kelvin), ("right", 3200))
        self.assertEqual(changed.lights[1], setup.lights[1])

    def test_a_setup_round_trips_through_plain_data(self):
        setup = lt.preset("cinematic", "neon")
        self.assertEqual(lt.from_dict(lt.to_dict(setup)), setup)


class UserPresetTest(unittest.TestCase):
    def test_saved_presets_come_back_and_a_broken_file_is_ignored(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sub", "light_presets.json")
            self.assertEqual(lt.load_user_presets(path), {})
            setup = lt.with_key(lt.preset("studio", "loop"), kelvin=3200)
            self.assertEqual(lt.save_user_preset(path, "  my  loop ", setup), "my loop")
            lt.save_user_preset(path, "noir", lt.preset("cinematic", "noir"))
            self.assertEqual(lt.load_user_presets(path),
                             {"my loop": setup, "noir": lt.preset("cinematic", "noir")})
            with self.assertRaises(ValueError):
                lt.save_user_preset(path, " ", setup)
            with open(path, "w") as f:
                f.write("{broken")
            self.assertEqual(lt.load_user_presets(path), {})


class RelightTest(unittest.TestCase):
    def test_the_phrase_names_each_light_and_the_mood(self):
        phrase = lt.relight_phrase(lt.preset("time", "golden_hour"), "warm haze")
        self.assertIn("key light from the left at 12 degrees of elevation", phrase)
        self.assertIn("rim light from behind", phrase)
        self.assertIn("(3000 K)", phrase)
        self.assertTrue(phrase.endswith("golden hour sunlight; warm haze"))

    def test_the_instruction_keeps_everything_but_the_light(self):
        text = lt.relight_instruction("soft window light")
        self.assertTrue(text.startswith("Relight image 1 with soft window light."))
        for kept in ("faces and identity", "composition", "textures"):
            self.assertIn(kept, text)
        with self.assertRaises(ValueError):
            lt.relight_instruction(" ")



class MoodFitsTest(unittest.TestCase):
    """A preset's mood words ("red-orange sunset light") go only while its key light still says
    the same: a colder colour, a gel or a high sun would contradict them."""

    def test_the_mood_stays_while_the_key_light_still_fits(self):
        from krita_atelier.workbench import light as lt
        base = lt.preset("time", "sunset")
        key = base.key()
        self.assertTrue(lt.mood_fits(base, base))
        self.assertTrue(lt.mood_fits(base, lt.with_key(base, direction="right",
                                                       intensity=0.5, hardness=0.2)))
        self.assertTrue(lt.mood_fits(base, lt.with_key(base, kelvin=key.kelvin + 400,
                                                       elevation=key.elevation + 10)))
        for changes in ({"kelvin": 9000}, {"elevation": 90}, {"colour": (40, 90, 255)}):
            self.assertFalse(lt.mood_fits(base, lt.with_key(base, **changes)), changes)

    def test_a_mood_that_no_longer_fits_is_not_said(self):
        from krita_atelier.workbench import light as lt
        base = lt.preset("time", "sunset")
        cold = lt.fitted_mood(base, lt.with_key(base, kelvin=9000))
        self.assertEqual(cold.mood, "")
        self.assertNotIn("sunset", lt.relight_phrase(cold))
        self.assertEqual(lt.fitted_mood(base, base).mood, base.mood)


if __name__ == "__main__":
    unittest.main()


class IcLightTest(unittest.TestCase):
    def test_the_working_size_suits_sd15(self):
        for width, height in ((4225, 1948), (3000, 4000), (512, 512), (8000, 300), (100, 80)):
            w, h = lt.iclight_size(width, height)
            self.assertEqual((w % 64, h % 64), (0, 0), (width, height))
            self.assertLessEqual(max(w, h), 1024)
            self.assertLessEqual(w * h, 512 * 1024 + 64 * 1024)
            self.assertGreaterEqual(min(w, h), 256)
        self.assertEqual(lt.iclight_size(4225, 1948), (1024, 448))
        self.assertEqual(lt.iclight_size(3000, 4000), (640, 832))

    def test_the_transfer_radius_grows_with_the_scale_up(self):
        self.assertEqual(lt.transfer_radius(4225, 1504), 17)  # Klein's picture, 2.8 times up
        self.assertEqual(lt.transfer_radius(4225, 1024), 25)  # IC-Light's, 4.1 times up
        self.assertEqual(lt.transfer_radius(500, 1504), 2)  # never under 2 px

    def test_a_side_light_becomes_its_gradient_and_front_or_back_none(self):
        self.assertEqual(lt.iclight_position("left"), "Left Light")
        self.assertEqual(lt.iclight_position("top_right"), "Top Right Light")
        self.assertEqual(lt.iclight_position("bottom_left"), "Bottom Left Light")
        self.assertIsNone(lt.iclight_position("front"))
        self.assertIsNone(lt.iclight_position("back"))

    def test_the_prompt_is_the_light_in_words(self):
        setup = lt.preset("time", "sunset")
        prompt = lt.iclight_prompt(setup, "warm haze")
        self.assertTrue(prompt.startswith(lt.relight_phrase(setup, "warm haze")), prompt)
        self.assertTrue(prompt.endswith(", best quality, photo"), prompt)
