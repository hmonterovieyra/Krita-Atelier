"""The light transfer node (comfyui_nodes/atelier_lighttransfer): a relit picture's light over a
photo's own detail, split along the photo's edges. Needs torch, so it runs with ComfyUI's Python:

    ~/.local/share/krita/ai_diffusion/server/venv/bin/python -m unittest tests.test_lighttransfer_node

and is skipped by the plugin's own Python (no torch).
"""
import importlib.util
import unittest
from pathlib import Path

try:
    import torch
except ImportError:  # the plugin's Python
    torch = None

NODE = (Path(__file__).resolve().parents[1] / "comfyui_nodes" / "atelier_lighttransfer"
        / "__init__.py")


def load_node():
    spec = importlib.util.spec_from_file_location("atelier_lighttransfer_under_test", NODE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def textured(width=120, height=80, seed=3):
    """A photo: a dark left half (0.25) and a bright right half (0.75), with a fine texture."""
    generator = torch.Generator().manual_seed(seed)
    photo = torch.full((1, height, width, 3), 0.25)
    photo[:, :, width // 2:, :] = 0.75
    photo += (torch.rand((1, height, width, 1), generator=generator) - 0.5) * 0.1
    return photo.clamp(0, 1)


def recombined(light, detail):
    """What Krita shows: the detail in Grain merge over the light."""
    return (light + detail - 0.5).clamp(0, 1)


@unittest.skipUnless(torch is not None, "needs torch (run with ComfyUI's Python)")
class LightTransferTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = load_node()

    def test_the_same_light_gives_the_photo_back(self):
        photo = textured()
        light, detail = self.node.transfer(photo, photo.clone(), radius=6)
        self.assertEqual(tuple(light.shape), tuple(photo.shape))
        self.assertEqual(tuple(detail.shape), tuple(photo.shape))
        self.assertLess(float((recombined(light, detail) - photo).abs().max()), 2 / 255)

    def test_a_darker_light_on_one_side_leaves_no_halo_on_the_other(self):
        photo = textured()
        relit = photo.clone()
        relit[:, :, :60, :] = 0.05  # the new light darkens the left half only
        light, detail = self.node.transfer(photo, relit, radius=12)
        out = recombined(light, detail)
        right_edge = out[0, :, 60:63, :].mean()  # the 3 columns right of the edge
        self.assertGreater(float(right_edge), 0.70)  # a blur would pull them towards 0.4
        self.assertLess(float(out[0, :, :55, :].mean()), 0.15)  # the dark light is there

    def test_the_photo_s_texture_survives_the_new_light(self):
        photo = textured()
        relit = torch.full_like(photo, 0.5)  # a flat picture: no detail of its own
        light, detail = self.node.transfer(photo, relit, radius=12)
        out = recombined(light, detail)
        inside = (slice(10, 70), slice(70, 110))
        photo_texture = float(photo[0][inside].std())
        self.assertGreater(float(out[0][inside].std()), 0.7 * photo_texture)

    def test_a_smaller_relit_picture_is_scaled_to_the_photo(self):
        photo = textured()
        relit = torch.full((1, 40, 60, 3), 0.5)
        light, detail = self.node.transfer(photo, relit, radius=4)
        self.assertEqual(tuple(light.shape), tuple(photo.shape))

    def test_the_node_returns_the_light_and_the_detail(self):
        photo = textured()
        light, detail = self.node.AtelierLightTransfer().run(photo, photo.clone(), 6, 0.004)
        self.assertEqual(tuple(detail.shape), tuple(photo.shape))
        self.assertIn("AtelierLightTransfer", self.node.NODE_CLASS_MAPPINGS)

    def test_wrong_inputs_say_so(self):
        photo = textured()
        with self.assertRaises(ValueError):
            self.node.transfer(photo, photo, radius=0)
        with self.assertRaises(ValueError):
            self.node.transfer(photo, photo[..., :1], radius=4)


if __name__ == "__main__":
    unittest.main()
