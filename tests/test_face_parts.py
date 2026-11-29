"""Portrait: which faces can be retouched, where each part may be, and the filters per control."""
import unittest

from krita_atelier.workbench import face_parts as fp


class EligibleTest(unittest.TestCase):
    def test_a_face_needs_the_minimum_on_its_short_side(self):
        self.assertTrue(fp.eligible((0, 0, fp.MIN_FACE_SIDE, 400)))
        self.assertFalse(fp.eligible((0, 0, fp.MIN_FACE_SIDE - 1, 400)))
        self.assertFalse(fp.eligible((0, 0, 400, 60)))

    def test_faces_are_listed_left_to_right(self):
        boxes = [(500, 0, 200, 200), (100, 50, 30, 30), (300, 0, 190, 190)]
        self.assertEqual([f.box for f in fp.faces(boxes)],
                         [(100, 50, 30, 30), (300, 0, 190, 190), (500, 0, 200, 200)])
        self.assertEqual([(f.number, f.eligible) for f in fp.faces(boxes)],
                         [(1, False), (2, True), (3, True)])


class ZoneTest(unittest.TestCase):
    FACE = (100, 100, 400, 500)  # x 100..500, y 100..600

    def test_lips_belong_to_the_lower_face(self):
        self.assertTrue(fp.in_zone("lips", (250, 470, 100, 40), self.FACE))  # centre y 0.78
        self.assertFalse(fp.in_zone("lips", (250, 160, 100, 40), self.FACE))  # forehead
        self.assertFalse(fp.in_zone("lips", (240, 590, 60, 60), self.FACE))  # a straw below

    def test_eyes_and_eyebrows_belong_to_the_upper_face(self):
        self.assertTrue(fp.in_zone("eyes", (180, 280, 80, 30), self.FACE))
        self.assertFalse(fp.in_zone("eyes", (180, 500, 80, 30), self.FACE))
        self.assertTrue(fp.in_zone("eyebrows", (170, 230, 100, 30), self.FACE))

    def test_outside_the_face_sideways(self):
        self.assertFalse(fp.in_zone("nose", (20, 350, 40, 60), self.FACE))

    def test_unknown_part(self):
        with self.assertRaises(ValueError):
            fp.in_zone("ears", (0, 0, 1, 1), self.FACE)


class ControlsTest(unittest.TestCase):
    def test_parts_and_their_controls(self):
        self.assertEqual(fp.PARTS, ("heal", "under_eyes", "skin", "nose", "lips", "teeth",
                                    "eyebrows", "eyes"))  # under the eyes below the skin tone
        self.assertEqual(fp.CONCEPTS["lips"], ("lips", "lower lip"))  # "lips" was the upper one
        self.assertEqual(fp.SAM_PARTS, ("skin", "nose", "lips", "eyebrows", "eyes"))  # not teeth
        self.assertEqual(fp.controls("teeth"), ("whiteness", "brightness"))
        self.assertEqual(fp.controls("eyes"), ("brightness", "sharpness", "saturation"))
        self.assertEqual(fp.controls("lips"), ("colour", "saturation", "brightness", "sharpness"))
        self.assertEqual(fp.controls("skin"), ("smoothing", "warmth", "brightness"))
        self.assertEqual(fp.RANGES["sharpness"], (0, 100))
        self.assertEqual(fp.RANGES["warmth"], (-100, 100))

    def test_every_layer_with_neutral_values_changes_nothing(self):
        for part in fp.PARTS:
            for layer in fp.layers(part, {}, 400):
                self.assertFalse(layer.shown, (part, layer))

    def test_values_become_filters(self):
        eyes = {l.control: l for l in fp.layers("eyes", {"brightness": 50, "sharpness": 100,
                                                          "saturation": -50}, 400)}
        self.assertEqual(eyes["brightness"].filter, "levels")
        self.assertGreater(eyes["brightness"].properties["gammavalue"], 1)
        self.assertEqual(eyes["sharpness"].filter, "unsharp")
        # clearly visible: 2 px and 1.5 were too subtle on a 400 px face
        self.assertEqual(eyes["sharpness"].properties["amount"], 3.0)
        self.assertEqual(eyes["sharpness"].properties["halfSize"], 3)  # face side / 120
        self.assertEqual(eyes["saturation"].properties["s"], -30)
        self.assertTrue(all(l.shown for l in eyes.values()))

    def test_eyebrows_darker(self):
        (dark, sharp) = fp.layers("eyebrows", {"darkness": 100}, 400)
        self.assertLess(dark.properties["gammavalue"], 1)
        self.assertTrue(dark.shown)
        self.assertFalse(sharp.shown)

    def test_skin_warmth_and_smoothing(self):
        skin = {l.control: l for l in fp.layers("skin", {"warmth": 100, "smoothing": 50}, 800)}
        warm = skin["warmth"].properties
        self.assertEqual(skin["warmth"].filter, "colorbalance")
        self.assertGreater(warm["cyan_red_midtones"], 0)  # redder
        self.assertLess(warm["magenta_blue_midtones"], 0)  # less blue: yellower
        smooth = skin["smoothing"]
        self.assertEqual(smooth.filter, "gaussian blur")
        self.assertEqual(smooth.properties["horizRadius"], 10)  # face side / 80
        self.assertEqual(smooth.opacity, round(255 * fp.MAX_SMOOTHING * 0.5))
        self.assertEqual(skin["brightness"].opacity, 255)

    def test_lips_colour_is_a_hue_turn(self):
        colour = fp.layers("lips", {"colour": 100}, 400)[0]
        self.assertEqual((colour.filter, colour.properties["h"]), ("hsvadjustment", 30))

    def test_values_out_of_range(self):
        with self.assertRaises(ValueError):
            fp.layers("eyes", {"sharpness": -1}, 400)
        with self.assertRaises(ValueError):
            fp.layers("eyes", {"warmth": 10}, 400)  # not a control of the eyes


