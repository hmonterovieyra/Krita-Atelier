"""Reduce noise: Krita's wavelet noise reducer, or a 1x AI model, and the layers they become
(pure Python)."""
import unittest

from krita_atelier.imaging import denoise as dn


class DenoiseTest(unittest.TestCase):
    def test_methods_and_range(self):
        self.assertEqual(dn.METHODS, ("wavelet", "ai"))
        self.assertEqual(dn.STRENGTH_RANGE, (0, 100))
        self.assertEqual(dn.Denoise(), dn.Denoise("wavelet", 50))
        with self.assertRaises(ValueError):
            dn.Denoise("median")
        with self.assertRaises(ValueError):
            dn.Denoise(strength=101)

    def test_wavelet_strength_is_its_threshold(self):
        # measured on a real crop with sensor-like noise: 8 mild, 20 clean with the detail kept,
        # 40 starts to wash the picture
        self.assertEqual(dn.layer(dn.Denoise("wavelet", 50)),
                         dn.Layer("waveletnoisereducer", {"threshold": 20.0}, 255))
        self.assertEqual(dn.layer(dn.Denoise("wavelet", 100)).properties["threshold"], 40.0)

    def test_the_ai_result_is_dosed_by_its_opacity(self):
        self.assertEqual(dn.layer(dn.Denoise("ai", 40)), dn.Layer(None, {}, 102))

    def test_what_needs_the_layer_made_again(self):
        self.assertFalse(dn.rebuild(dn.Denoise("wavelet", 10), dn.Denoise("wavelet", 90)))
        self.assertFalse(dn.rebuild(dn.Denoise("ai", 10), dn.Denoise("ai", 90)))  # opacity
        self.assertTrue(dn.rebuild(dn.Denoise("wavelet", 10), dn.Denoise("ai", 10)))


if __name__ == "__main__":
    unittest.main()
