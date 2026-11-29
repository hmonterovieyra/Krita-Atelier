import unittest

from krita_atelier.catalog import search as catalog_search
from krita_atelier.catalog.search import artists, artists_by_style, get, search, styles


class SearchRankingTest(unittest.TestCase):
    def test_picasso_artist_comes_first(self):
        results = search("picasso")
        self.assertEqual((results[0].kind, results[0].id), ("artist", "pablo_picasso"))
        self.assertIn("pablo_picasso:blue_period", [r.id for r in results])

    def test_tauromaquia_finds_picasso_facet_with_typo_and_accent(self):
        for query in ("tauromancia", "Tauromaquía", "TAUROMAQUIA"):
            first = search(query)[0]
            self.assertEqual((first.kind, first.id), ("facet", "pablo_picasso:tauromaquia"), query)

    def test_dali_with_and_without_accent(self):
        for query in ("dali", "Dalí", "DALI"):
            first = search(query)[0]
            self.assertEqual((first.kind, first.id), ("artist", "salvador_dali"), query)

    def test_spanish_style_name(self):
        first = search("surrealismo")[0]
        self.assertEqual((first.kind, first.id), ("style", "surrealism"))
        self.assertEqual(first.matched_field, "name_es")

    def test_photorealism_in_both_languages(self):
        for query in ("fotorrealismo", "photorealism", "Fotorealismo"):
            first = search(query)[0]
            self.assertEqual((first.kind, first.id), ("style", "photorealism"), query)

    def test_typo_tolerant(self):
        first = search("Magrite")[0]
        self.assertEqual(first.id, "rene_magritte")
        self.assertEqual(search("Kalho")[0].id, "frida_kahlo")

    def test_prefix_match(self):
        self.assertEqual(search("velazq")[0].id, "diego_velazquez")

    def test_multi_word_query_finds_facet(self):
        first = search("picasso periodo azul")[0]
        self.assertEqual(first.id, "pablo_picasso:blue_period")

    def test_ranks_by_score_and_respects_limit(self):
        results = search("cub", limit=5)
        self.assertLessEqual(len(results), 5)
        scores = [r.score for r in results]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_kind_filter(self):
        results = search("picasso", kind="facet")
        self.assertTrue(results)
        self.assertTrue(all(r.kind == "facet" for r in results))
        self.assertTrue(all(r.kind == "style" for r in search("cubism", kind="style")))
        with self.assertRaises(ValueError):
            search("picasso", kind="sculptor")

    def test_empty_or_unmatched_query_returns_nothing(self):
        self.assertEqual(search(""), [])
        self.assertEqual(search("   "), [])
        self.assertEqual(search("zzqqxxw"), [])

    def test_nationality_matches_with_lower_rank(self):
        mexican = [r.id for r in search("mexicano", kind="artist", limit=50)]
        self.assertIn("diego_rivera", mexican)
        self.assertIn("frida_kahlo", mexican)


class SearchLanguageTest(unittest.TestCase):
    def test_spanish_display_names(self):
        style = search("surrealism", lang="es")[0]
        self.assertEqual(style.name, "Surrealismo")
        facet = search("blue period", kind="facet", lang="es")[0]
        self.assertEqual(facet.id, "pablo_picasso:blue_period")
        self.assertEqual(facet.name, "Pablo Picasso — Periodo azul")
        self.assertEqual(search("blue period", kind="facet")[0].name, "Pablo Picasso — Blue Period")

    def test_unknown_language_is_rejected(self):
        with self.assertRaises(ValueError):
            search("picasso", lang="fr")


class BrowseTest(unittest.TestCase):
    def test_artists_by_style_surrealism(self):
        ids = [a.id for a in artists_by_style("surrealism")]
        for artist_id in ("roberto_matta", "salvador_dali", "rene_magritte"):
            self.assertIn(artist_id, ids)
        self.assertEqual(ids, sorted(ids, key=lambda i: catalog_search.sort_key(get(i).name)))
        with self.assertRaises(KeyError):
            artists_by_style("not_a_style")

    def test_styles_sorted_with_artists(self):
        listed = styles()
        names = [catalog_search.sort_key(s.name) for s in listed]
        self.assertEqual(names, sorted(names))
        surrealism = next(s for s in listed if s.id == "surrealism")
        self.assertIn("salvador_dali", surrealism.artists)
        spanish = [catalog_search.sort_key(s.name_es) for s in styles(lang="es")]
        self.assertEqual(spanish, sorted(spanish))
        self.assertTrue(all(s.category == "technique" for s in styles(category="technique")))

    def test_artists_sorted_with_facets(self):
        listed = artists()
        self.assertGreaterEqual(len(listed), 150)
        self.assertEqual([catalog_search.sort_key(a.name) for a in listed],
                         sorted(catalog_search.sort_key(a.name) for a in listed))
        picasso = next(a for a in listed if a.id == "pablo_picasso")
        self.assertTrue(picasso.facets)

    def test_get_resolves_every_kind(self):
        self.assertEqual(get("pablo_picasso").name, "Pablo Picasso")
        self.assertEqual(get("surrealism").name_es, "Surrealismo")
        self.assertEqual(get("pablo_picasso:tauromaquia").artist_id, "pablo_picasso")
        for bad in ("nobody", "pablo_picasso:nothing"):
            with self.assertRaises(KeyError):
                get(bad)


if __name__ == "__main__":
    unittest.main()