class SkinToneTest(unittest.TestCase):
    """The Monk Skin Tone scale: ten tones named by tone, never by ethnicity."""

    def test_ten_tones_from_light_to_dark(self):
        self.assertEqual(len(fp.MONK), 10)
        self.assertEqual(fp.MONK[0], (0xF6, 0xED, 0xE4))
        self.assertEqual(fp.MONK[9], (0x29, 0x24, 0x20))
        lums = [fp.luminance(rgb) for rgb in fp.MONK]
        # it darkens tone by tone; the three lightest differ more in hue than in light (the
        # official 3 is a yellower, barely lighter colour than 2)
        for lighter, darker in zip(lums, lums[1:]):
            self.assertLess(darker, lighter + 0.02)
        self.assertGreater(lums[0] - lums[9], 0.75)

    def test_undertone_shifts_the_colour(self):
        neutral = fp.tone_target(5, "neutral")
        warm, cool = fp.tone_target(5, "warm"), fp.tone_target(5, "cool")
        self.assertEqual(neutral, fp.MONK[4])
        self.assertGreater(warm[0] - warm[2], neutral[0] - neutral[2])  # more red than blue
        self.assertLess(cool[0] - cool[2], neutral[0] - neutral[2])
        with self.assertRaises(ValueError):
            fp.tone_target(11, "neutral")
        with self.assertRaises(ValueError):
            fp.tone_target(3, "olive")

    def test_mean_colour_of_the_masked_pixels(self):
        bgra = bytes([10, 20, 30, 255, 100, 100, 100, 255, 50, 60, 70, 255])
        self.assertEqual(fp.mean_colour(bgra, bytes([255, 0, 255])), (50, 40, 30))
        self.assertIsNone(fp.mean_colour(bgra, bytes(3)))

    def test_lightness_moves_the_skin_toward_the_tone(self):
        light, dark = (230, 200, 180), (90, 60, 45)
        self.assertGreater(fp.tone_gamma(dark, light), 1)  # lighter
        self.assertLess(fp.tone_gamma(light, dark), 1)  # darker
        self.assertEqual(fp.tone_gamma(light, light), 1.0)
        low, high = fp.TONE_GAMMA_RANGE
        self.assertEqual(fp.tone_gamma((250, 250, 250), fp.MONK[9]), low)  # bounded
        self.assertEqual(fp.tone_gamma((5, 5, 5), fp.MONK[0]), high)


