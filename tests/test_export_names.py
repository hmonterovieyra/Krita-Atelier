"""Automatic file names for "Save everything": from the document, the painters and the styles."""
import shutil
import tempfile
import os
import unittest
from pathlib import Path

from krita_atelier import export_names as names


class SlugTest(unittest.TestCase):
    def test_accents_spaces_and_punctuation_become_simple_hyphens(self):
        self.assertEqual(names.slug("Vincent van Gogh — Saint-Rémy period"),
                         "vincent-van-gogh-saint-remy-period")
        self.assertEqual(names.slug("  Joaquín Torres-García  "), "joaquin-torres-garcia")

    def test_an_empty_or_symbol_only_text_falls_back(self):
        self.assertEqual(names.slug("—!!", fallback="atelier"), "atelier")

    def test_long_names_are_cut_at_a_word(self):
        cut = names.slug("word " * 30)
        self.assertLessEqual(len(cut), names.MAX_SLUG)
        self.assertFalse(cut.endswith("-"))


class LayerTest(unittest.TestCase):
    def test_only_the_layers_the_plugin_paints_are_saved(self):
        for name in ("Generated", "Technique: Andy Warhol", "Modified area", "Removed object",
                     "Replaced object", "Expanded area", "Added object", "AI upscale",
                     "Enhanced face", "Enhanced hand", "Enhanced foot"):
            self.assertTrue(names.is_generated(name), name)
        for name in ("Background", "Layer 2", "Atelier mark: remove", "Atelier vignette"):
            self.assertFalse(names.is_generated(name), name)

    def test_a_technique_layer_is_named_after_its_painter_or_style(self):
        self.assertEqual(names.layer_slug("Technique: Vincent van Gogh — Saint-Rémy period"),
                         "vincent-van-gogh-saint-remy-period")
        self.assertEqual(names.layer_slug("Modified area"), "modified-area")


class SourceTagTest(unittest.TestCase):
    """Several images in one document: each layer the plugin adds carries the image it came from."""

    def test_a_layer_name_carries_its_source_image(self):
        self.assertEqual(names.tag("Removed object", ["foto bar"]), "Removed object · foto bar")
        self.assertEqual(names.tag("Removed object", ["a", "b"]), "Removed object · a+b")
        self.assertEqual(names.tag("Removed object", []), "Removed object")
        self.assertEqual(names.untag("Removed object · foto bar"), ("Removed object", ["foto bar"]))
        self.assertEqual(names.untag("Removed object · a+b"), ("Removed object", ["a", "b"]))
        self.assertEqual(names.untag("Background"), ("Background", []))

    def test_tagging_again_replaces_the_tag(self):
        self.assertEqual(names.tag("Removed object · old", ["new"]), "Removed object · new")

    def test_a_tagged_layer_is_still_recognised_and_named_after_its_painter(self):
        self.assertTrue(names.is_generated("Technique: Andy Warhol · perro"))
        self.assertTrue(names.is_generated("Swapped face · retrato"))
        self.assertFalse(names.is_generated("Background · x"))
        self.assertEqual(names.layer_slug("Technique: Andy Warhol · perro"), "andy-warhol")

    def test_the_source_is_part_of_the_file_name(self):
        plan = names.plan_export("doc", ["Removed object · foto bar", "Technique: Goya · retrato"],
                                 visible=["Technique: Goya · retrato"])
        self.assertEqual([f for _, f in plan.layers],
                         ["doc_01_foto-bar_removed-object.png", "doc_02_retrato_goya.png"])
        self.assertEqual(plan.final, "doc_final_goya.png")


