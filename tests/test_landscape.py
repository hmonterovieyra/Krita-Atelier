"""Landscape: the areas (sky, vegetation, water), their controls, the sky's refined mask and the
new skies."""
import json
import unittest

from krita_atelier.vision import scenery
from krita_atelier.workbench import landscape as ls
from tests.test_vision_analyze import PNG, FakeServer


def bgra(pixels):
    return bytes(v for r, g, b in pixels for v in (b, g, r, 255))


class AreasTest(unittest.TestCase):
    def test_areas_concepts_and_colours(self):
        self.assertEqual(ls.AREAS, ("sky", "vegetation", "water"))
        self.assertEqual(ls.CONCEPTS["vegetation"], ("tree", "forest", "grass"))
        self.assertEqual(ls.CONCEPTS["water"], ("water", "sea"))
        self.assertEqual(set(ls.MASK_COLOURS), set(ls.AREAS))
        self.assertEqual(len(set(ls.MASK_COLOURS.values())), 3)

    def test_controls(self):
        self.assertEqual(ls.controls("sky"), ("hue", "saturation", "brightness", "contrast"))
        self.assertEqual(ls.controls("water"), ("hue", "saturation", "brightness"))
        self.assertEqual(ls.RANGES["hue"], (-100, 100))

    def test_neutral_layers_change_nothing(self):
        for area in ls.AREAS:
            self.assertFalse(any(layer.shown for layer in ls.layers(area, {})))

    def test_values_become_filters(self):
        sky = {l.control: l for l in ls.layers("sky", {"hue": 100, "saturation": 50,
                                                       "brightness": -50, "contrast": 40})}
        self.assertEqual((sky["hue"].filter, sky["hue"].properties["h"]), ("hsvadjustment", 30))
        self.assertEqual(sky["saturation"].properties["s"], 40)
        self.assertLess(sky["brightness"].properties["gammavalue"], 1)
        self.assertEqual((sky["contrast"].properties["blackvalue"],
                          sky["contrast"].properties["whitevalue"]), (10, 245))
        self.assertTrue(all(l.shown for l in sky.values()))

    def test_values_out_of_range(self):
        with self.assertRaises(ValueError):
            ls.layers("water", {"contrast": 10})
        with self.assertRaises(ValueError):
            ls.layers("sky", {"hue": 101})


