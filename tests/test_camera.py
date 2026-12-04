"""Move the camera's pure parts: the moves and their limits, the presets and Klein's fill words."""
import unittest

from krita_atelier.workbench import camera as cam


class MoveTest(unittest.TestCase):
    def test_a_move_checks_its_limits(self):
        cam.Move(yaw=30, pitch=-25, dolly=0.4, truck_x=-0.3, truck_y=0.3)
        for bad in (dict(yaw=31), dict(pitch=26), dict(dolly=-0.41), dict(truck_x=0.31),
                    dict(truck_y=-0.31), dict(fov=0), dict(fov=171)):
            with self.assertRaises(ValueError, msg=bad):
                cam.Move(**bad)

    def test_no_move_is_still(self):
        self.assertTrue(cam.Move().still())
        self.assertFalse(cam.Move(yaw=1).still())

    def test_presets_are_moves_and_each_one_moves(self):
        self.assertEqual(list(cam.PRESETS), ["orbit_left", "orbit_right", "higher", "lower",
                                             "closer", "farther", "step_left", "step_right"])
        for name, move in cam.PRESETS.items():
            self.assertIsInstance(move, cam.Move)
            self.assertFalse(move.still(), name)
        self.assertLess(cam.PRESETS["orbit_left"].yaw, 0)
        self.assertGreater(cam.PRESETS["closer"].dolly, 0)

    def test_working_size_keeps_proportions_within_the_cap(self):
        self.assertEqual(cam.working_size(4225, 1948), (2048, 944))
        self.assertEqual(cam.working_size(1000, 800), (1000, 800))
        self.assertEqual(cam.working_size(1500, 3000), (1024, 2048))

    def test_klein_repaints_only_the_filled_areas(self):
        text = cam.fill_instruction()
        self.assertIn("filled in automatically", text)
        self.assertIn("unchanged", text)

    def test_presets_stay_small_enough_for_a_portrait(self):
        for name, move in cam.PRESETS.items():
            self.assertLessEqual(abs(move.yaw), 8, name)
            self.assertLessEqual(abs(move.pitch), 6, name)
            self.assertLessEqual(abs(move.truck_x), 0.08, name)

    def test_a_move_round_trips_through_plain_data(self):
        move = cam.Move(yaw=-12, dolly=0.2)
        self.assertEqual(cam.from_dict(cam.to_dict(move)), move)
