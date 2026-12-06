import json
import os
import re
import unittest

from krita_atelier import catalog
from krita_atelier.prompting.enhancer import TECHNIQUES

CATALOG_PATH = os.path.join(os.path.dirname(catalog.__file__), "catalog.json")


def year_span(text):
    """(first, last) year in a catalog date string such as 'c. 1881–1973', '1960s–1973' or
    '1814–1849 (volumes published to 1878)'; parenthetical notes are ignored."""
    main = text.split("(")[0]
    years = [int(value) for value in re.findall(r"\d{3,4}", main)]
    return min(years), max(years)

SURREALISTS = [
    "rene_magritte", "max_ernst", "yves_tanguy", "leonora_carrington", "remedios_varo", "kay_sage",
    "dorothea_tanning", "paul_delvaux", "joan_miro", "andre_masson", "wifredo_lam", "frida_kahlo",
    "toyen", "wolfgang_paalen", "oscar_dominguez", "leonor_fini", "victor_brauner", "man_ray",
    "hans_bellmer", "salvador_dali", "roberto_matta",
]
PHOTOREALISTS = [
    "richard_estes", "chuck_close", "ralph_goings", "audrey_flack", "robert_bechtle", "don_eddy",
    "charles_bell", "tom_blackwell", "john_baeder", "denis_peterson", "gottfried_helnwein",
    "roberto_bernardi", "pedro_campos", "antonio_lopez_garcia",
]
REQUIRED_ARTISTS = SURREALISTS + PHOTOREALISTS + [
    "pablo_picasso", "giorgio_de_chirico", "zdzislaw_beksinski", "diego_velazquez", "francisco_goya",
    "el_greco", "bartolome_esteban_murillo", "francisco_de_zurbaran", "joaquin_sorolla", "diego_rivera",
    "david_alfaro_siqueiros", "jose_clemente_orozco", "rufino_tamayo", "fernando_botero",
    "joaquin_torres_garcia", "xul_solar", "antonio_berni", "oswaldo_guayasamin", "katsushika_hokusai",
    "utagawa_hiroshige", "kitagawa_utamaro", "qi_baishi", "zhang_daqian",
]
PICASSO_FACETS = [
    "blue_period", "rose_period", "african_period", "analytic_cubism", "synthetic_cubism",
    "neoclassical_period", "surrealist_period", "guernica", "tauromaquia", "late_period", "ceramics",
    "line_drawings",
]
MODERN_GRAPHIC_STYLES = {
    "manga": ["katsuhiro_otomo", "akira_toriyama", "takehiko_inoue", "kentaro_miura", "naoki_urasawa"],
    "horror_manga": ["junji_ito", "kazuo_umezu"],
    "anime": ["hayao_miyazaki", "satoshi_kon", "masamune_shirow"],
    "american_comics": ["jack_kirby", "jim_lee", "john_romita_jr"],
    "noir_comics": ["frank_miller", "mike_mignola"],
    "bande_dessinee": ["herge", "enki_bilal", "francois_schuiten", "moebius"],
    "scifi_concept_art": ["syd_mead", "ralph_mcquarrie", "chris_foss", "simon_stalenhag"],
    "cyberpunk": ["tsutomu_nihei", "masamune_shirow", "katsuhiro_otomo"],
    "graphic_poster": ["saul_bass", "tadanori_yokoo"],
}
MODERN_GRAPHIC_TECHNIQUES = ["pixel_art", "cel_shading", "flat_vector", "halftone"]


class CatalogFileTest(unittest.TestCase):
    def test_file_is_utf8_indented_json(self):
        with open(CATALOG_PATH, encoding="utf-8") as handle:
            text = handle.read()
        data = json.loads(text)
        self.assertEqual(set(data), {"version", "styles", "artists"})
        self.assertIn('\n  "styles": [\n', text)


class CatalogSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = catalog.load()

    def assertText(self, value, where):
        self.assertIsInstance(value, str, where)
        self.assertTrue(value.strip(), where)

    def test_styles_have_required_fields(self):
        for style in self.cat.styles.values():
            where = style.id
            for value in (style.name, style.name_es, style.period, style.description,
                          style.description_es, style.phrase):
                self.assertText(value, where)
            self.assertIn(style.category, ("movement", "technique", "popular"), where)
            self.assertIn(style.group, ("",) + catalog.POPULAR_GROUPS, where)
            if style.category == "popular":
                self.assertTrue(style.group, where)
            self.assertTrue(style.keywords, where)
            for artist_id in style.artists:
                self.assertIn(artist_id, self.cat.artists, where)
                self.assertIn(style.id, self.cat.artists[artist_id].movements, where)

    def test_artists_have_required_fields_and_valid_movements(self):
        for artist in self.cat.artists.values():
            where = artist.id
            for value in (artist.name, artist.nationality, artist.nationality_es, artist.years, artist.phrase):
                self.assertText(value, where)
            self.assertTrue(artist.movements, where)
            for style_id in artist.movements:
                self.assertIn(style_id, self.cat.styles, where)
                self.assertIn(artist.id, self.cat.styles[style_id].artists, where)
            facet_ids = [facet.facet_id for facet in artist.facets]
            self.assertEqual(len(facet_ids), len(set(facet_ids)), where)
            for facet in artist.facets:
                for value in (facet.name, facet.name_es, facet.years, facet.phrase):
                    self.assertText(value, facet.id)
                self.assertTrue(facet.keywords, facet.id)
                self.assertEqual(facet.id, f"{artist.id}:{facet.facet_id}")
                self.assertEqual(facet.artist_id, artist.id)

    def test_every_facet_span_falls_inside_its_artist_lifespan(self):
        for artist in self.cat.artists.values():
            life_start, life_end = year_span(artist.years)
            for facet in artist.facets:
                start, end = year_span(facet.years)
                self.assertGreaterEqual(start, life_start, facet.id)
                self.assertLessEqual(end, life_end, facet.id)

    def test_ids_are_unique_across_kinds(self):
        with open(CATALOG_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
        style_ids = [s["id"] for s in data["styles"]]
        artist_ids = [a["id"] for a in data["artists"]]
        self.assertEqual(len(style_ids), len(set(style_ids)))
        self.assertEqual(len(artist_ids), len(set(artist_ids)))
        self.assertFalse(set(style_ids) & set(artist_ids))
        for entry_id in style_ids + artist_ids:
            self.assertRegex(entry_id, r"^[a-z0-9_]+$")

    def test_minimum_counts(self):
        self.assertGreaterEqual(len(self.cat.artists), 150)
        self.assertGreaterEqual(len(self.cat.styles), 60)

    def test_legacy_techniques_keep_identical_phrases(self):
        for key, technique in TECHNIQUES.items():
            self.assertIn(key, self.cat.styles)
            self.assertEqual(self.cat.styles[key].phrase, technique.phrase)


class CatalogCoverageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = catalog.load()

    def test_required_artists_present(self):
        missing = [a for a in REQUIRED_ARTISTS if a not in self.cat.artists]
        self.assertEqual(missing, [])

    def test_picasso_facets(self):
        facets = {f.facet_id: f for f in self.cat.artists["pablo_picasso"].facets}
        self.assertEqual([f for f in PICASSO_FACETS if f not in facets], [])
        tauromaquia = facets["tauromaquia"]
        for alias in ("tauromaquia", "tauromancia", "toros"):
            self.assertIn(alias, tauromaquia.aliases)

    def test_dali_and_matta_facets(self):
        dali = {f.facet_id for f in self.cat.artists["salvador_dali"].facets}
        self.assertTrue({"early_period", "paranoiac_critical", "nuclear_mysticism"} <= dali)
        matta = {f.facet_id for f in self.cat.artists["roberto_matta"].facets}
        self.assertTrue({"psychological_morphologies", "cosmic_works"} <= matta)

    def test_goya_has_facets(self):
        self.assertGreaterEqual(len(self.cat.artists["francisco_goya"].facets), 3)

    def test_surrealists_and_photorealists_linked_to_their_styles(self):
        surrealists = set(self.cat.styles["surrealism"].artists)
        photorealists = set(self.cat.styles["photorealism"].artists)
        self.assertGreaterEqual(len(surrealists), 15)
        self.assertGreaterEqual(len(photorealists), 10)
        self.assertEqual([a for a in SURREALISTS if a not in surrealists], [])
        self.assertEqual([a for a in PHOTOREALISTS if a not in photorealists], [])

    def test_modern_graphic_styles_and_their_artists(self):
        for style_id, artists in MODERN_GRAPHIC_STYLES.items():
            self.assertIn(style_id, self.cat.styles)
            style = self.cat.styles[style_id]
            self.assertEqual(style.category, "movement", style_id)
            self.assertEqual([a for a in artists if a not in style.artists], [], style_id)
        for technique_id in MODERN_GRAPHIC_TECHNIQUES:
            self.assertEqual(self.cat.styles[technique_id].category, "technique", technique_id)
        self.assertIn("bande_dessinee", self.cat.artists["moebius"].movements)
        self.assertIn("halftone", self.cat.artists["roy_lichtenstein"].movements)

    def test_popular_styles_by_group(self):
        """The Popular tab's styles (odd/tasks/krita-atelier-popular-styles.md S1)."""
        expected = {
            "animation": ["pixar_3d", "disney_classic", "claymation", "tv_cartoon", "ghibli", "anime"],
            "comics": ["american_comics", "bande_dessinee", "noir_comics", "manga", "argentine_strip",
                       "peanuts_strip", "calvin_hobbes_strip"],
            "games": ["gta_art", "minecraft", "zelda_botw", "fortnite", "borderlands", "nes_8bit",
                      "ps1_lowpoly", "pixel_art", "cel_shading"],
            "drawing": ["colored_pencil", "child_crayon", "felt_markers", "ballpoint_doodle",
                        "chalkboard"],
        }
        for group, ids in expected.items():
            for style_id in ids:
                self.assertEqual(self.cat.styles[style_id].group, group, style_id)
        for artist, style_id in (("herge", "bande_dessinee"), ("moebius", "bande_dessinee"),
                                 ("jack_kirby", "american_comics"), ("frank_miller", "noir_comics"),
                                 ("mike_mignola", "noir_comics"), ("akira_toriyama", "manga")):
            self.assertIn(artist, self.cat.styles[style_id].artists)

    def test_load_is_cached(self):
        self.assertIs(catalog.load(), catalog.load())


if __name__ == "__main__":
    unittest.main()
