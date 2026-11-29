"""How strong each finishing effect is made: plan.finishing_settings scales the filter's own
values (not only the layer's opacity), 100 % being the effect as it was before the setting."""
import unittest

from krita_atelier.operations import plan


class FinishingStrengthTest(unittest.TestCase):
    def test_full_strength_is_the_previous_effect(self):
        self.assertEqual(plan.finishing_settings("tone", 100),
                         {"gammavalue": 1.4, "outblackvalue": 0, "outwhitevalue": 250})
        self.assertEqual(plan.finishing_settings("focus", 100),
                         {"amount": 1.0, "halfSize": 3, "threshold": 0, "lightnessOnly": False})
        self.assertEqual(plan.finishing_settings("depth_of_field", 100),
                         {"horizRadius": 16, "vertRadius": 16, "lockAspect": True})
        self.assertEqual(plan.finishing_settings("vignette", 100), {"opacity": 120})
        self.assertEqual(plan.finishing_settings("grain", 100), {"opacity": 90})

    def test_more_strength_makes_the_filter_itself_stronger(self):
        self.assertAlmostEqual(plan.finishing_settings("tone", 200)["gammavalue"], 1.8)
        self.assertEqual(plan.finishing_settings("tone", 200)["outwhitevalue"], 245)
        self.assertAlmostEqual(plan.finishing_settings("focus", 200)["amount"], 2.0)
        self.assertEqual(plan.finishing_settings("depth_of_field", 200)["horizRadius"], 32)
        self.assertEqual(plan.finishing_settings("depth_of_field", 200)["vertRadius"], 32)
        self.assertEqual(plan.finishing_settings("vignette", 200)["opacity"], 240)
        self.assertEqual(plan.finishing_settings("grain", 200)["opacity"], 180)

    def test_less_strength_makes_it_weaker_and_never_nothing(self):
        self.assertAlmostEqual(plan.finishing_settings("tone", 50)["gammavalue"], 1.2)
        self.assertAlmostEqual(plan.finishing_settings("focus", 50)["amount"], 0.5)
        self.assertEqual(plan.finishing_settings("depth_of_field", 50)["horizRadius"], 8)
        low = plan.finishing_settings("depth_of_field", plan.FINISHING_STRENGTH_RANGE[0])
        self.assertGreaterEqual(low["horizRadius"], 1)

    def test_strength_outside_the_range_is_clamped(self):
        lowest, highest = plan.FINISHING_STRENGTH_RANGE
        self.assertEqual(plan.finishing_settings("focus", 1000),
                         plan.finishing_settings("focus", highest))
        self.assertEqual(plan.finishing_settings("focus", -5),
                         plan.finishing_settings("focus", lowest))
        self.assertLessEqual(plan.finishing_settings("vignette", 1000)["opacity"], 255)

    def test_an_unknown_effect_is_refused(self):
        with self.assertRaises(ValueError):
            plan.finishing_settings("sparkle", 100)


if __name__ == "__main__":
    unittest.main()
