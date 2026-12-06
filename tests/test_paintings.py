"""The paintings that ship with the plugin: a texture detail of a public-domain work per painter,
which FLUX.2 Klein reads as image 2 to repaint "with the brushwork and palette of image 2"."""
import os
import unittest

from krita_atelier import catalog
from krita_atelier.catalog import paintings


class LookupTest(unittest.TestCase):
    def test_a_painter_with_a_shipped_work_gets_it(self):
        work = paintings.for_technique("vincent_van_gogh")
        self.assertEqual(work.artist, "vincent_van_gogh")
        self.assertTrue(os.path.isfile(paintings.patch_path(work)))
        self.assertTrue(work.source.startswith("https://commons.wikimedia.org/wiki/File:"))

    def test_a_facet_uses_its_painter_s_work(self):
        facet = next(f for f in catalog.load().facets.values() if f.artist_id == "vincent_van_gogh")
        self.assertEqual(paintings.for_technique(facet.id).artist, "vincent_van_gogh")

    def test_a_style_or_a_painter_without_a_work_has_none(self):
        style = next(iter(catalog.load().styles))
        self.assertIsNone(paintings.for_technique(style))
        modern = next(a.id for a in catalog.load().artists.values()
                      if paintings.death_year(a.years) and paintings.death_year(a.years) > 1955)
        self.assertIsNone(paintings.for_technique(modern))

    def test_unknown_ids_have_none(self):
        self.assertIsNone(paintings.for_technique("nobody"))


class DeathYearTest(unittest.TestCase):
    def test_the_catalog_s_year_spans(self):
        self.assertEqual(paintings.death_year("1853–1890"), 1890)
        self.assertEqual(paintings.death_year("c. 1360–1430"), 1430)
        self.assertEqual(paintings.death_year("b. 1960"), None)
        self.assertEqual(paintings.death_year(""), None)


class ManifestTest(unittest.TestCase):
    """Every shipped work is checked: the plugin may only carry public-domain paintings."""

    def test_the_shipped_manifest_is_valid(self):
        works = paintings.load()
        self.assertGreaterEqual(len(works), 4)
        self.assertEqual(paintings.problems(works), [])

    def test_each_problem_is_named(self):
        good = paintings.load()["vincent_van_gogh"]
        cases = {
            "an unknown painter": good._replace(artist="nobody"),
            "a painter not yet in the public domain": good._replace(
                artist=next(a.id for a in catalog.load().artists.values()
                            if (paintings.death_year(a.years) or 0) > 1955)),
            "a licence that is not public domain": good._replace(licence="CC BY-SA 4.0"),
            "a box outside the painting": good._replace(box=(0.5, 0.2, 1.2, 0.4)),
            "a missing detail file": good._replace(patch="missing.jpg"),
            "a source outside Wikimedia Commons": good._replace(source="https://example.org/a.jpg"),
        }
        for label, work in cases.items():
            with self.subTest(label):
                self.assertEqual(len(paintings.problems({work.artist: work})), 1, label)


if __name__ == "__main__":
    unittest.main()