class ToneAreaTest(unittest.TestCase):
    """Skin tone reaches the neck and the ears: the person's skin around the face, not the
    neighbour's arm that SAM may merge into one big detection."""
    FACE = (300, 100, 200, 240)

    def test_the_region_around_the_face(self):
        self.assertEqual(fp.tone_region(self.FACE, 2000, 1500), (200, 52, 400, 528))
        self.assertEqual(fp.tone_region((10, 10, 200, 240), 300, 300), (0, 0, 300, 300))

    def test_the_largest_detection_covering_the_face_and_not_much_wider(self):
        boxes = [(250, 60, 300, 600),  # face, neck and chest: kept
                 (0, 0, 900, 900),  # merged with a neighbour: too wide
                 (290, 90, 220, 260),  # the face alone: smaller
                 (700, 50, 100, 500)]  # the neighbour's arm: does not cover the face
        self.assertEqual(fp.pick_skin(boxes, [0.95, 0.99, 0.97, 0.0], self.FACE), 0)

    def test_nothing_covers_the_face(self):
        self.assertIsNone(fp.pick_skin([(0, 0, 10, 10)], [0.1], self.FACE))
        self.assertIsNone(fp.pick_skin([], [], self.FACE))


class NotSkinTest(unittest.TestCase):
    """Inside the eyes and the mouth only what is clearly not skin keeps its colour: the whites
    of the eyes and the teeth (light, colourless), the pupils and the lashes (very dark). The
    eyelids and the lips take the tone (excluding them by shape left light rings around them)."""
    SKIN = (160, 120, 100)

    def test_whites_teeth_and_pupils_are_not_skin(self):
        pixels = [(235, 232, 228),  # white of the eye / a tooth
                  (25, 20, 18),  # pupil, lashes
                  (170, 110, 105),  # lip
                  (150, 115, 95),  # eyelid skin
                  (235, 232, 228)]  # a white pixel outside the eyes and the mouth
        bgra = bytes(v for r, g, b in pixels for v in (b, g, r, 255))
        region = bytes([255, 255, 255, 255, 0])
        self.assertEqual(fp.not_skin(bgra, region, self.SKIN), bytes([255, 255, 0, 0, 0]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            fp.not_skin(bytes(8), bytes(3), self.SKIN)


class TransferTest(unittest.TestCase):
    """Realistic skin tone: the original skin's pixels, darkest to lightest, take the colours of
    Klein's skin at the same place of its own scale; the place and texture of each pixel stay."""

    def test_bands_go_from_dark_to_light(self):
        pixels = [(200, 150, 120), (20, 15, 10), (120, 90, 70)] * 10
        bands = fp.tone_bands(pixels, bins=3)
        self.assertEqual([b[1:] for b in bands], [(20, 15, 10), (120, 90, 70), (200, 150, 120)])

    def test_gains_take_each_band_to_its_match(self):
        src = [(50.0, 60.0, 45.0, 40.0), (150.0, 180.0, 140.0, 120.0)]
        dst = [(25.0, 30.0, 22.5, 20.0), (75.0, 90.0, 70.0, 60.0)]  # half as light
        gains = fp.transfer_gains(src, dst)
        self.assertEqual(len(gains), 256)
        for value in (0, 50, 100, 150, 255):
            for gain in gains[value]:
                self.assertAlmostEqual(gain, 0.5, places=3)

    def test_gains_between_bands_are_interpolated(self):
        src = [(50.0, 100.0, 100.0, 100.0), (150.0, 100.0, 100.0, 100.0)]
        dst = [(50.0, 100.0, 100.0, 100.0), (150.0, 200.0, 100.0, 100.0)]
        gains = fp.transfer_gains(src, dst)
        self.assertAlmostEqual(gains[100][0], 1.5, places=3)  # half way between 1 and 2
        self.assertAlmostEqual(gains[100][1], 1.0, places=3)

    def test_transfer_changes_the_masked_pixels_only(self):
        gains = [(0.5, 0.5, 0.5)] * 256
        bgra = bytes([100, 100, 100, 255, 100, 100, 100, 255, 100, 100, 100, 255])
        out = fp.transfer(bgra, bytes([255, 128, 0]), gains)
        self.assertEqual(out[0:4], bytes([50, 50, 50, 255]))
        self.assertEqual(out[4:8], bytes([75, 75, 75, 255]))  # half masked: half way
        self.assertEqual(out[8:12], bytes([100, 100, 100, 255]))

    def test_transfer_never_overflows(self):
        out = fp.transfer(bytes([200, 200, 200, 255]), bytes([255]), [(3.0, 3.0, 3.0)] * 256)
        self.assertEqual(out, bytes([255, 255, 255, 255]))

    def test_the_words_for_klein(self):
        self.assertIn("deep", fp.tone_words(8, "warm"))
        self.assertIn("warm undertones", fp.tone_words(8, "warm"))
        self.assertIn("fair", fp.tone_words(1, "neutral"))
        with self.assertRaises(ValueError):
            fp.tone_words(0, "neutral")


class MasksAndLipsTest(unittest.TestCase):
    def test_each_part_has_its_own_mask_colour(self):
        self.assertEqual(set(fp.MASK_COLOURS), set(fp.PARTS))
        self.assertEqual(len(set(fp.MASK_COLOURS.values())), len(fp.PARTS))

    def test_lip_colours(self):
        self.assertEqual([key for key, _ in fp.LIP_COLOURS],
                         ["nude", "pink", "coral", "red", "berry", "brown"])
        self.assertEqual(fp.lip_colour("red"), dict(fp.LIP_COLOURS)["red"])
        with self.assertRaises(ValueError):
            fp.lip_colour("blue")

    def test_one_rect_holds_every_mask(self):
        self.assertEqual(fp.union_rect((10, 20, 100, 50), (0, 30, 50, 100)), (0, 20, 110, 110))


class TeethAndEyesTest(unittest.TestCase):
    """Teeth (when they show) whiter and brighter; the eyes' colour on the iris only."""
    SKIN = (160, 120, 100)

    def test_whiteness_takes_the_yellow_out(self):
        (white, bright) = fp.layers("teeth", {"whiteness": 100, "brightness": 50}, 400)
        self.assertEqual(white.filter, "hsvadjustment")
        self.assertEqual(white.properties["s"], -80)  # less yellow
        self.assertGreater(white.properties["v"], 0)  # and a little lighter
        self.assertGreater(bright.properties["gammavalue"], 1)

    def test_whites_are_light_and_colourless_only(self):
        pixels = [(235, 230, 220), (25, 20, 18), (170, 110, 105), (235, 230, 220)]
        bgra = bytes(v for r, g, b in pixels for v in (b, g, r, 255))
        region = bytes([255, 255, 255, 0])
        # a tooth (or the white of an eye) but not the dark inside of the mouth nor a lip
        self.assertEqual(fp.whites(bgra, region, self.SKIN), bytes([255, 0, 0, 0]))

    def test_the_iris_is_the_dark_of_the_eye(self):
        pixels = [(60, 40, 30),  # iris
                  (15, 12, 10),  # pupil (takes the colour too: Color mode keeps it dark)
                  (200, 190, 185),  # white of the eye, also a shadowed greyish one:
                  (140, 130, 128),
                  (150, 115, 95),  # eyelid skin
                  (60, 40, 30)]  # a dark pixel outside the eye
        bgra = bytes(v for r, g, b in pixels for v in (b, g, r, 255))
        region = bytes([255, 255, 255, 255, 255, 0])
        self.assertEqual(fp.iris(bgra, region, self.SKIN), bytes([255, 255, 0, 0, 0, 0]))

    def test_eye_colours(self):
        self.assertEqual([key for key, _ in fp.EYE_COLOURS],
                         ["brown", "hazel", "green", "blue", "grey", "amber"])
        self.assertEqual(fp.eye_colour("green"), dict(fp.EYE_COLOURS)["green"])
        with self.assertRaises(ValueError):
            fp.eye_colour("violet")

    def test_teeth_have_their_mask_colour(self):
        self.assertIn("teeth", fp.MASK_COLOURS)


class RetouchTest(unittest.TestCase):
    """The healing brush (spots painted by the user, no controls) and the dark circles under
    the eyes (an automatic mask below each eye, lightened and made less blue)."""

    def test_heal_is_painted_only(self):
        self.assertEqual(fp.controls("heal"), ())
        self.assertEqual(fp.layers("heal", {}, 400), [])
        self.assertNotIn("heal", fp.SAM_PARTS)
        self.assertNotIn("under_eyes", fp.SAM_PARTS)

    def test_under_eyes_reduce_is_a_painted_layer(self):
        self.assertEqual(fp.controls("under_eyes"), ("reduce",))
        (layer,) = fp.layers("under_eyes", {"reduce": 100}, 400)
        self.assertIsNone(layer.filter)  # a painted layer (face_parts.lift); its opacity
        self.assertEqual(layer.opacity, round(255 * fp.MAX_REDUCE))
        self.assertTrue(layer.shown)
        self.assertFalse(fp.layers("under_eyes", {}, 400)[0].shown)
        with self.assertRaises(ValueError):
            fp.layers("under_eyes", {"reduce": -1}, 400)

    def test_lift_takes_the_shading_of_the_cheek_and_keeps_the_detail(self):
        # pixel, its blurred (low) and the cheek's blurred (ref): the dark, bluish low becomes
        # the cheek's, the pixel's own detail (pixel - low) stays
        bgra = bytes((90, 100, 130, 255, 50, 60, 90, 255))
        low = bytes((80, 90, 120, 255, 80, 90, 120, 255))
        ref = bytes((100, 130, 170, 255, 100, 130, 170, 255))
        self.assertEqual(fp.lift(bgra, low, ref, bytes([255, 0])),
                         bytes((110, 140, 180, 255, 50, 60, 90, 255)))
        self.assertEqual(fp.lift(bytes((250, 250, 250, 255)), bytes((10, 10, 10, 255)),
                                 bytes((90, 90, 90, 255)), bytes([255]))[:3], bytes((255,) * 3))
        # a dark crease thinner than the blur is detail darker than its surroundings: it keeps
        # only DARK_KEEP of its depth; a lighter detail (a pore's shine) stays whole
        crease = fp.lift(bytes((60, 60, 60, 255)), bytes((100, 100, 100, 255)),
                         bytes((100, 100, 100, 255)), bytes([255]))
        self.assertEqual(crease[:3], bytes((round(100 - 40 * fp.DARK_KEEP),) * 3))
        shine = fp.lift(bytes((130, 130, 130, 255)), bytes((100, 100, 100, 255)),
                        bytes((100, 100, 100, 255)), bytes([255]))
        self.assertEqual(shine[:3], bytes((130, 130, 130)))
        # never darker: below the lashes the blurred photo is dark, the cheek lighter is fine,
        # but where the cheek is the darker one the pixel stays
        lifted = fp.lift(bytes((90, 90, 90, 255)), bytes((120, 120, 120, 255)),
                         bytes((100, 100, 100, 255)), bytes([255]))
        self.assertTrue(all(v >= 90 for v in lifted[:3]))  # its crease softened, never darker
        self.assertEqual(lifted[:3], bytes((round(120 - 30 * fp.DARK_KEEP),) * 3))

    def test_under_each_eye(self):
        # two eyes of 40x20: an oval wider than the eye (the creases run toward the temples) and
        # tall enough for the bag and the tear trough below it
        boxes = fp.under_eye_boxes([(100, 200, 40, 20), (200, 202, 40, 20)])
        self.assertEqual(boxes, [(88.0, 214.0, 64.0, 44.0), (188.0, 216.0, 64.0, 44.0)])
        self.assertEqual(fp.under_eye_boxes([]), [])


class FinalTouchTest(unittest.TestCase):
    def test_the_preset_on_the_parts_found_keeps_the_rest(self):
        values = {"skin": {"warmth": 20}, "eyes": {"saturation": -10, "brightness": 5}}
        touched = fp.final_touch(values, {"skin", "eyes", "eyebrows"})
        self.assertEqual(touched["skin"], {"warmth": 20})
        self.assertEqual(touched["eyes"]["saturation"], -10)
        self.assertEqual(touched["eyes"]["brightness"], fp.FINAL_TOUCH["eyes"]["brightness"])
        self.assertEqual(touched["eyebrows"], fp.FINAL_TOUCH["eyebrows"])
        self.assertNotIn("lips", touched)  # not found: nothing to touch
        self.assertEqual(values["eyes"]["brightness"], 5)  # the caller's values untouched
        self.assertEqual(set(fp.FINAL_TOUCH), {"eyes", "lips", "eyebrows"})
        self.assertEqual(set(fp.FINAL_TOUCH["eyes"]), {"brightness", "sharpness"})
        for part, controls in fp.FINAL_TOUCH.items():
            fp.layers(part, controls, 400)  # within range


class EdgeMatteTest(unittest.TestCase):
    """At the skin's edge a pixel belongs to the skin as much as its colour is the skin's around
    it rather than the hair's around it: strands stay hair, skin between them is skin."""

    def test_the_colour_decides_in_the_band(self):
        skin, hair = (200, 150, 130), (60, 60, 60)
        pixels = [(200, 150, 130), (70, 65, 62), (130, 105, 95), (205, 155, 135)]
        bgra = bytes(v for r, g, b in pixels for v in (b, g, r, 255))
        inside = bytes(v for _ in pixels for v in (skin[2], skin[1], skin[0], 255))
        outside = bytes(v for _ in pixels for v in (hair[2], hair[1], hair[0], 255))
        base, band = bytes([255, 255, 255, 0]), bytes([255, 255, 255, 0])
        out = fp.edge_matte(bgra, inside, outside, base, band)
        self.assertEqual(out[0], 255)  # skin
        self.assertEqual(out[1], 0)  # a strand
        self.assertTrue(0 < out[2] < 255)  # half way
        self.assertEqual(out[3], 0)  # outside the band: the base

    def test_alike_sides_keep_the_base(self):
        grey = bytes((100, 100, 100, 255))
        self.assertEqual(fp.edge_matte(grey, grey, grey, bytes([77]), bytes([255])), bytes([77]))


class ParsedPartsTest(unittest.TestCase):
    """A face parser's class map (CelebAMask-HQ's classes) as Portrait's parts: a mask and the
    boxes of each part (one box per eye and per eyebrow, the lips as one)."""

    def labels(self):
        w, h = 20, 10
        data = bytearray(w * h)  # 0: background
        def fill(cls, x0, y0, x1, y1):
            for y in range(y0, y1):
                for x in range(x0, x1):
                    data[y * w + x] = cls
        fill(1, 0, 0, 20, 10)   # skin everywhere
        fill(2, 2, 1, 6, 2)     # left eyebrow
        fill(3, 12, 1, 16, 2)   # right eyebrow
        fill(4, 3, 3, 5, 4)     # left eye
        fill(5, 13, 3, 15, 4)   # right eye
        fill(10, 9, 3, 11, 6)   # nose
        fill(12, 7, 7, 13, 8)   # upper lip
        fill(13, 7, 8, 13, 9)   # lower lip
        fill(17, 0, 0, 20, 1)   # hair (not a Portrait part)
        return bytes(data), w, h

    def test_each_part_has_its_mask_and_boxes(self):
        parts = fp.parsed_parts(*self.labels())
        self.assertEqual(set(parts), {"skin", "eyebrows", "eyes", "nose", "lips"})
        eyes_mask, eyes_boxes = parts["eyes"]
        self.assertEqual(sorted(eyes_boxes), [(3, 3, 2, 1), (13, 3, 2, 1)])  # one per eye
        self.assertEqual(sum(1 for v in eyes_mask if v), 4)
        self.assertEqual(set(eyes_mask), {0, 255})
        self.assertEqual(parts["lips"][1], [(7, 7, 6, 2)])  # the two lips as one box
        self.assertEqual(sorted(parts["eyebrows"][1]), [(2, 1, 4, 1), (12, 1, 4, 1)])

    def test_skin_is_the_skin_class_only(self):
        mask, _boxes = fp.parsed_parts(*self.labels())["skin"]
        w = 20
        self.assertEqual(mask[0], 0)          # hair
        self.assertEqual(mask[5 * w + 1], 255)  # cheek
        self.assertEqual(mask[3 * w + 3], 0)    # an eye is not skin

    def test_a_part_the_parser_did_not_find_is_absent(self):
        data = bytes([1] * 12)  # skin only
        self.assertEqual(set(fp.parsed_parts(data, 4, 3)), {"skin"})

    def test_the_size_must_match(self):
        with self.assertRaises(ValueError):
            fp.parsed_parts(bytes(5), 2, 2)


if __name__ == "__main__":
    unittest.main()
