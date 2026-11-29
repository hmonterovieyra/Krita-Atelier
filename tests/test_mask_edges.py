"""Refine edge: how a mask's edge is feathered, hardened and shifted (pure Python)."""
import unittest

from krita_atelier.workbench import mask_edges as me


class StepsTest(unittest.TestCase):
    def test_nothing_to_do_at_zero(self):
        self.assertEqual(me.steps({}, 1000), [])
        self.assertEqual(me.steps({"feather": 0, "hardness": 0, "shift": 0}, 1000), [])

    def test_order_shift_then_feather_then_hardness(self):
        # hardness last: it hardens a feathered or brushed-soft edge (before the feather it
        # changed nothing on a hard mask)
        kinds = [s[0] for s in me.steps({"feather": 50, "hardness": 50, "shift": 50}, 1000)]
        self.assertEqual(kinds, ["blur", "table", "blur", "table"])

    def test_feather_grows_with_the_value_and_the_mask(self):
        small = me.steps({"feather": 20}, 1000)[0]
        big = me.steps({"feather": 100}, 1000)[0]
        bigger_mask = me.steps({"feather": 20}, 4000)[0]
        self.assertEqual(small[0], "blur")
        self.assertLess(small[1], big[1])
        self.assertLess(small[1], bigger_mask[1])
        self.assertGreaterEqual(me.steps({"feather": 1}, 50)[0][1], 2)  # never below Qt's 2

    def test_out_of_range(self):
        for values in ({"feather": -1}, {"hardness": 101}, {"shift": 101}, {"other": 1}):
            with self.assertRaises(ValueError):
                me.steps(values, 1000)


class TablesTest(unittest.TestCase):
    def test_hardness_steepens_around_the_middle(self):
        table = me.hardness_table(100)
        self.assertEqual(len(table), 256)
        self.assertEqual((table[0], table[255]), (0, 255))
        self.assertEqual(table[100], 0)  # the soft part of the edge is gone
        self.assertEqual(table[160], 255)
        self.assertEqual(me.hardness_table(0), bytes(range(256)))
        half = me.hardness_table(50)
        self.assertTrue(table[110] <= half[110] < 110)
        self.assertEqual(list(half), sorted(half))  # never turns an edge inside out

    def test_grow_and_shrink(self):
        grow, shrink = me.shift_table(50), me.shift_table(-50)
        self.assertEqual((grow[0], shrink[0]), (0, 0))
        self.assertEqual((grow[255], shrink[255]), (255, 255))
        self.assertEqual(grow[64], 255)  # a little covered after the blur: inside
        self.assertEqual(shrink[192], 0)  # not almost fully covered: outside
        self.assertEqual(list(grow), sorted(grow))
        self.assertEqual(list(shrink), sorted(shrink))
        self.assertEqual(me.steps({"shift": -50}, 1000)[1], ("table", shrink))


if __name__ == "__main__":
    unittest.main()