class RefineSkyTest(unittest.TestCase):
    """SAM's sky holds the thin cables and leaves gaps by the poles: inside it what is much
    darker than the sky leaves; around it what has the sky's colour joins."""

    def test_cables_leave_and_sky_coloured_gaps_join(self):
        sky, cable, pole, cloud = (160, 200, 245), (30, 30, 35), (200, 190, 170), (245, 245, 248)
        pixels = [sky, sky, cable, cloud,  # inside SAM's sky
                  sky, pole, cloud]  # in the band around it
        mask = bytes([255, 255, 255, 255, 0, 0, 0])
        band = bytes([255] * 7)
        self.assertEqual(ls.refine_sky(bgra(pixels), mask, band),
                         bytes([255, 255, 0, 255, 255, 0, 0]))

    def test_thin_dark_lines_join_the_sky_and_thick_things_stay_out(self):
        # reported on a real photo: cables (and what a clean up left of them) showed as lines
        # through a new sky; a pole or a lamp, thick, stays in front of it
        sky = bytes([255, 0, 0, 255, 0, 0])  # a cable and a pole left out, then the ground
        near = bytes([255, 255, 255, 255, 255, 0])  # all but the far ground lie by the sky
        thick = bytes([0, 0, 255, 0, 255, 255])  # the pole and the ground are thick
        self.assertEqual(ls.cover_thin(sky, near, thick), bytes([255, 255, 0, 255, 0, 0]))
        with self.assertRaises(ValueError):
            ls.cover_thin(bytes(2), bytes(3), bytes(2))

    def test_no_sky(self):
        self.assertEqual(ls.refine_sky(bgra([(1, 2, 3)]), bytes([0]), bytes([255])), bytes([0]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            ls.refine_sky(bytes(8), bytes(2), bytes(1))


class CleanedSkyTest(unittest.TestCase):
    """What a clean up removed after the sky was found (a lamp, a pole, a cable) joins the sky:
    the sky's mask had left them out, and their cleaned, sky-coloured pixels showed through a new
    sky as ghosts of the old one."""
    SKY = (150, 190, 240)

    def test_cleaned_sky_coloured_pixels_near_the_sky_join(self):
        pixels = [(150, 190, 240),  # sky, in the mask: stays
                  (146, 188, 236),  # a cleaned lamp, now sky: joins
                  (60, 120, 50),  # a cleaned pole over the trees, now green: no
                  (150, 190, 240),  # sky-coloured but unchanged (a gap SAM left on purpose): no
                  (148, 189, 238)]  # cleaned and sky-coloured but far from the sky: no
        bgra = bytes(v for r, g, b in pixels for v in (b, g, r, 255))
        local = bytes(v for _ in pixels for v in (self.SKY[2], self.SKY[1], self.SKY[0], 255))
        mask = bytes([255, 0, 0, 0, 0])
        changed = bytes([0, 255, 255, 0, 255])
        near = bytes([255, 255, 255, 255, 0])
        self.assertEqual(ls.join_cleaned(bgra, local, mask, changed, near),
                         bytes([255, 255, 0, 0, 0]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            ls.join_cleaned(bytes(8), bytes(8), bytes(2), bytes(1), bytes(2))


class SkyFringeTest(unittest.TestCase):
    """At the sky's edge (tree tops, cables, gaps between leaves) a pixel is part old sky: the
    new sky replaces only that part, so no light fringe of the old sky stays around them."""

    def test_core_fringe_and_outside(self):
        bgra = bytes((200, 150, 100, 255,  # core of the sky: the new sky as it is
                      150, 120, 80, 255,  # a fringe pixel, half old sky
                      30, 90, 40, 255))  # a leaf: left alone
        new = bytes((60, 120, 240, 255) * 3)
        old = bytes((220, 170, 120, 255) * 3)
        matte = bytes([255, 128, 0])
        core = bytes([255, 0, 0])
        out = ls.sky_fringe(bgra, new, old, matte, core)
        self.assertEqual(out[0:4], bytes((60, 120, 240, 255)))
        # pixel + new - old, with the half of it the matte says: the layer's alpha
        self.assertEqual(out[4:8], bytes((0, 70, 200, 128)))
        self.assertEqual(out[11], 0)  # transparent: the leaf stays as it is


class SkiesTest(unittest.TestCase):
    """A large catalog of skies, grouped, each with its words for Klein and its light."""

    def test_a_large_grouped_catalog(self):
        self.assertGreaterEqual(len(ls.SKIES), 24)
        self.assertEqual(len({sky.key for sky in ls.SKIES}), len(ls.SKIES))
        self.assertEqual([group for group in ls.SKY_GROUPS],
                         ["day", "golden", "sunset", "night", "weather", "special"])
        self.assertEqual({sky.group for sky in ls.SKIES}, set(ls.SKY_GROUPS))
        for sky in ls.SKIES:
            self.assertIn("sky", sky.words, sky.key)

    def test_many_daytime_skies(self):
        day = [sky.key for sky in ls.SKIES if sky.group == "day"]
        self.assertGreaterEqual(len(day), 18)
        for key in ("morning", "midday", "afternoon", "mackerel", "tropical_day",
                    "hazy_summer", "bright_overcast", "mountain"):
            self.assertIn(key, day)

    def test_every_look_has_a_thumbnail_and_a_name_in_both_languages(self):
        from pathlib import Path
        from krita_atelier.ui.i18n import STRINGS
        assets = Path(ls.__file__).resolve().parent.parent / "assets"
        for area, folder in (("sky", "skies"), ("water", "waters")):
            for look in ls.catalog(area):
                self.assertTrue((assets / folder / f"{look.key}.jpg").is_file(), look.key)
                for language in ("en", "es"):
                    self.assertIn(f"{area}_look.{look.key}", STRINGS[language],
                                  (language, look.key))

    def test_words_and_light(self):
        self.assertIn("sunset", ls.sky_words("sunset"))
        self.assertGreater(ls.sky_warmth("sunset"), 0)
        self.assertLess(ls.sky_warmth("dusk"), 0)
        self.assertEqual(ls.sky_warmth("clear"), 0)
        with self.assertRaises(ValueError):
            ls.sky_words("lava")

    def test_the_warmth_of_a_photo_of_a_sky(self):
        self.assertGreater(ls.warmth_of((230, 150, 90)), 10)  # an orange sky: warm
        self.assertLess(ls.warmth_of((90, 130, 220)), 0)  # a blue sky: cool
        low, high = ls.WARMTH_RANGE
        self.assertEqual(ls.warmth_of((255, 0, 0)), high)
        self.assertEqual(ls.warmth_of((0, 0, 255)), low)


class WatersTest(unittest.TestCase):
    """The sea's typical states: calm to stormy, deep blue to turquoise."""

    def test_a_catalog_of_waters(self):
        keys = [water.key for water in ls.WATERS]
        for key in ("calm_turquoise", "calm_deep", "waves", "whitecaps", "stormy", "tropical"):
            self.assertIn(key, keys)
        self.assertEqual(len(set(keys)), len(keys))
        self.assertEqual({w.group for w in ls.WATERS}, set(ls.WATER_GROUPS))
        self.assertIn("foam", ls.look("water", "stormy").words)

    def test_looks_by_area(self):
        self.assertEqual(ls.catalog("sky"), ls.SKIES)
        self.assertEqual(ls.catalog("water"), ls.WATERS)
        self.assertEqual(ls.look("sky", "sunset").warmth, 25)
        with self.assertRaises(ValueError):
            ls.catalog("vegetation")
        with self.assertRaises(ValueError):
            ls.look("water", "sunset")


class ScenePresentTest(FakeServer, unittest.TestCase):
    """The local vision model says which areas the photo shows before SAM looks: SAM found
    "water" on a street (the road)."""
    reply = json.dumps({"sky": True, "vegetation": True, "water": False})

    def test_only_what_the_model_sees(self):
        self.assertEqual(scenery.present(PNG, self.client()), ["sky", "vegetation"])
        (message,) = self.rec.last()["messages"]
        self.assertIn('"sky": bool, "vegetation": bool, "water": bool', message["content"])
        self.assertIn("not a wet road", message["content"])
        self.assertEqual(len(message["images"]), 1)
        self.assertEqual(self.rec.last()["options"]["temperature"], 0)


if __name__ == "__main__":
    unittest.main()
