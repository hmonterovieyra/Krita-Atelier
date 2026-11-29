"""Develop: the tone controls, the automatic setting and the Krita filters they become."""
import unittest

from krita_atelier.imaging import tone


def bgra(pixels):
    """BGRA bytes (Krita's QImage ARGB32 order) of (r, g, b) pixels."""
    return bytes(v for r, g, b in pixels for v in (b, g, r, 255))


def grey_picture(levels):
    """One grey pixel per value, repeated to fill the share of each value."""
    return bgra([(v, v, v) for v in levels])


class DevelopTest(unittest.TestCase):
    def test_neutral_by_default(self):
        self.assertTrue(tone.Develop().is_neutral())
        self.assertFalse(tone.Develop(shadows=10).is_neutral())

    def test_controls_and_their_ranges(self):
        self.assertEqual(tone.CONTROLS, ("brightness", "contrast", "shadows", "highlights",
                                         "local_contrast", "detail", "vibrance"))
        self.assertEqual(tone.RANGES["detail"], (0, 100))
        self.assertEqual(tone.RANGES["brightness"], (-100, 100))
        self.assertEqual(tone.RANGES["shadows"], (0, 100))
        with self.assertRaises(ValueError):
            tone.Develop(shadows=-1)
        with self.assertRaises(ValueError):
            tone.Develop(contrast=101)


class LayersTest(unittest.TestCase):
    def test_neutral_makes_no_layer(self):
        self.assertEqual(tone.layers(tone.Develop(), 1000), [])

    def test_each_control_becomes_its_filter_in_order(self):
        dev = tone.Develop(brightness=100, contrast=40, shadows=50, highlights=50,
                           local_contrast=50, detail=50, vibrance=50)
        out = tone.layers(dev, 1200)
        self.assertEqual([(key, name, area) for key, name, _, area in out], [
            ("brightness_contrast", "levels", None),
            ("shadows", "levels", "shadows"),
            ("highlights", "levels", "highlights"),
            ("local_contrast", "unsharp", None),
            ("detail", "unsharp", None),
            ("vibrance", "hsvadjustment", None)])
        props = {key: p for key, _, p, _ in out}
        self.assertEqual(props["brightness_contrast"]["gammavalue"], 2.0)
        self.assertEqual((props["brightness_contrast"]["blackvalue"],
                          props["brightness_contrast"]["whitevalue"]), (20, 235))
        self.assertGreater(props["shadows"]["gammavalue"], 1.0)
        self.assertLess(props["highlights"]["outwhitevalue"], 255)
        self.assertEqual(props["local_contrast"]["halfSize"], 20)  # long side / 60
        # Detail: the same at a small scale (textures, the gritty HDR look)
        self.assertEqual(props["detail"]["halfSize"], 3)  # long side / 400
        self.assertGreater(props["detail"]["amount"], 0)
        self.assertEqual(props["vibrance"]["s"], 20)

    def test_negative_contrast_compresses_the_output(self):
        (key, _, props, _), = tone.layers(tone.Develop(contrast=-40), 500)
        self.assertEqual(key, "brightness_contrast")
        self.assertEqual((props["blackvalue"], props["whitevalue"]), (0, 255))
        self.assertEqual((props["outblackvalue"], props["outwhitevalue"]), (20, 235))
        self.assertEqual(props["gammavalue"], 1.0)

    def test_local_contrast_radius_has_a_floor(self):
        (_, _, props, _), = tone.layers(tone.Develop(local_contrast=30), 200)
        self.assertEqual(props["halfSize"], 8)


class AllLayersTest(unittest.TestCase):
    """Live Develop keeps all five layers; a control at zero gets a filter that changes nothing."""

    def test_neutral_controls_still_get_their_layer(self):
        out = tone.layers(tone.Develop(shadows=30), 1200, keep_neutral=True)
        self.assertEqual([key for key, _, _, _ in out], ["brightness_contrast", "shadows",
                                                         "highlights", "local_contrast",
                                                         "detail", "vibrance"])
        props = {key: p for key, _, p, _ in out}
        self.assertEqual(props["brightness_contrast"],
                         {"blackvalue": 0, "whitevalue": 255, "outblackvalue": 0,
                          "outwhitevalue": 255, "gammavalue": 1.0})
        self.assertGreater(props["shadows"]["gammavalue"], 1.0)
        self.assertEqual(props["highlights"], {"outwhitevalue": 255})
        self.assertEqual(props["local_contrast"]["amount"], 0)
        self.assertEqual(props["vibrance"], {"h": 0, "s": 0, "v": 0})

    def test_which_layers_show(self):
        self.assertEqual(tone.shown(tone.Develop(shadows=30, vibrance=-5)),
                         {"brightness_contrast": False, "shadows": True, "highlights": False,
                          "local_contrast": False, "detail": False, "vibrance": True})
        self.assertTrue(tone.shown(tone.Develop(brightness=1))["brightness_contrast"])


