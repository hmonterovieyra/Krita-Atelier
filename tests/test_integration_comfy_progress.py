"""Real ComfyUI progress over the websocket: a small txt2img job reports its sampler steps.

Skipped unless ATELIER_COMFY_IT=1 (ComfyUI at http://127.0.0.1:8188).
"""
import os
import unittest

from krita_atelier.comfyui import workflows as wf
from krita_atelier.comfyui.client import ComfyClient

ENABLED = os.environ.get("ATELIER_COMFY_IT") == "1"
CKPT = os.environ.get("ATELIER_CHECKPOINT", "RealVisXL_V5.0_fp16.safetensors")


@unittest.skipUnless(ENABLED, "set ATELIER_COMFY_IT=1 to run against the real ComfyUI")
class RealComfyProgressTest(unittest.TestCase):
    def test_txt2img_reports_sampler_steps(self):
        seen = []
        graph = wf.text_to_image(wf.Sampler(CKPT, seed=7, steps=4), "a red apple on a table", "blurry", 512, 512)
        images = ComfyClient().run(graph, timeout=300, progress=lambda v, m: seen.append((v, m)))
        self.assertTrue(images)
        self.assertTrue(seen, "no progress message received over the websocket")
        self.assertIn((4, 4), seen)
        self.assertTrue(all(m == 4 and 0 <= v <= 4 for v, m in seen), seen)


if __name__ == "__main__":
    unittest.main()
