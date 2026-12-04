"""The quality judge's ComfyUI node (comfyui_nodes/atelier_judge): seam and drift of each variant
against the original. Needs torch, so it runs with ComfyUI's Python:

    ~/.local/share/krita/ai_diffusion/server/venv/bin/python -m unittest tests.test_judge_node

(identity needs InsightFace's buffalo_l and a real face: it is checked on a real photo instead).
"""
import importlib.util
import json
import unittest
from pathlib import Path

try:
    import torch
except ImportError:  # the plugin's Python
    torch = None

NODE = Path(__file__).resolve().parents[1] / "comfyui_nodes" / "atelier_judge" / "__init__.py"


def load_node():
    spec = importlib.util.spec_from_file_location("atelier_judge_under_test", NODE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(torch is not None, "needs torch (run with ComfyUI's Python)")
class JudgeNodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = load_node()

    def setUp(self):
        self.original = torch.full((1, 64, 64, 3), 0.5)
        self.mask = torch.zeros(1, 64, 64)
        self.mask[:, 16:48, 16:48] = 1.0

    def test_the_original_itself_has_no_seam_and_no_drift(self):
        m = self.node.measures(self.original, self.original.clone(), self.mask, faces=None)[0]
        self.assertAlmostEqual(m["seam"], 0.0, places=4)
        self.assertAlmostEqual(m["drift"], 0.0, places=4)
        self.assertIsNone(m["identity"])

    def test_a_patch_that_jumps_at_the_edge_has_a_seam(self):
        smooth = self.original.clone()
        jump = self.original.clone()
        jump[:, 16:48, 16:48, :] = 0.9  # a hard square at the region's edge
        a, b = self.node.measures(self.original, torch.cat([smooth, jump]), self.mask, faces=None)
        self.assertGreater(b["seam"], a["seam"] + 0.01)

    def test_changes_outside_the_region_are_drift(self):
        moved = self.original.clone()
        moved[:, :8, :, :] = 0.1  # outside the region
        m = self.node.measures(self.original, moved, self.mask, faces=None)[0]
        self.assertGreater(m["drift"], 0.02)

    def test_identity_comes_from_the_face_embedder(self):
        class Faces:
            def embedding(self, image):
                return torch.tensor([1.0, 0.0]) if float(image.mean()) < 0.6 else torch.tensor([0.0, 1.0])
        other = torch.full((1, 64, 64, 3), 0.9)
        same, different = self.node.measures(self.original, torch.cat([self.original, other]),
                                             self.mask, faces=Faces())
        self.assertAlmostEqual(same["identity"], 1.0, places=4)
        self.assertAlmostEqual(different["identity"], 0.0, places=4)

    def test_the_node_shows_the_measures_as_json(self):
        out = self.node.AtelierJudge().run(self.original, self.original.clone(), self.mask)
        measures = json.loads(out["ui"]["measures"][0])
        self.assertEqual(len(measures), 1)
        self.assertEqual(sorted(measures[0]), ["drift", "identity", "seam"])
        self.assertIn("AtelierJudge", self.node.NODE_CLASS_MAPPINGS)