class AreaMaskTest(unittest.TestCase):
    def test_shadows_weigh_the_dark_and_highlights_the_bright(self):
        gray = bytes([0, 60, 128, 200, 255])
        shadows = tone.area_mask(gray, "shadows")
        highlights = tone.area_mask(gray, "highlights")
        self.assertEqual(shadows[0], 255)
        self.assertEqual(shadows[-1], 0)
        self.assertEqual(list(shadows), sorted(shadows, reverse=True))
        self.assertEqual(highlights[0], 0)
        self.assertEqual(highlights[-1], 255)
        self.assertEqual(list(highlights), sorted(highlights))
        self.assertEqual(tone.area_mask(bytes([128]), "shadows")[0] > 0, True)

    def test_unknown_area(self):
        with self.assertRaises(ValueError):
            tone.area_mask(b"\x00", "mids")


class AutoTest(unittest.TestCase):
    def test_well_exposed_grey_ramp_needs_almost_nothing(self):
        dev = tone.auto(grey_picture(range(256)))
        self.assertEqual((dev.brightness, dev.contrast, dev.shadows), (0, 0, 0))
        self.assertLessEqual(dev.highlights, 20)

    def test_flat_picture_gets_contrast(self):
        dev = tone.auto(grey_picture([v for v in range(60, 196)]))
        self.assertGreater(dev.contrast, 30)

    def test_dark_picture_gets_its_shadows_lifted_and_brightened(self):
        dev = tone.auto(grey_picture([v % 60 for v in range(400)] + list(range(60, 256))))
        self.assertGreater(dev.shadows, 30)
        self.assertGreater(dev.brightness, 0)

    def test_burnt_picture_gets_its_highlights_recovered(self):
        dev = tone.auto(grey_picture([250] * 150 + list(range(256))))
        self.assertGreater(dev.highlights, 30)

    def test_sunny_picture_keeps_its_brightness_and_overexposed_darkens_gently(self):
        sunny = tone.auto(grey_picture([v for v in range(60, 230)] + [167] * 60))
        self.assertEqual(sunny.brightness, 0)
        self.assertEqual(tone.auto(grey_picture([220] * 300 + list(range(256)))).brightness, -20)

    def test_grey_gets_vibrance_and_saturated_does_not(self):
        self.assertGreater(tone.auto(grey_picture(range(256))).vibrance, 0)
        saturated = bgra([(255, 0, 0), (0, 200, 0), (0, 0, 220)] * 50)
        self.assertEqual(tone.auto(saturated).vibrance, 0)

    def test_values_stay_in_range(self):
        for picture in (grey_picture([0] * 500), grey_picture([255] * 500), bgra([(255, 0, 0)])):
            dev = tone.auto(picture)  # Develop validates its ranges
            self.assertIsInstance(dev, tone.Develop)

    def test_empty_picture(self):
        with self.assertRaises(ValueError):
            tone.auto(b"")


if __name__ == "__main__":
    unittest.main()


class HdrLooksTest(unittest.TestCase):
    """HDR looks: starting points built on Automatic (the photo's own exposure), each with its
    recipe of lifted shadows, held highlights, local contrast, detail and colour."""

    BASE = tone.Develop(brightness=12, contrast=20, shadows=30, highlights=10,
                        local_contrast=25, vibrance=10)

    def test_the_looks_in_order(self):
        self.assertEqual(tone.HDR_LOOKS, ("natural", "soft", "vivid", "dramatic", "detail"))

    def test_a_look_keeps_the_photos_exposure_and_lifts_its_shadows(self):
        for look in tone.HDR_LOOKS:
            dev = tone.hdr_look(look, self.BASE)
            self.assertEqual(dev.brightness, self.BASE.brightness, look)
            self.assertGreaterEqual(dev.shadows, self.BASE.shadows, look)
            self.assertGreaterEqual(dev.highlights, self.BASE.highlights, look)
            self.assertGreater(dev.local_contrast, 0, look)

    def test_stronger_looks_go_further(self):
        natural, dramatic = tone.hdr_look("natural", self.BASE), tone.hdr_look("dramatic", self.BASE)
        self.assertGreater(dramatic.local_contrast, natural.local_contrast)
        self.assertGreater(dramatic.shadows, natural.shadows)
        soft = tone.hdr_look("soft", self.BASE)
        self.assertLess(soft.contrast, natural.contrast)  # soft: flatter
        detail = tone.hdr_look("detail", self.BASE)
        self.assertGreater(detail.detail, max(tone.hdr_look(k, self.BASE).detail
                                              for k in ("natural", "soft", "vivid")))
        vivid = tone.hdr_look("vivid", self.BASE)
        self.assertGreater(vivid.vibrance, natural.vibrance)

    def test_values_stay_in_range_and_unknown_looks_are_refused(self):
        strong = tone.Develop(brightness=60, contrast=60, shadows=70, highlights=70,
                              local_contrast=25, vibrance=30)
        for look in tone.HDR_LOOKS:
            tone.hdr_look(look, strong)  # Develop checks its ranges
        with self.assertRaises(ValueError):
            tone.hdr_look("cartoon", self.BASE)
