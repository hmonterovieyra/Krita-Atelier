"""What to detect (the vision model's listing, the user's text, the defaults) and the part tree."""
import json
import unittest

from krita_atelier.vision import inventory as inv


class FakeVision:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def chat(self, messages, json_mode=False, temperature=0.4):
        self.calls.append(messages)
        return self.reply


class ListingTest(unittest.TestCase):
    def test_the_model_listing_becomes_objects_with_their_parts(self):
        reply = json.dumps({"objects": [
            {"name": "Woman", "parts": ["face", "Hair", "hand", "hand", "dress"]},
            {"name": "clock", "parts": ["dial", "hands"]},
            {"name": "woman", "parts": ["foot"]}]})
        listing = inv.list_objects(b"PNG", FakeVision(reply))
        self.assertEqual(listing, [("woman", ["face", "hair", "hand", "dress", "foot"]),
                                   ("clock", ["dial", "hands"])])

    def test_the_model_also_names_each_item_in_the_users_language(self):
        reply = json.dumps({"objects": [
            {"name": "woman", "label": "mujer",
             "parts": [{"name": "face", "label": "cara"}, {"name": "dress", "label": "vestido"}, "hair"]}]})
        vision = FakeVision(reply)
        listing = inv.list_objects(b"PNG", vision, language="es")
        self.assertEqual(listing, [("woman", ["face", "dress", "hair"])])  # SAM still gets English
        self.assertEqual(listing.labels, {"woman": "mujer", "face": "cara", "dress": "vestido"})
        self.assertIn("Spanish", vision.calls[0][-1]["content"])

    def test_labels_come_from_the_model_then_a_dictionary_then_the_name(self):
        labels = {"woman": "mujer"}
        self.assertEqual(inv.label("woman", labels, "es"), "mujer")
        self.assertEqual(inv.label("face", {}, "es"), "cara")
        self.assertEqual(inv.label("hands", {}, "es"), "manos")
        self.assertEqual(inv.label("sprocket", {}, "es"), "sprocket")
        self.assertEqual(inv.label("face", {"face": "cara"}, "en"), "face")  # English UI: the name

    def test_the_image_and_the_users_request_reach_the_model(self):
        vision = FakeVision('{"objects": []}')
        inv.list_objects(b"PNG", vision, request="las manos y el reloj")
        user = vision.calls[0][-1]
        self.assertTrue(user["images"])
        self.assertIn("las manos y el reloj", user["content"])

    def test_a_bad_answer_is_an_error_not_an_empty_list(self):
        with self.assertRaises(inv.InventoryError):
            inv.list_objects(b"PNG", FakeVision("no json here"))

    def test_the_lists_are_bounded(self):
        reply = json.dumps({"objects": [{"name": f"o{i}", "parts": [f"p{j}" for j in range(20)]}
                                        for i in range(20)]})
        listing = inv.list_objects(b"PNG", FakeVision(reply))
        self.assertEqual(len(listing), inv.MAX_OBJECTS)
        self.assertEqual(len(listing[0][1]), inv.MAX_PARTS)

    def test_without_the_model_people_and_animals_are_looked_for(self):
        names = [name for name, _ in inv.DEFAULT_LISTING]
        self.assertEqual(names, ["person", "animal"])
        self.assertIn("face", dict(inv.DEFAULT_LISTING)["person"])

    def test_the_users_text_is_objects_and_optional_parts(self):
        self.assertEqual(inv.parse_request("clock: dial, hands; person: face. bird"),
                         [("clock", ["dial", "hands"]), ("person", ["face"]), ("bird", [])])
        self.assertEqual(inv.parse_request("  "), [])

    def test_concepts_are_each_name_once(self):
        self.assertEqual(inv.concepts([("person", ["face", "hand"]), ("dog", ["face"])]),
                         ["person", "face", "hand", "dog"])


class TreeTest(unittest.TestCase):
    def test_each_part_hangs_from_the_object_that_contains_it(self):
        listing = [("person", ["face", "hand"]), ("dog", ["face"])]
        found = {"person": [(100, 0, 200, 400)], "dog": [(400, 200, 200, 200)],
                 "face": [(150, 20, 60, 60), (450, 220, 50, 50)], "hand": [(120, 300, 30, 30)]}
        tree = inv.build_tree(listing, found)
        self.assertEqual([(i.key, i.name, i.parent) for i in tree], [
            ("person-1", "person", None), ("face-1", "face", "person-1"), ("hand-1", "hand", "person-1"),
            ("dog-1", "dog", None), ("face-2", "face", "dog-1")])

    def test_a_part_outside_every_object_stands_alone(self):
        tree = inv.build_tree([("person", ["hand"])], {"person": [(0, 0, 50, 50)],
                                                       "hand": [(300, 300, 20, 20)]})
        self.assertEqual([(i.name, i.parent) for i in tree], [("person", None), ("hand", None)])

    def test_the_smallest_container_wins(self):
        tree = inv.build_tree([("table", ["cup"]), ("room", ["cup"])],
                              {"room": [(0, 0, 1000, 1000)], "table": [(100, 100, 300, 200)],
                               "cup": [(150, 120, 40, 40)]})
        self.assertEqual({i.name: i.parent for i in tree}["cup"], "table-1")

    def test_an_object_named_as_a_part_elsewhere_is_listed_once(self):
        tree = inv.build_tree([("person", ["hand"]), ("hand", [])], {"person": [(0, 0, 100, 100)],
                                                                     "hand": [(10, 10, 20, 20)]})
        self.assertEqual([(i.name, i.parent) for i in tree], [("person", None), ("hand", "person-1")])

    def test_nothing_found_is_an_empty_tree(self):
        self.assertEqual(inv.build_tree([("person", ["face"])], {}), [])


if __name__ == "__main__":
    unittest.main()
