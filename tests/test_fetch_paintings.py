"""The pure part of scripts/fetch_paintings.py: where to look for a paint-only detail in a painting
and which candidate to keep. The network and the vision model are not called here."""
import unittest

from scripts import fetch_paintings as fp


class WindowsTest(unittest.TestCase):
    def test_every_window_is_inside_the_painting_and_wide_enough(self):
        boxes = fp.windows()
        self.assertGreaterEqual(len(boxes), 9)
        for x0, y0, x1, y1 in boxes:
            self.assertTrue(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1, (x0, y0, x1, y1))
            self.assertGreaterEqual(min(x1 - x0, y1 - y0), 0.2)  # enough paint to read a style

    def test_windows_cover_the_corners_and_the_middle(self):
        boxes = fp.windows()
        self.assertTrue(any(b[0] == 0 and b[1] == 0 for b in boxes))
        self.assertTrue(any(b[2] == 1 and b[3] == 1 for b in boxes))


    def test_the_deep_pass_adds_smaller_windows_still_wide_enough(self):
        normal, deep = fp.windows(), fp.windows(deep=True)
        self.assertTrue(set(normal) < set(deep))
        small = [b for b in deep if b not in normal]
        self.assertGreaterEqual(len(small), 16)
        for x0, y0, x1, y1 in small:
            self.assertTrue(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1, (x0, y0, x1, y1))
            self.assertGreaterEqual(min(x1 - x0, y1 - y0), 0.2)


class TextureTest(unittest.TestCase):
    def test_brushwork_scores_above_a_flat_area(self):
        flat = bytes([120] * 64)
        strokes = bytes((40 if (x + y) % 3 else 200) for y in range(8) for x in range(8))
        self.assertGreater(fp.texture(strokes, 8, 8), fp.texture(flat, 8, 8))
        self.assertEqual(fp.texture(flat, 8, 8), 0)


class ChooseTest(unittest.TestCase):
    def test_the_richest_clean_window_wins(self):
        scored = [((0, 0, 0.4, 0.4), 30.0), ((0.6, 0, 1, 0.4), 50.0), ((0, 0.6, 0.4, 1), 40.0)]
        clean = {(0, 0, 0.4, 0.4): True, (0.6, 0, 1, 0.4): False, (0, 0.6, 0.4, 1): True}
        self.assertEqual(fp.choose(scored, lambda box: clean[box]), (0, 0.6, 0.4, 1))

    def test_the_vision_check_runs_richest_first_and_stops_at_the_first_clean(self):
        asked = []
        scored = [((0, 0, 0.4, 0.4), 10.0), ((0.6, 0, 1, 0.4), 50.0), ((0, 0.6, 0.4, 1), 40.0)]
        fp.choose(scored, lambda box: asked.append(box) or box == (0, 0.6, 0.4, 1))
        self.assertEqual(asked, [(0.6, 0, 1, 0.4), (0, 0.6, 0.4, 1)])

    def test_at_most_the_richest_few_windows_are_asked(self):
        asked = []
        scored = [((i / 100, 0, i / 100 + 0.3, 0.3), 100.0 - i) for i in range(12)]
        self.assertIsNone(fp.choose(scored, lambda box: asked.append(box) or False))
        self.assertEqual(len(asked), fp.TOP_WINDOWS)
        self.assertEqual(asked[0], scored[0][0])

    def test_the_deep_pass_asks_more_windows(self):
        asked = []
        scored = [((i / 100, 0, i / 100 + 0.3, 0.3), 100.0 - i) for i in range(30)]
        fp.choose(scored, lambda box: asked.append(box) or False, top=fp.DEEP_TOP_WINDOWS)
        self.assertEqual(len(asked), fp.DEEP_TOP_WINDOWS)
        self.assertGreater(fp.DEEP_TOP_WINDOWS, fp.TOP_WINDOWS)

    def test_no_clean_window_is_none(self):
        self.assertIsNone(fp.choose([((0, 0, 0.4, 0.4), 9.0)], lambda box: False))

    def test_too_flat_windows_are_never_asked(self):
        asked = []
        self.assertIsNone(fp.choose([((0, 0, 0.4, 0.4), fp.MIN_TEXTURE - 1)],
                                    lambda box: asked.append(box) or True))
        self.assertEqual(asked, [])


class LicenceTest(unittest.TestCase):
    def test_only_public_domain_passes(self):
        for ok in ("Public domain", "Public Domain", "public domain"):
            self.assertTrue(fp.public_domain(ok), ok)
        for bad in ("CC BY-SA 4.0", "", None, "CC0"):
            self.assertFalse(fp.public_domain(bad), bad)


class DeathMatchTest(unittest.TestCase):
    def test_an_exact_year_must_match_and_an_approximate_one_may_differ_by_three(self):
        self.assertTrue(fp.died_in(1890, "1853–1890"))
        self.assertFalse(fp.died_in(1891, "1853–1890"))
        self.assertTrue(fp.died_in(1428, "c. 1360–1430"))  # Andrei Rublev on Wikidata
        self.assertFalse(fp.died_in(1420, "c. 1360–1430"))
        self.assertFalse(fp.died_in(None, "1853–1890"))


class AnswerTest(unittest.TestCase):
    def test_the_vision_answer_is_read_strictly(self):
        self.assertTrue(fp.clean_answer("no"))
        self.assertTrue(fp.clean_answer("No."))
        for text in ("yes", "Yes, a face", "no faces but a signature: yes", "", "maybe"):
            self.assertFalse(fp.clean_answer(text), text)


if __name__ == "__main__":
    unittest.main()
