"""The reprojection node (comfyui_nodes/atelier_reproject): a photo and its depth seen from a moved
camera. Needs torch, so it runs with ComfyUI's Python:

    ~/.local/share/krita/ai_diffusion/server/venv/bin/python -m unittest tests.test_reproject_node

and is skipped by the plugin's own Python (no torch).
"""
import importlib.util
import unittest
from pathlib import Path

try:
    import torch
except ImportError:  # the plugin's Python
    torch = None

NODE = Path(__file__).resolve().parents[1] / "comfyui_nodes" / "atelier_reproject" / "__init__.py"


def load_node():
    spec = importlib.util.spec_from_file_location("atelier_reproject_under_test", NODE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scene(width=96, height=64):
    """A far grey wall (depth 0.1) with a near white square in the middle (depth 1.0)."""
    image = torch.full((1, height, width, 3), 0.4)
    depth = torch.full((1, height, width, 3), 0.1)
    box = (slice(height // 2 - 10, height // 2 + 10), slice(width // 2 - 10, width // 2 + 10))
    image[0, box[0], box[1], :] = 1.0
    depth[0, box[0], box[1], :] = 1.0
    return image, depth


def square_columns(image):
    """The columns where the white square is seen."""
    white = (image[0, :, :, 0] > 0.9).any(dim=0)
    return white.nonzero().flatten().tolist()


@unittest.skipUnless(torch is not None, "needs torch (run with ComfyUI's Python)")
class ReprojectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = load_node()

    def move(self, image, depth, **kw):
        args = dict(yaw=0.0, pitch=0.0, dolly=0.0, truck_x=0.0, truck_y=0.0, fov=50.0)
        args.update(kw)
        return self.node.reproject(image, depth, **args)

    def test_no_move_is_the_photo_itself(self):
        image, depth = scene()
        moved, holes = self.move(image, depth)
        self.assertEqual(tuple(moved.shape), tuple(image.shape))
        self.assertTrue(torch.allclose(moved, image, atol=1e-4))
        self.assertEqual(float(holes.sum()), 0.0)
        self.assertEqual(tuple(holes.shape), (1, 64, 96))

    def test_moving_sideways_shifts_near_things_more_than_far_ones(self):
        image, depth = scene()
        moved, holes = self.move(image, depth, truck_x=0.2)
        before, after = square_columns(image), square_columns(moved)
        self.assertLess(after[0], before[0])  # the camera goes right: things go left
        wall_shift = self._wall_shift(moved)
        self.assertGreater(before[0] - after[0], wall_shift + 2)  # parallax
        self.assertGreater(float(holes.sum()), 0)  # behind the square, where it was

    def _wall_shift(self, moved):
        """How far a far column moved: the wall is uniform, so measure its edge hole instead."""
        right_edge = moved[0, :, -12:, 0]
        return int((right_edge == 0).all(dim=0).sum())

    def test_uncovered_areas_are_holes_and_black(self):
        image, depth = scene()
        moved, holes = self.move(image, depth, yaw=12.0)
        mask = holes[0] > 0.5
        self.assertTrue(mask.any())
        self.assertEqual(float(moved[0][mask].abs().sum()), 0.0)
        self.assertTrue(((holes == 0) | (holes == 1)).all())

    def test_dolly_in_makes_the_near_square_bigger(self):
        image, depth = scene()
        moved, _ = self.move(image, depth, dolly=0.3)
        self.assertGreater(len(square_columns(moved)), len(square_columns(image)))

    def test_orbit_turns_around_the_subject(self):
        image, depth = scene()
        left, _ = self.move(image, depth, yaw=-10.0)
        right, _ = self.move(image, depth, yaw=10.0)
        centre = image.shape[2] / 2
        # orbiting keeps the subject (at the pivot) near the centre, the wall swings past it
        for moved in (left, right):
            columns = square_columns(moved)
            self.assertLess(abs((columns[0] + columns[-1]) / 2 - centre), 6)
        self.assertFalse(torch.allclose(left, right))

    def test_pixels_on_a_depth_edge_are_dropped_not_stretched(self):
        image, depth = scene()
        # a soft depth edge, as DA3's depth scaled up has: a 3 px ramp right of the square (the
        # side the move uncovers), whose pixels (0.15) belong neither to the square nor the wall
        rows, right = slice(22, 42), 48 + 10
        for i, d in enumerate((0.8, 0.55, 0.3)):
            depth[0, rows, right + i, :] = d
            image[0, rows, right + i, :] = 0.15
        moved, holes = self.move(image, depth, truck_x=0.2)
        streak = ((moved[0, :, :, 0] - 0.15).abs() < 0.02).sum()
        self.assertEqual(int(streak), 0)
        still, still_holes = self.move(image, depth)
        self.assertTrue(torch.allclose(still, image, atol=1e-4))  # no move drops nothing

    def test_the_node_returns_an_image_and_a_mask(self):
        image, depth = scene()
        node = self.node.AtelierReproject()
        moved, holes = node.run(image, depth, 5.0, 0.0, 0.0, 0.0, 0.0, 50.0)
        self.assertEqual(tuple(moved.shape), tuple(image.shape))
        self.assertEqual(tuple(holes.shape), (1, 64, 96))
        self.assertIn("AtelierReproject", self.node.NODE_CLASS_MAPPINGS)

    def test_wrong_inputs_say_so(self):
        image, depth = scene()
        with self.assertRaises(ValueError):
            self.move(image, depth[:, :32])
        with self.assertRaises(ValueError):
            self.move(image, depth, fov=0.0)


if __name__ == "__main__":
    unittest.main()
