import unittest

from krita_atelier.ui import catalog_menu as menu
from krita_atelier.ui.i18n import STRINGS


def find(nodes, node_id):
    return next(n for n in nodes if n.id == node_id)


class MenuTreeTest(unittest.TestCase):
    def test_by_painter_lists_artists_with_their_facets(self):
        tree = menu.tree("painter", "en")
        picasso = find(tree, "pablo_picasso")
        self.assertEqual(picasso.name, "Pablo Picasso")
        ids = [c.id for c in picasso.children]
        self.assertIn("pablo_picasso:tauromaquia", ids)
        self.assertIn("pablo_picasso:blue_period", ids)
        self.assertGreaterEqual(len(tree), 150)

    def test_by_style_lists_styles_with_their_artists(self):
        tree = menu.tree("style", "es")
        surrealism = find(tree, "surrealism")
        self.assertEqual(surrealism.name, "Surrealismo")
        ids = [c.id for c in surrealism.children]
        for artist in ("salvador_dali", "roberto_matta", "rene_magritte"):
            self.assertIn(artist, ids)
        self.assertGreaterEqual(len(tree), 60)

    def test_spanish_facet_names(self):
        picasso = find(menu.tree("painter", "es"), "pablo_picasso")
        names = [c.name for c in picasso.children]
        self.assertTrue(any("Tauromaquia" in n for n in names), names)

    def test_unknown_mode(self):
        with self.assertRaises(ValueError):
            menu.tree("color", "en")


class MenuSearchTest(unittest.TestCase):
    def test_search_returns_flat_results_with_ids(self):
        results = menu.search("tauromancia", "es")
        self.assertEqual(results[0].id, "pablo_picasso:tauromaquia")
        self.assertEqual(results[0].children, [])

    def test_empty_query_returns_nothing(self):
        self.assertEqual(menu.search("   ", "en"), [])


class SelectionTest(unittest.TestCase):
    def test_add_keeps_order_and_ignores_duplicates(self):
        sel = menu.Selection()
        sel.add("salvador_dali")
        sel.add("pablo_picasso:tauromaquia", 0.7)
        sel.add("salvador_dali", 1.5)
        self.assertEqual(sel.items(), [("salvador_dali", 1.0), ("pablo_picasso:tauromaquia", 0.7)])

    def test_set_weight_and_remove(self):
        sel = menu.Selection()
        sel.add("surrealism")
        sel.set_weight("surrealism", 1.3)
        self.assertEqual(sel.items(), [("surrealism", 1.3)])
        sel.remove("surrealism")
        self.assertEqual(sel.items(), [])

    def test_rejects_unknown_ids(self):
        with self.assertRaises(KeyError):
            menu.Selection().add("not_a_painter")


class StringsTest(unittest.TestCase):
    def test_picker_strings_in_both_languages(self):
        for key in ("catalog_title", "catalog_search", "by_style", "by_painter", "catalog_add",
                    "catalog_selected"):
            self.assertIn(key, STRINGS["en"])
            self.assertIn(key, STRINGS["es"])


if __name__ == "__main__":
    unittest.main()
