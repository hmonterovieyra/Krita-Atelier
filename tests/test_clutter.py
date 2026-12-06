import unittest

import json

from krita_atelier.operations import plan
from krita_atelier.vision import clutter
from krita_atelier.vision.analyze import VisionError
from tests.test_vision_analyze import PNG, FakeServer


class CategoriesTest(unittest.TestCase):
    def test_every_category_has_concepts_and_people_and_cars_start_unticked(self):
        keys = [category.key for category in clutter.CATEGORIES]
        self.assertEqual(keys, ["cables", "poles", "lamps", "signs", "trash", "cones", "antennas",
                                "people", "cars"])
        for category in clutter.CATEGORIES:
            self.assertTrue(category.concepts, category.key)
        unticked = [c.key for c in clutter.CATEGORIES if not c.ticked]
        self.assertEqual(unticked, ["people", "cars"])  # often the subject of the photo

    def test_cables_look_for_power_lines_and_cables(self):
        self.assertEqual(clutter.concepts(["cables"]), ["power line", "cable"])

    def test_concepts_follow_the_catalog_order_without_repeats(self):
        self.assertEqual(clutter.concepts(["lamps", "poles", "lamps"]),
                         ["utility pole", "street lamp"])

    def test_a_concept_belongs_to_the_category_that_looks_for_it(self):
        self.assertEqual(clutter.category_of("power line"), "cables")
        self.assertEqual(clutter.category_of("cable"), "cables")
        self.assertEqual(clutter.category_of("barrier"), "cones")
        self.assertEqual(clutter.category_of("cloud"), "cloud")  # unknown: the concept itself

    def test_klein_is_told_every_chosen_kind_and_the_users_own_words_in_catalog_order(self):
        # Klein removes what it is told to over the whole photo, with no mask (checked on a real
        # street: cables, poles and lamps went in one pass)
        self.assertEqual(clutter.removal_things(["poles", "cables"], " the  red kiosk "),
                         ["the power lines, electric cables and wires", "the utility poles",
                          "the red kiosk"])
        self.assertEqual(clutter.removal_things([], "a bin"), ["a bin"])
        # "Remove the cars" left them; "vehicles" with what they are took them out
        self.assertEqual(clutter.removal_things(["cars"]),
                         ["the vehicles: parked cars, vans and motorbikes"])

    def test_klein_is_told_to_keep_the_buildings_and_what_was_not_ticked(self):
        # naming "the cars" as kept made Klein keep the cars it was told to remove
        self.assertEqual(clutter.kept_things(["poles"]),
                         ["the buildings", "the people", "the cars"])
        self.assertEqual(clutter.kept_things(["people", "cars"]), ["the buildings"])

    def test_klein_needs_something_to_remove(self):
        with self.assertRaises(ValueError):
            clutter.removal_things([], "  ")
        with self.assertRaises(ValueError):
            clutter.removal_things(["clouds"])

    def test_unknown_or_no_category_raises(self):
        with self.assertRaises(ValueError):
            clutter.concepts(["clouds"])
        with self.assertRaises(ValueError):
            clutter.concepts([])


class PresentTest(FakeServer, unittest.TestCase):
    """The local vision model says which ticked kinds the photo shows before SAM looks: SAM finds
    something for every prompt (a wall scored over 0.7 as a signboard in a photo of two people)."""
    reply = json.dumps({"poles": True, "cables": True, "signs": False, "trash": True,
                        "lamps": "yes"})

    def test_keeps_only_the_ticked_kinds_the_model_answers_true_in_catalog_order(self):
        found = clutter.present(PNG, ["lamps", "signs", "poles", "cables"], self.client())
        self.assertEqual(found, ["cables", "poles"])  # "trash" not ticked, "yes" is not true
        request = self.rec.last()
        (message,) = request["messages"]
        self.assertIn('"cables": bool, "poles": bool, "lamps": bool, "signs": bool',
                      message["content"])
        self.assertIn("cables = electric cables or power lines hanging outdoors",
                      message["content"])
        self.assertNotIn("trash", message["content"])  # only what is ticked is asked
        self.assertEqual(len(message["images"]), 1)
        self.assertEqual(request["options"]["temperature"], 0)


class PresentFailsTest(FakeServer, unittest.TestCase):
    reply = "not json"

    def test_an_unusable_answer_raises(self):
        with self.assertRaises(VisionError):
            clutter.present(PNG, ["cables"], self.client())


class TileBoxesTest(unittest.TestCase):
    def test_tiles_cover_the_picture_with_overlap(self):
        boxes = plan.tile_boxes(1216, 832, tile=512, overlap=64)
        self.assertEqual(boxes, [(0, 0, 512, 512), (448, 0, 512, 512), (704, 0, 512, 512),
                                 (0, 320, 512, 512), (448, 320, 512, 512), (704, 320, 512, 512)])

    def test_a_small_picture_is_one_tile(self):
        self.assertEqual(plan.tile_boxes(300, 200), [(0, 0, 300, 200)])

    def test_a_narrow_picture_keeps_its_short_side(self):
        self.assertEqual(plan.tile_boxes(1000, 300, tile=512, overlap=64),
                         [(0, 0, 512, 300), (448, 0, 512, 300), (488, 0, 512, 300)])


class CleanupSizeTest(unittest.TestCase):
    def test_large_photos_are_cleaned_at_2048_on_the_long_side(self):
        self.assertEqual(plan.cleanup_size(4288, 2848), (2048, 1360))
        self.assertEqual(plan.cleanup_size(1216, 832), (1216, 832))

    def test_the_mask_grows_a_little_with_the_picture(self):
        self.assertEqual(plan.cleanup_grow(1216, 832), 4)
        self.assertEqual(plan.cleanup_grow(300, 200), 2)
        self.assertEqual(plan.cleanup_grow(4288, 2848), 13)


if __name__ == "__main__":
    unittest.main()
