"""Choosing the checkpoint from what is asked: the family of the request and the installed files."""
import unittest

from krita_atelier.operations import models

INSTALLED = [
    "NoobAI-XL-Vpred-v1.0.safetensors", "RealVisXL_V5.0_fp16.safetensors",
    "dreamshaper_8.safetensors", "novaAnimeXL_ilV125.safetensors",
    "sam3.1_multiplex_fp16.safetensors", "serenity_v21Safetensors.safetensors",
    "zavychromaxl_v80.safetensors", "DreamShaperXL_Turbo_v2_1.safetensors",
]
FALLBACK = "RealVisXL_V5.0_fp16.safetensors"


class FamilyTest(unittest.TestCase):
    def test_no_technique_and_plain_text_is_a_photo(self):
        self.assertEqual(models.family_for((), "a cat on a sofa"), "photo")
        self.assertEqual(models.family_for(), "photo")

    def test_a_painting_style_or_painter_is_art(self):
        self.assertEqual(models.family_for([("impressionism", 1.0)]), "art")
        self.assertEqual(models.family_for([("vincent_van_gogh", 0.5)]), "art")
        self.assertEqual(models.family_for(["watercolor"]), "art")

    def test_a_painter_facet_follows_its_painter(self):
        self.assertEqual(models.family_for(["vincent_van_gogh:any"],
                                           movements_of=lambda _id: ("post_impressionism",)), "art")

    def test_photorealistic_styles_stay_photo(self):
        self.assertEqual(models.family_for([("photorealism", 1.0), ("hyperrealism", 1.0)]), "photo")

    def test_a_mix_of_photo_and_painting_is_art(self):
        self.assertEqual(models.family_for([("photorealism", 1.0), ("baroque", 1.0)]), "art")

    def test_superflat_is_anime(self):
        self.assertEqual(models.family_for([("superflat", 1.0)]), "anime")

    def test_anime_words_in_the_text_choose_anime(self):
        self.assertEqual(models.family_for((), "una chica estilo anime"), "anime")
        self.assertEqual(models.family_for((), "Manga panel of a robot"), "anime")
        self.assertEqual(models.family_for([("impressionism", 1.0)], "anime girl"), "anime")

    def test_painting_words_in_the_text_choose_art(self):
        for text in ("an oil painting of a harbour", "acuarela de un gato", "pintura al óleo",
                     "ilustración de un bosque", "charcoal sketch of a face"):
            self.assertEqual(models.family_for((), text), "art", text)

    def test_words_inside_other_words_do_not_count(self):
        self.assertEqual(models.family_for((), "a mangrove forest at dawn"), "photo")

    def test_an_unknown_id_counts_as_art(self):
        self.assertEqual(models.family_for(["not_in_catalog"]), "art")


class ProfileTest(unittest.TestCase):
    def test_a_turbo_model_samples_with_few_steps_and_a_low_cfg(self):
        self.assertEqual(models.sampler_profile("DreamShaperXL_Turbo_v2_1.safetensors"),
                         {"steps": 8, "cfg": 2.0, "sampler_name": "dpmpp_sde", "scheduler": "karras"})

    def test_other_models_keep_the_settings(self):
        for name in ("zavychromaxl_v80.safetensors", "RealVisXL_V5.0_fp16.safetensors", "dreamshaper_8.safetensors"):
            self.assertEqual(models.sampler_profile(name), {}, name)


class ChooseTest(unittest.TestCase):
    def test_each_family_takes_its_installed_model(self):
        self.assertEqual(models.choose_checkpoint("photo", INSTALLED, FALLBACK),
                         "RealVisXL_V5.0_fp16.safetensors")
        self.assertEqual(models.choose_checkpoint("art", INSTALLED, FALLBACK),
                         "zavychromaxl_v80.safetensors")
        without = [name for name in INSTALLED if not name.startswith("zavychroma")]
        self.assertEqual(models.choose_checkpoint("art", without, FALLBACK),
                         "DreamShaperXL_Turbo_v2_1.safetensors")
        self.assertEqual(models.choose_checkpoint("anime", INSTALLED, FALLBACK),
                         "novaAnimeXL_ilV125.safetensors")

    def test_sd15_and_vpred_models_are_never_chosen(self):
        only_unsupported = ["dreamshaper_8.safetensors", "NoobAI-XL-Vpred-v1.0.safetensors"]
        for family in models.FAMILIES:
            self.assertEqual(models.choose_checkpoint(family, only_unsupported, FALLBACK), FALLBACK)

    def test_a_missing_model_or_an_unknown_list_falls_back(self):
        self.assertEqual(models.choose_checkpoint("anime", [FALLBACK], FALLBACK), FALLBACK)
        self.assertEqual(models.choose_checkpoint("art", [], FALLBACK), FALLBACK)
        self.assertEqual(models.choose_checkpoint("art", None, FALLBACK), FALLBACK)

    def test_matching_ignores_case(self):
        self.assertEqual(models.choose_checkpoint("art", ["ZavyChromaXL_v9.safetensors"], FALLBACK),
                         "ZavyChromaXL_v9.safetensors")

    def test_people_are_painted_with_a_painting_model_when_one_is_installed(self):
        # real engine, the couple at a bar: Painter's Checkpoint paints the people (faces too)
        # and keeps them recognisable, the art model keeps each painter's look in the rest
        available = ["zavychromaxl_v80.safetensors", "PaintersCheckpoint_1.1.safetensors"]
        self.assertEqual(models.people_checkpoint(available), "PaintersCheckpoint_1.1.safetensors")
        self.assertIsNone(models.people_checkpoint(["zavychromaxl_v80.safetensors"]))
        self.assertIsNone(models.people_checkpoint(None))
        # it is never the art model itself: painters keep their look on the background
        self.assertEqual(models.choose_checkpoint("art", available, "x"), "zavychromaxl_v80.safetensors")

    def test_an_unknown_family_is_refused(self):
        with self.assertRaises(ValueError):
            models.choose_checkpoint("sculpture", INSTALLED, FALLBACK)


if __name__ == "__main__":
    unittest.main()