class PlanTest(unittest.TestCase):
    LAYERS = ["Generated", "Technique: Andy Warhol", "Technique: Vincent van Gogh", "Modified area"]

    def test_each_layer_gets_a_numbered_name_in_stack_order(self):
        plan = names.plan_export("Mi perro", self.LAYERS)
        self.assertEqual(plan.layers, [
            ("Generated", "mi-perro_01_generated.png"),
            ("Technique: Andy Warhol", "mi-perro_02_andy-warhol.png"),
            ("Technique: Vincent van Gogh", "mi-perro_03_vincent-van-gogh.png"),
            ("Modified area", "mi-perro_04_modified-area.png"),
        ])

    def test_the_final_image_names_the_visible_techniques(self):
        plan = names.plan_export("Mi perro", self.LAYERS,
                                 visible=["Technique: Andy Warhol", "Technique: Vincent van Gogh"])
        self.assertEqual(plan.final, "mi-perro_final_andy-warhol+vincent-van-gogh.png")
        self.assertEqual(names.plan_export("Mi perro", ["Generated"], visible=["Generated"]).final,
                         "mi-perro_final.png")

    def test_many_techniques_are_summarised_in_the_final_name(self):
        layers = [f"Technique: Painter {n}" for n in "ABCDE"]
        plan = names.plan_export("doc", layers, visible=layers)
        self.assertEqual(plan.final, "doc_final_painter-a+painter-b+painter-c+2-more.png")

    def test_an_unsaved_document_gets_a_default_base(self):
        self.assertTrue(names.plan_export("", ["Generated"]).layers[0][1].startswith("atelier_01_"))

    def test_the_same_layer_name_twice_gets_distinct_files(self):
        plan = names.plan_export("d", ["Technique: Goya", "Technique: Goya"])
        self.assertEqual([f for _, f in plan.layers], ["d_01_goya.png", "d_02_goya.png"])


class UniqueTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_an_existing_file_is_never_overwritten(self):
        (self.dir / "a.png").write_bytes(b"x")
        (self.dir / "a-2.png").write_bytes(b"x")
        self.assertEqual(names.unique_path(self.dir, "a.png"), self.dir / "a-3.png")
        self.assertEqual(names.unique_path(self.dir, "b.png"), self.dir / "b.png")


class SaveFolderTest(unittest.TestCase):
    def test_a_dated_folder_named_after_the_document_in_krita_atelier(self):
        from datetime import datetime
        when = datetime(2026, 11, 21, 10, 30, 5)
        self.assertEqual(names.save_folder("/home/u/Pictures", "/w/Foto del Bar.kra", when),
                         Path("/home/u/Pictures/Krita Atelier/2026-11-21 10-30 · foto-del-bar"))
        self.assertEqual(names.save_folder("/p", "", when),
                         Path("/p/Krita Atelier/2026-11-21 10-30 · atelier"))

    def test_a_second_save_in_the_same_minute_gets_its_own_folder(self):
        import tempfile
        from datetime import datetime
        when = datetime(2026, 11, 21, 10, 30)
        with tempfile.TemporaryDirectory() as root:
            first = names.save_folder(root, "uno.png", when)
            first.mkdir(parents=True)
            self.assertEqual(names.save_folder(root, "uno.png", when).name,
                             "2026-11-21 10-30 · uno-2")

    def test_recipes_live_in_their_own_folder_not_next_to_the_photo(self):
        # they cluttered the user's Pictures folder: one "<photo>.atelier" folder per photo
        folder = names.recipe_folder("/w/foto bar.kra", "/p")
        self.assertEqual(folder.parent, Path("/p/Krita Atelier/Recipes"))
        self.assertTrue(folder.name.startswith("foto bar · "), folder.name)
        # two photos named alike in two folders keep their recipes apart; the same photo, one
        self.assertNotEqual(folder, names.recipe_folder("/other/foto bar.kra", "/p"))
        self.assertEqual(folder, names.recipe_folder("/w/foto bar.kra", "/p"))
        self.assertIsNone(names.recipe_folder("", "/p"))
        self.assertEqual(names.legacy_recipe_folder("/w/foto bar.kra"), Path("/w/foto bar.atelier"))

    def test_the_pictures_folder_can_be_set_for_tests(self):
        old = os.environ.get("ATELIER_PICTURES")
        os.environ["ATELIER_PICTURES"] = "/tmp/pics"
        try:
            self.assertEqual(names.pictures_dir(), Path("/tmp/pics"))
        finally:
            if old is None:
                del os.environ["ATELIER_PICTURES"]
            else:
                os.environ["ATELIER_PICTURES"] = old

    def test_the_pictures_folder_follows_the_desktop_s_user_dirs(self):
        with tempfile.TemporaryDirectory() as home:
            config = Path(home) / ".config"
            config.mkdir()
            (config / "user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/Imágenes"\n')
            self.assertEqual(names.pictures_dir(home=home, environ={}), Path(home) / "Imágenes")
            self.assertEqual(names.pictures_dir(home=home + "/none", environ={}),
                             Path(home + "/none") / "Pictures")


if __name__ == "__main__":
    unittest.main()
