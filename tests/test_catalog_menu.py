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

    def test_popular_lists_its_groups_with_their_styles(self):
        tree = menu.tree("popular", "es")
        self.assertEqual([(n.id, n.kind, n.name) for n in tree],
                         [("", "group", "Animación"), ("", "group", "Cómics"),
                          ("", "group", "Videojuegos"), ("", "group", "Dibujo a mano")])
        games = [c.id for c in tree[2].children]
        self.assertIn("minecraft", games)
        self.assertIn("pixel_art", games)
        comics = find(tree[1].children, "bande_dessinee")
        self.assertIn("herge", [c.id for c in comics.children])
        crayon = find(tree[3].children, "child_crayon")
        self.assertEqual(crayon.name, "Dibujo con crayones de un niño")

    def test_by_style_leaves_the_popular_styles_to_their_tab(self):
        ids = [n.id for n in menu.tree("style", "en")]
        self.assertNotIn("minecraft", ids)
        self.assertIn("pixel_art", ids)  # a technique with a group stays in both

    def test_the_example_of_a_style(self):
        self.assertTrue(menu.example_of("minecraft").endswith("assets/styles/minecraft.jpg"))
        self.assertEqual(menu.example_of("surrealism"), "")
        self.assertEqual(menu.example_of("salvador_dali"), "")

    def test_every_popular_style_ships_its_example(self):
        from krita_atelier import catalog
        missing = [s.id for s in catalog.load().styles.values()
                   if s.group and not menu.example_of(s.id)]
        self.assertEqual(missing, [])

    def test_spanish_facet_names(self):
        picasso = find(menu.tree("painter", "es"), "pablo_picasso")
        names = [c.name for c in picasso.children]
        self.assertTrue(any("Tauromaquia" in n for n in names), names)

    def test_unknown_mode(self):
        with self.assertRaises(ValueError):
            menu.tree("color", "en")


class PaintingMarkTest(unittest.TestCase):
    """A painter with a reference painting (catalog.paintings) says so, with the painting."""

    def test_a_painter_with_a_painting_names_it_in_both_trees(self):
        gogh = find(menu.tree("painter", "en"), "vincent_van_gogh")
        self.assertEqual(gogh.painting, "The Starry Night (1889)")
        self.assertTrue(all(f.painting == gogh.painting for f in gogh.children))  # his facets too
        post = find(menu.tree("style", "en"), "post_impressionism")
        self.assertEqual(find(post.children, "vincent_van_gogh").painting, "The Starry Night (1889)")

    def test_painters_without_one_and_styles_have_none(self):
        tree = menu.tree("painter", "en")
        self.assertEqual(find(tree, "agnes_martin").painting, "")
        self.assertEqual(find(menu.tree("style", "en"), "surrealism").painting, "")
        marked = [n for n in tree if n.painting]
        self.assertGreaterEqual(len(marked), 100)
        self.assertLess(len(marked), len(tree))

    def test_search_results_carry_the_mark(self):
        results = menu.search("van gogh", "en")
        self.assertTrue(all(r.painting for r in results if r.id.startswith("vincent_van_gogh")))

    def test_the_painting_of_a_chosen_item(self):
        self.assertEqual(menu.painting_of("vincent_van_gogh:arles_period"), "The Starry Night (1889)")
        self.assertEqual(menu.painting_of("watercolor"), "")

    def test_the_mark_is_explained_in_both_languages(self):
        for lang in ("en", "es"):
            for key in ("catalog_painting_legend", "catalog_painting_tooltip",
                        "catalog_no_painting_tooltip"):
                self.assertIn(key, STRINGS[lang])
            self.assertIn("{painting}", STRINGS[lang]["catalog_painting_tooltip"])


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
        for key in ("catalog_title", "catalog_search", "by_style", "by_painter", "by_popular",
                    "catalog_add", "catalog_example",
                    "catalog_selected"):
            self.assertIn(key, STRINGS["en"])
            self.assertIn(key, STRINGS["es"])


if __name__ == "__main__":
    unittest.main()
