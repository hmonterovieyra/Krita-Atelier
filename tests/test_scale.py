"""Size from the scene: real heights, which references count, and the scale on the ground."""
import unittest

from krita_atelier.workbench import scale as sc


def ref(concept, x, y, w, h):
    return sc.Reference(concept, (x, y, w, h))


class RealHeightTest(unittest.TestCase):
    def test_known_things_in_english_and_spanish(self):
        self.assertEqual(sc.real_height("a woman walking up the street"), 1.7)
        self.assertEqual(sc.real_height("personas subiendo una calle"), 1.7)
        self.assertEqual(sc.real_height("un perro"), 0.6)
        self.assertEqual(sc.real_height("a red car"), 1.5)
        self.assertEqual(sc.real_height("una niña"), 1.2)

    def test_the_first_known_word_wins(self):
        self.assertEqual(sc.real_height("a girl with a dog"), 1.2)

    def test_unknown(self):
        self.assertIsNone(sc.real_height("a silver robot"))
        self.assertIsNone(sc.real_height(""))

    def test_whole_words_only(self):
        self.assertIsNone(sc.real_height("a carpet"))  # not "car"


class UsableTest(unittest.TestCase):
    def test_cut_by_the_frame_or_too_small_are_left_out(self):
        refs = [ref("car", 0, 600, 200, 100), ref("car", 300, 600, 100, 60),
                ref("car", 500, 600, 100, 240), ref("person", 400, 600, 5, 10),
                ref("car", 700, 600, 100, 60)]
        kept = sc.usable(refs, 800, 840)
        self.assertEqual([r.box for r in kept], [(300, 600, 100, 60)])  # left edge, bottom,
        # too small, right edge

    def test_a_door_inside_a_car_is_a_car_door(self):
        refs = [ref("car", 100, 500, 200, 100), ref("door", 150, 510, 60, 80),
                ref("door", 400, 450, 50, 110)]
        kept = sc.usable(refs, 1000, 800)
        self.assertEqual([r.concept for r in kept], ["car", "door"])
        self.assertEqual(kept[1].box, (400, 450, 50, 110))


class FitTest(unittest.TestCase):
    def test_the_scale_grows_toward_the_bottom_on_a_ground_plane(self):
        # on a ground plane the px per metre grow linearly with the feet's height in the picture
        refs = [ref("person", 100, 700 - 68, 20, 68),  # feet 700: 40 px/m * 1.7 m
                ref("car", 300, 800 - 200, 300, 200)]  # feet 800: 133.3 px/m * 1.5 m
        s = sc.fit(refs)
        self.assertEqual(s.count, 2)
        self.assertAlmostEqual(s.per_metre(700), 40, delta=1)
        self.assertAlmostEqual(s.per_metre(800), 133.3, delta=1)
        self.assertEqual(s.height_px(750, 1.7), 147)  # 86.7 px/m half way

    def test_an_outlier_is_dropped(self):
        refs = [sc.Reference("car", (0, feet - h, 10, h))
                for feet, h in ((700, 15), (750, 30), (800, 45), (720, 200))]
        s = sc.fit(refs)
        self.assertEqual(s.count, 3)
        self.assertAlmostEqual(s.per_metre(750), 20, delta=1)

    def test_one_reference_assumes_eye_level(self):
        s = sc.fit([ref("person", 0, 700 - 170, 40, 170)])  # 100 px/m at feet 700
        self.assertEqual(s.count, 1)
        self.assertAlmostEqual(s.per_metre(700), 100)
        # the horizon is 1.5 m above those feet: 150 px higher, at 550
        self.assertAlmostEqual(s.per_metre(850), 200)

    def test_all_feet_on_one_line_use_the_median_at_eye_level(self):
        refs = [sc.Reference(concept, (0, 40, 10, 80)) for concept in ("person", "car", "bus")]
        s = sc.fit(refs)  # 47.1, 53.3 and 26.7 px/m at feet 120: the median is the person's
        self.assertEqual(s.count, 3)
        self.assertAlmostEqual(s.per_metre(120), 80 / 1.7, places=3)

    def test_nothing_to_fit(self):
        self.assertIsNone(sc.fit([]))

    def test_the_scale_never_goes_below_a_floor(self):
        s = sc.fit([ref("person", 0, 700 - 170, 40, 170)])
        self.assertGreater(s.per_metre(0), 0)

    def test_height_in_pixels(self):
        s = sc.fit([ref("person", 0, 700 - 170, 40, 170)])
        self.assertEqual(s.height_px(700, 1.7), 170)
        self.assertEqual(s.height_px(700, 0.6), 60)


class AskHeightTest(unittest.TestCase):
    """What the table does not know, the local model is asked (in metres, at temperature 0)."""

    class Client:
        def __init__(self, answer=None, fail=False):
            self.answer, self.fail, self.calls = answer, fail, []

        def chat(self, messages, json_mode=False, temperature=0.4):
            from krita_atelier.prompting.llm import LlmError
            self.calls.append((messages, json_mode, temperature))
            if self.fail:
                raise LlmError("down")
            return self.answer

    def test_the_answer_in_metres(self):
        from krita_atelier.prompting import sizes
        client = self.Client('{"metres": 1.85}')
        self.assertEqual(sizes.ask_real_height("un robot humanoide", client), 1.85)
        messages, json_mode, temperature = client.calls[0]
        self.assertTrue(json_mode)
        self.assertEqual(temperature, 0)
        self.assertIn("un robot humanoide", messages[-1]["content"])

    def test_nonsense_or_failure_is_none(self):
        from krita_atelier.prompting import sizes
        for answer in ('{"metres": 0}', '{"metres": 900}', '{"metres": "tall"}', "no", "{}"):
            self.assertIsNone(sizes.ask_real_height("x", self.Client(answer)), answer)
        self.assertIsNone(sizes.ask_real_height("x", self.Client(fail=True)))
        self.assertIsNone(sizes.ask_real_height("  ", self.Client('{"metres": 2}')))


if __name__ == "__main__":
    unittest.main()
