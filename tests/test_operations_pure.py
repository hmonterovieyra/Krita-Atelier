"""Pure helpers behind the Krita operations (sizes, crops, placement, masks, recipes, engine port)."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from krita_atelier import export_names
from krita_atelier.comfyui import workflows as wf
from krita_atelier.comfyui.client import ComfyError
from krita_atelier.operations import jobs, plan
from krita_atelier.prompting.enhancer import enhance


class GenerationSizeTest(unittest.TestCase):
    def test_rounds_to_multiples_of_eight(self):
        self.assertEqual(plan.generation_size(1000, 750), (1000, 752))
        self.assertEqual(plan.generation_size(513, 515), (512, 512))

    def test_scales_down_long_side_above_limit_keeping_aspect(self):
        self.assertEqual(plan.generation_size(3000, 2000), (1536, 1024))
        self.assertEqual(plan.generation_size(1000, 4000), (384, 1536))

    def test_never_below_eight(self):
        self.assertEqual(plan.generation_size(3, 3), (8, 8))

    def test_rejects_empty_size(self):
        with self.assertRaises(ValueError):
            plan.generation_size(0, 10)


class KleinSizeTest(unittest.TestCase):
    def test_about_one_megapixel_in_multiples_of_16_keeping_the_shape(self):
        self.assertEqual(plan.klein_size(1024, 1024), (1024, 1024))
        self.assertEqual(plan.klein_size(4000, 3000), (1184, 880))
        self.assertEqual(plan.klein_size(200, 160), (1152, 912))
        w, h = plan.klein_size(1920, 1080)
        self.assertEqual((w % 16, h % 16), (0, 0))
        self.assertAlmostEqual(w / h, 1920 / 1080, delta=0.03)

    def test_invalid_size_raises(self):
        with self.assertRaises(ValueError):
            plan.klein_size(0, 10)


class FitLongSideTest(unittest.TestCase):
    def test_upscales_small_crop_to_target(self):
        self.assertEqual(plan.fit_long_side(200, 100, 1024), (1024, 512))
        self.assertEqual(plan.fit_long_side(300, 250, 1024), (1024, 856))

    def test_downscales_large_crop_to_target(self):
        self.assertEqual(plan.fit_long_side(2048, 1024, 1024), (1024, 512))


class CropBoxTest(unittest.TestCase):
    def test_adds_margin_around_bbox(self):
        self.assertEqual(plan.crop_box((100, 100, 40, 20), 400, 400), (68, 68, 104, 84))

    def test_margin_is_half_the_long_side_when_larger(self):
        self.assertEqual(plan.crop_box((100, 100, 100, 50), 400, 400), (50, 50, 200, 150))

    def test_clamps_to_canvas(self):
        self.assertEqual(plan.crop_box((0, 10, 20, 20), 50, 40), (0, 0, 50, 40))

    def test_rejects_empty_bbox(self):
        with self.assertRaises(ValueError):
            plan.crop_box((1, 1, 0, 5), 50, 50)


class MaskOutlineTest(unittest.TestCase):
    @staticmethod
    def square(size, left, top, side):
        return bytes(255 if left <= x < left + side and top <= y < top + side else 0
                     for y in range(size) for x in range(size))

    def test_outline_surrounds_the_mark_without_covering_it(self):
        mask = self.square(10, 3, 3, 4)
        outline = plan.mask_outline(mask, 10, 10, thickness=1)
        drawn = {(i % 10, i // 10) for i, value in enumerate(outline) if value}
        ring = {(x, y) for x in range(2, 8) for y in range(2, 8)} - \
               {(x, y) for x in range(3, 7) for y in range(3, 7)}
        self.assertEqual(drawn, ring)

    def test_thickness_widens_the_band_outward(self):
        mask = self.square(12, 5, 5, 2)
        outline = plan.mask_outline(mask, 12, 12, thickness=2)
        drawn = {(i % 12, i // 12) for i, value in enumerate(outline) if value}
        self.assertEqual(len(drawn), 6 * 6 - 2 * 2)
        self.assertIn((3, 3), drawn)
        self.assertNotIn((2, 3), drawn)

    def test_an_empty_mask_draws_nothing(self):
        self.assertEqual(plan.mask_outline(bytes(16), 4, 4), bytes(16))

    def test_wrong_size_is_rejected(self):
        with self.assertRaises(ValueError):
            plan.mask_outline(bytes(5), 2, 2)


class SelectionPlacementTest(unittest.TestCase):
    def test_feet_at_bottom_center_and_height_of_selection(self):
        self.assertEqual(plan.placement_from_selection(10, 20, 40, 100), (30, 120, 100))

    def test_rejects_empty_selection(self):
        with self.assertRaises(ValueError):
            plan.placement_from_selection(10, 20, 40, 0)

    def test_placement_from_a_mark_box(self):
        self.assertEqual(plan.placement_from_bbox(40, 60, 80, 100), (80, 160, 100))

    def test_placement_from_an_empty_box_raises(self):
        with self.assertRaises(ValueError):
            plan.placement_from_bbox(10, 10, 0, 20)


class PaintBBoxTest(unittest.TestCase):
    """The painted pixels of a mark (one alpha byte per pixel), not its bounding rectangle."""

    def test_ignores_the_transparent_corners_of_a_painted_shape(self):
        width, height = 8, 6
        alpha = bytearray(width * height)
        for x, y, w, h in ((2, 1, 4, 1), (2, 1, 1, 4)):  # an L: bbox 2..5 x 1..4
            for yy in range(y, y + h):
                alpha[yy * width + x:yy * width + x + w] = b"\xff" * w
        self.assertEqual(plan.paint_bbox(width, height, bytes(alpha)), (2, 1, 4, 4))

    def test_an_empty_mark_has_no_box(self):
        self.assertIsNone(plan.paint_bbox(8, 6, b"\x00" * 48))

    def test_single_pixel(self):
        alpha = bytearray(20)
        alpha[7] = 200  # x=2, y=1 on a 5-wide image
        self.assertEqual(plan.paint_bbox(5, 4, bytes(alpha)), (2, 1, 1, 1))


class MaskCombineTest(unittest.TestCase):
    def test_union_takes_the_painted_pixel_of_either_mask(self):
        a = bytes([255, 0, 0, 255])
        b = bytes([0, 255, 0, 255])
        self.assertEqual(plan.union_masks(2, 2, [a, b]), bytes([255, 255, 0, 255]))
        self.assertEqual(plan.union_masks(2, 2, [a]), a)
        self.assertEqual(plan.union_masks(2, 2, []), b"\x00" * 4)

    def test_intersect_keeps_only_what_both_masks_hold_graded(self):
        area = bytes([255, 200, 0, 128])  # a graded dark-areas mask
        zone = bytes([255, 0, 255, 255])  # the user's selection
        self.assertEqual(plan.intersect_masks(area, zone), bytes([255, 0, 0, 128]))
        with self.assertRaises(ValueError):
            plan.intersect_masks(area, zone[:3])

    def test_invert(self):
        self.assertEqual(plan.invert_mask(bytes([0, 10, 128, 255])), bytes([255, 245, 127, 0]))

    def test_wrong_mask_size_raises(self):
        with self.assertRaises(ValueError):
            plan.union_masks(2, 2, [b"\x00" * 3])


class NoiseTest(unittest.TestCase):
    """Grain: grey noise around mid grey, built in one go (it was set pixel by pixel: 22 s on a
    12-megapixel photo)."""

    def test_noise_stays_within_its_amount_of_mid_grey(self):
        noise = plan.noise_bytes(10000, seed=7, amount=28)
        self.assertEqual(len(noise), 10000)
        self.assertGreaterEqual(min(noise), 100)
        self.assertLessEqual(max(noise), 156)
        self.assertGreater(len(set(noise)), 40)  # it varies, it is not flat

    def test_the_same_seed_gives_the_same_grain(self):
        self.assertEqual(plan.noise_bytes(500, seed=7, amount=28), plan.noise_bytes(500, seed=7, amount=28))
        self.assertNotEqual(plan.noise_bytes(500, seed=7, amount=28), plan.noise_bytes(500, seed=8, amount=28))


class RadialMaskTest(unittest.TestCase):
    def test_center_is_black_and_edges_are_white(self):
        mask = plan.radial_mask(41, 41, inner=0.4, feather=0.2)
        self.assertEqual(mask[20 * 41 + 20], 0)  # center: no vignette
        self.assertEqual(mask[0], 255)           # corner: full vignette
        self.assertEqual(mask[41 * 41 - 1], 255)

    def test_ramp_is_symmetric_and_darker_in_the_centre(self):
        mask = plan.radial_mask(21, 21, inner=0.2, feather=0.6)
        row = mask[10 * 21:(10 + 1) * 21]
        self.assertEqual(row, row[::-1])  # symmetric around the centre
        self.assertEqual(row[0], row[-1])
        self.assertLess(min(row), row[0])
        self.assertEqual(row[10], 0)

    def test_bad_size_raises(self):
        with self.assertRaises(ValueError):
            plan.radial_mask(0, 10)


class LayerOpacitiesTest(unittest.TestCase):
    def test_two_techniques_mix_at_their_weights(self):
        self.assertEqual(plan.layer_opacities([0.7, 0.3]), [1.0, 0.3])
        self.assertEqual(plan.layer_opacities([0.5, 0.5]), [1.0, 0.5])

    def test_three_equal_techniques_each_show_one_third(self):
        opacity = plan.layer_opacities([1, 1, 1])
        self.assertEqual(opacity[0], 1.0)
        self.assertEqual(opacity[1], 0.5)
        self.assertAlmostEqual(opacity[2], 1 / 3, places=4)

    def test_weights_are_normalised(self):
        self.assertEqual(plan.layer_opacities([7, 3]), plan.layer_opacities([0.7, 0.3]))

    def test_bad_weights_raise(self):
        for weights in ([], [0, 0], [-1, 2]):
            with self.assertRaises(ValueError, msg=weights):
                plan.layer_opacities(weights)


class ObjectPromptTest(unittest.TestCase):
    def test_says_where_the_light_comes_from_and_asks_for_a_plain_grey_background(self):
        # a green screen keyed green objects away (a green alien, a plant): SAM cuts the object
        # out of a neutral background whatever its colour
        text = plan.object_prompt("a ferret", "right")
        self.assertTrue(text.startswith("a ferret"))
        self.assertIn("light coming from the right", text)
        self.assertIn("plain flat light grey background", text)
        self.assertNotIn("green", text)

    def test_the_object_subject_is_what_sam_looks_for(self):
        self.assertEqual(plan.object_subject("a strange green alien sitting at the table, "
                                             "photorealistic, highly detailed"),
                         "strange green alien sitting at the table")
        self.assertEqual(plan.object_subject("The spaceship"), "spaceship")
        self.assertEqual(plan.object_subject("  "), "object")
        self.assertLessEqual(len(plan.object_subject(" ".join(["word"] * 40)).split()), 12)

    def test_rejects_unknown_light_side(self):
        with self.assertRaises(ValueError):
            plan.object_prompt("a ferret", "front")

    def test_light_from_above_below_and_behind(self):
        self.assertIn("light coming from above", plan.object_prompt("a ferret", "top"))
        self.assertIn("light coming from below", plan.object_prompt("a ferret", "bottom"))
        self.assertIn("backlit", plan.object_prompt("a ferret", "behind"))


class ExpansionTest(unittest.TestCase):
    def test_resize_arguments_grow_left_and_top_with_negative_offsets(self):
        self.assertEqual(plan.expand_canvas(200, 100, left=10, top=5, right=20, bottom=0),
                         (-10, -5, 230, 105))

    def test_rejects_no_expansion_or_negative_sides(self):
        with self.assertRaises(ValueError):
            plan.expand_canvas(200, 100)
        with self.assertRaises(ValueError):
            plan.expand_canvas(200, 100, left=-4, right=8)

    def test_scale_expansion_keeps_small_jobs_unscaled(self):
        self.assertEqual(plan.scale_expansion(512, 512, 0, 0, 128, 0),
                         (512, 512, 0, 0, 128, 0))

    def test_scale_expansion_caps_the_long_side(self):
        self.assertEqual(plan.scale_expansion(2000, 1000, 500, 0, 500, 0, max_side=1536),
                         (1024, 512, 256, 0, 256, 0))

    def test_expand_mask_is_white_on_new_area_and_feathers_into_old_edge(self):
        mask = plan.expand_mask(20, 4, right=10, feather=4)
        self.assertEqual(len(mask), 30 * 4)
        row = list(mask[30:60])
        self.assertEqual(row[:16], [0] * 16)
        self.assertEqual(row[20:], [255] * 10)
        ramp = row[16:20]
        self.assertEqual(ramp, sorted(ramp))
        self.assertTrue(0 < ramp[0] < ramp[-1] < 255)

    def test_expand_mask_feathers_only_expanded_sides(self):
        mask = plan.expand_mask(20, 20, top=4, feather=4)
        width = 20
        self.assertEqual(mask[0], 255)  # new strip
        self.assertEqual(mask[(4 + 10) * width + 0], 0)  # left edge was not expanded
        self.assertTrue(0 < mask[4 * width + 10] < 255)  # first old row is feathered


class PatchPixelsTest(unittest.TestCase):
    def test_the_marked_pixels_become_the_opaque_patch_colour(self):
        rgba = bytes([10, 20, 30, 40] * 3)
        out = plan.patch_pixels(rgba, bytes([0, 200, 127]))
        self.assertEqual(out, bytes([10, 20, 30, 40, 128, 128, 128, 255, 10, 20, 30, 40]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            plan.patch_pixels(bytes(8), bytes(3))


class RemoveMaskTest(unittest.TestCase):
    def test_grow_and_feather_scale_with_selection(self):
        self.assertEqual(plan.mask_softening((0, 0, 50, 20)), (4, 3))
        self.assertEqual(plan.mask_softening((0, 0, 400, 100)), (16, 12))

    def test_remove_keeps_the_grown_border(self):
        self.assertEqual(plan.mask_softening((0, 0, 400, 100), "remove"), (16, 12))

    def test_changes_stay_inside_the_selection_with_a_soft_edge(self):
        for operation in ("replace", "modify", "add", "add_object", "details", "enhance_details"):
            self.assertEqual(plan.mask_softening((0, 0, 400, 100), operation), (0, 4), operation)
            self.assertEqual(plan.mask_softening((0, 0, 50, 20), operation), (0, 2), operation)


class SettingsAndRecipesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="atelier-ops-unit-"))
        self._pictures = os.environ.get("ATELIER_PICTURES")
        os.environ["ATELIER_PICTURES"] = str(self.tmp / "pics")  # never the user's Pictures

    def tearDown(self):
        if self._pictures is None:
            os.environ.pop("ATELIER_PICTURES", None)
        else:
            os.environ["ATELIER_PICTURES"] = self._pictures
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_settings_build_sampler_with_overrides(self):
        sampler = jobs.OperationSettings(steps=4).sampler(seed=7)
        self.assertEqual((sampler.steps, sampler.seed), (4, 7))
        self.assertEqual(sampler.checkpoint, jobs.DEFAULT_CHECKPOINT)

    def test_seed_is_kept_or_drawn(self):
        self.assertEqual(jobs.resolve_seed(42), 42)
        drawn = jobs.resolve_seed(None)
        self.assertTrue(0 <= drawn < 2 ** 31)

    def test_build_recipe_records_inputs_prompts_seed_and_model(self):
        settings = jobs.OperationSettings(steps=12)
        enhanced = enhance("a cat on a sofa")
        recipe = jobs.build_recipe("generate", "a cat on a sofa", enhanced, settings, 5,
                                   {"width": 64}, [{"path": "/r.png", "weight": 0.6}])
        self.assertEqual((recipe.operation, recipe.user_prompt, recipe.seed), ("generate", "a cat on a sofa", 5))
        self.assertEqual((recipe.positive, recipe.negative), (enhanced.positive, enhanced.negative))
        self.assertEqual(recipe.checkpoint, settings.checkpoint)
        self.assertEqual(recipe.params["width"], 64)
        self.assertEqual(recipe.params["steps"], 12)
        self.assertEqual(recipe.references, [{"path": "/r.png", "weight": 0.6}])

    def test_build_recipe_without_prompt_for_upscale(self):
        recipe = jobs.build_recipe("upscale", "", None, jobs.OperationSettings(), 0,
                                   {"factor": 2}, model="OmniSR_X2_DIV2K.safetensors")
        self.assertEqual((recipe.positive, recipe.negative), ("", ""))
        self.assertEqual(recipe.checkpoint, "OmniSR_X2_DIV2K.safetensors")

    def test_save_recipe_in_the_recipes_folder(self):
        doc = self.tmp / "art.kra"
        recipe = jobs.build_recipe("remove", "", enhance("clean background"), jobs.OperationSettings(), 1, {})
        path, warnings = jobs.save_recipe(recipe, str(doc))
        self.assertEqual(warnings, [])
        self.assertEqual(path.parent, export_names.recipe_folder(str(doc), self.tmp / "pics"))
        self.assertFalse((self.tmp / "art.atelier").exists())  # never next to the photo
        self.assertEqual(json.loads(path.read_text())["operation"], "remove")

    def test_save_recipe_writes_nothing_when_recipes_are_off(self):
        doc = self.tmp / "art.kra"
        recipe = jobs.build_recipe("remove", "", None, jobs.OperationSettings(), 1, {})
        off = jobs.OperationSettings(save_recipes=False)
        self.assertEqual(jobs.save_recipe(recipe, str(doc), off), (None, []))
        self.assertFalse((self.tmp / "pics").exists())
        self.assertEqual(jobs.save_recipe(recipe, "", off), (None, []))  # no unsaved-file warning
        path, warnings = jobs.save_recipe(recipe, str(doc), jobs.OperationSettings())
        self.assertEqual((path.parent, warnings),
                         (export_names.recipe_folder(str(doc), self.tmp / "pics"), []))

    def test_save_recipe_without_file_name_warns(self):
        recipe = jobs.build_recipe("remove", "", None, jobs.OperationSettings(), 1, {})
        self.assertEqual(jobs.save_recipe(recipe, ""), (None, [jobs.NO_FILE_WARNING]))

    def test_normalize_references_accepts_paths_and_weighted_pairs(self):
        self.assertEqual(jobs.normalize_references(["/a.png", ("/b.png", 0.3)]),
                         [("/a.png", 0.6), ("/b.png", 0.3)])

    def test_reference_specs_keep_plain_references_general(self):
        region = object()
        specs = jobs.normalize_reference_specs(
            ["/a.png", ("/b.png", 0.3),
             jobs.ReferenceSpec("/c.png", 0.8, role="style", region=region)])
        self.assertEqual(specs, [jobs.ReferenceSpec("/a.png", 0.6), jobs.ReferenceSpec("/b.png", 0.3),
                                 jobs.ReferenceSpec("/c.png", 0.8, "style", region)])
        self.assertEqual([s.role for s in specs], ["general", "general", "style"])

    def test_reference_specs_reject_an_unknown_role(self):
        with self.assertRaises(ValueError):
            jobs.normalize_reference_specs([jobs.ReferenceSpec("/a.png", 0.5, role="mood")])

    def test_reference_weight_types_by_role(self):
        self.assertEqual({role: jobs.adapter_weight_type(role) for role in jobs.ADAPTER_ROLES},
                         {"general": "", "style": "style transfer", "composition": "composition"})

    def test_reference_inputs_split_the_references_by_role(self):
        region = object()
        uploads, regions = [], []

        def upload(path):
            uploads.append(path)
            return "up" + path

        def upload_region(mask):
            regions.append(mask)
            return "mask.png"

        specs = [jobs.ReferenceSpec("/a.png", 0.6),
                 jobs.ReferenceSpec("/s.png", 0.9, "style", region),
                 jobs.ReferenceSpec("/c.png", 0.5, "composition"),
                 jobs.ReferenceSpec("/d.png", 0.7, "structure", region),
                 jobs.ReferenceSpec("/p.png", 1.2, "palette", region)]
        inputs = jobs.reference_inputs(specs, upload, upload_region,
                                       palette_of=lambda path: [(200, 30, 35), (30, 70, 200)])
        self.assertEqual(inputs.adapters, [
            wf.Reference("up/a.png", 0.6),
            wf.Reference("up/s.png", 0.9, mask="mask.png", weight_type="style transfer"),
            wf.Reference("up/c.png", 0.5, weight_type="composition")])
        self.assertEqual(inputs.guides, [wf.DepthGuide("up/d.png", strength=0.7)])
        self.assertEqual(inputs.phrases, ["(color palette of red, blue:1.2)"])
        self.assertEqual(uploads, ["/a.png", "/s.png", "/c.png", "/d.png"])
        self.assertEqual(regions, [region])  # a region only shapes an IP-Adapter role
        self.assertEqual([e.get("role") for e in inputs.entries],
                         [None, "style", "composition", "structure", "palette"])
        self.assertEqual(inputs.entries[4]["uploaded"], None)

    def test_plain_references_give_todays_adapters_and_entries(self):
        inputs = jobs.reference_inputs(jobs.normalize_reference_specs([("/a.png", 0.4)]),
                                       lambda path: "up_a.png", None, None)
        self.assertEqual(inputs.adapters, [wf.Reference("up_a.png", 0.4)])
        self.assertEqual((inputs.guides, inputs.phrases), ([], []))
        self.assertEqual(inputs.entries, [{"path": "/a.png", "weight": 0.4, "uploaded": "up_a.png"}])

    def test_with_phrases_adds_to_the_positive_prompt_only_when_there_are_phrases(self):
        enhanced = enhance("a cat", "photo", [])
        self.assertIs(jobs.with_phrases(enhanced, ["", "  "]), enhanced)
        added = jobs.with_phrases(enhanced, ["color palette of blue", "misty dawn"])
        self.assertEqual(added.positive, enhanced.positive + ", color palette of blue, misty dawn")
        self.assertEqual(added.negative, enhanced.negative)

    def test_a_zero_weight_structure_reference_adds_no_guide_and_no_upload(self):
        uploads = []
        inputs = jobs.reference_inputs([jobs.ReferenceSpec("/d.png", 0.0, "structure")],
                                       lambda path: uploads.append(path) or "up_d.png", None, None)
        self.assertEqual((inputs.guides, uploads), ([], []))
        self.assertEqual(inputs.entries[0]["uploaded"], None)

    def test_a_region_is_recorded_only_where_it_acts(self):
        region = object()
        self.assertNotIn("region", jobs.reference_entry(
            jobs.ReferenceSpec("/d.png", 0.5, "structure", region), "up_d.png"))
        self.assertNotIn("region", jobs.reference_entry(
            jobs.ReferenceSpec("/p.png", 1.0, "palette", region), None))

    def test_a_general_reference_recipe_entry_is_unchanged(self):
        self.assertEqual(jobs.reference_entry(jobs.ReferenceSpec("/a.png", 0.6), "up_a.png"),
                         {"path": "/a.png", "weight": 0.6, "uploaded": "up_a.png"})
        self.assertEqual(jobs.reference_entry(jobs.ReferenceSpec("/b.png", 0.4, "composition", object()),
                                              "up_b.png"),
                         {"path": "/b.png", "weight": 0.4, "uploaded": "up_b.png",
                          "role": "composition", "region": True})


class FakeEngine:
    def __init__(self, images):
        self.images, self.graphs = images, []

    def run(self, graph, timeout=600):
        self.graphs.append((graph, timeout))
        return self.images

    def download(self, image):
        return b"png:" + image["filename"].encode()


class RunSingleTest(unittest.TestCase):
    def test_returns_first_image_bytes(self):
        engine = FakeEngine([{"filename": "a.png"}, {"filename": "b.png"}])
        self.assertEqual(jobs.run_single(engine, {"1": {}}, timeout=9), b"png:a.png")
        self.assertEqual(engine.graphs, [({"1": {}}, 9)])

    def test_no_image_is_an_engine_error(self):
        with self.assertRaises(ComfyError):
            jobs.run_single(FakeEngine([]), {}, timeout=1)


class TechniqueSharesTest(unittest.TestCase):
    def test_weights_become_whole_percentages_that_add_up_to_100(self):
        self.assertEqual(plan.technique_shares([1.0]), [100])
        self.assertEqual(plan.technique_shares([0.7, 0.3]), [70, 30])
        self.assertEqual(plan.technique_shares([1.0, 1.0, 1.0]), [34, 33, 33])
        self.assertEqual(plan.technique_shares([2.0, 0.5]), [80, 20])

    def test_shares_match_the_layer_mix(self):
        weights = [0.7, 0.2, 0.1]
        opacities = plan.layer_opacities(weights)
        remaining, visible = 1.0, []
        for opacity in reversed(opacities):  # what each layer contributes, top to bottom
            visible.append(remaining * opacity)
            remaining -= remaining * opacity
        self.assertEqual(plan.technique_shares(weights),
                         [round(100 * v) for v in reversed(visible)])

    def test_no_or_bad_weights_are_refused(self):
        for bad in ([], [0, 0], [-1, 2]):
            with self.assertRaises(ValueError):
                plan.technique_shares(bad)


class CanvasPlanTest(unittest.TestCase):
    def test_face_identity_is_off_or_a_face_reference_weight(self):
        # real engine, the couple at a bar at strength 0.8: 0.6 keeps both people; 0.9 is a photo
        self.assertEqual(plan.DEFAULT_FACE_IDENTITY, 0.6)
        self.assertIsNone(plan.check_face_identity(0))
        self.assertIsNone(plan.check_face_identity(None))
        self.assertEqual(plan.check_face_identity(0.654), 0.65)
        for bad in (-0.1, 1.01):
            with self.assertRaises(ValueError):
                plan.check_face_identity(bad)
        self.assertEqual(plan.DEFAULT_PEOPLE_STRENGTH, 0.0)  # with the faces kept: off

    def test_people_strength_is_off_or_a_lighter_repaint(self):
        self.assertIsNone(plan.check_people_strength(0))
        self.assertIsNone(plan.check_people_strength(None))
        self.assertEqual(plan.check_people_strength(0.456), 0.46)
        for bad in (-0.1, 0.96):
            with self.assertRaises(ValueError):
                plan.check_people_strength(bad)
        # people are only protected when their repaint is lighter than the rest
        self.assertEqual(plan.people_pass(0.8, 0.4), 0.4)
        self.assertIsNone(plan.people_pass(0.4, 0.4))
        self.assertIsNone(plan.people_pass(0.3, 0.4))
        self.assertIsNone(plan.people_pass(0.8, None))

    def test_fidelity_is_off_or_a_controlnet_strength(self):
        self.assertIsNone(plan.check_fidelity(0))
        self.assertIsNone(plan.check_fidelity(None))
        self.assertEqual(plan.check_fidelity(0.654), 0.65)
        self.assertEqual(plan.check_fidelity(1), 1.0)
        for bad in (-0.1, 1.01):
            with self.assertRaises(ValueError):
                plan.check_fidelity(bad)

    def test_a_single_colour_canvas_is_blank(self):
        self.assertTrue(plan.canvas_is_blank(bytes([255, 255, 255, 255]) * 64))
        self.assertTrue(plan.canvas_is_blank(b""))

    def test_any_other_colour_means_there_is_something_to_paint_over(self):
        pixels = bytes([255, 255, 255, 255]) * 63 + bytes([10, 20, 30, 255])
        self.assertFalse(plan.canvas_is_blank(pixels))

    def test_technique_strength_range(self):
        self.assertEqual(plan.DEFAULT_TECHNIQUE_STRENGTH, 0.8)
        self.assertEqual(plan.DEFAULT_FIDELITY, 0.45)
        self.assertEqual(plan.DEFAULT_STYLE_REFERENCE, 0.0)
        self.assertIsNone(plan.check_style_reference(0))
        self.assertEqual(plan.check_style_reference(0.66), 0.66)
        with self.assertRaises(ValueError):
            plan.check_style_reference(1.5)
        self.assertEqual(plan.check_technique_strength(0.3), 0.3)
        for value in (0.05, 0.96):
            with self.assertRaises(ValueError, msg=value):
                plan.check_technique_strength(value)


class TouchingTest(unittest.TestCase):
    """What Klein added: the parts of its change connected to the mark."""

    def test_keeps_the_parts_connected_to_the_seeds(self):
        mask = bytes([255, 255, 0, 0, 255,
                      0, 255, 0, 0, 255,
                      0, 255, 255, 0, 0])
        seeds = bytes([0] * 5 + [0, 255, 0, 0, 0] + [0] * 5)
        self.assertEqual(plan.touching(mask, seeds, 5, 3), bytes([255, 255, 0, 0, 0,
                                                                   0, 255, 0, 0, 0,
                                                                   0, 255, 255, 0, 0]))

    def test_a_seed_outside_the_mask_keeps_nothing(self):
        self.assertEqual(plan.touching(bytes([0, 255]), bytes([255, 0]), 2, 1), bytes([0, 0]))

    def test_diagonals_do_not_connect(self):
        self.assertEqual(plan.touching(bytes([255, 0, 0, 255]), bytes([255, 0, 0, 0]), 2, 2),
                         bytes([255, 0, 0, 0]))

    def test_sizes_must_match(self):
        with self.assertRaises(ValueError):
            plan.touching(bytes(4), bytes(3), 2, 2)


if __name__ == "__main__":
    unittest.main()


class DetailPlanTest(unittest.TestCase):
    def test_faces_hands_and_feet_each_have_their_own_prompt(self):
        self.assertEqual(list(plan.DETAIL_KINDS), ["face", "hand", "foot"])
        self.assertIn("five fingers", plan.DETAIL_KINDS["hand"].positive)
        self.assertIn("extra fingers", plan.DETAIL_KINDS["hand"].negative)
        self.assertIn("eyes", plan.DETAIL_KINDS["face"].positive)
        self.assertIn("toes", plan.DETAIL_KINDS["foot"].positive)
        for kind in plan.DETAIL_KINDS.values():  # it serves photos and paintings alike
            self.assertNotIn("photo", kind.positive)

    def test_detail_strength_keeps_the_part_recognisable(self):
        self.assertEqual(plan.DEFAULT_DETAIL_STRENGTH, 0.4)
        self.assertEqual(plan.check_detail_strength(0.55), 0.55)
        for bad in (0.1, 0.8):
            with self.assertRaises(ValueError):
                plan.check_detail_strength(bad)

    def test_tiny_detections_are_skipped(self):
        self.assertFalse(plan.worth_detailing((10, 10, 12, 30)))
        self.assertTrue(plan.worth_detailing((10, 10, 40, 30)))

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            plan.check_detail_kinds(["face", "tail"])
        self.assertEqual(plan.check_detail_kinds(["foot", "face", "face"]), ["face", "foot"])


class SplitRegionsTest(unittest.TestCase):
    @staticmethod
    def alpha(width, height, rects):
        data = bytearray(width * height)
        for x, y, w, h in rects:
            for yy in range(y, y + h):
                data[yy * width + x:yy * width + x + w] = b"\xff" * w
        return bytes(data)

    def test_separate_painted_areas_become_separate_regions(self):
        alpha = self.alpha(200, 100, [(10, 10, 40, 30), (120, 50, 50, 40)])
        self.assertEqual(plan.split_regions(200, 100, alpha),
                         [(10, 10, 40, 30), (120, 50, 50, 40)])

    def test_touching_strokes_are_one_region(self):
        alpha = self.alpha(200, 100, [(10, 10, 40, 30), (48, 30, 40, 30)])
        self.assertEqual(plan.split_regions(200, 100, alpha), [(10, 10, 78, 50)])

    def test_specks_are_ignored_and_nothing_painted_is_no_region(self):
        alpha = self.alpha(200, 100, [(10, 10, 40, 30), (150, 80, 3, 3)])
        self.assertEqual(plan.split_regions(200, 100, alpha), [(10, 10, 40, 30)])
        self.assertEqual(plan.split_regions(200, 100, bytes(200 * 100)), [])


class ColourMatchTest(unittest.TestCase):
    """Integrate, step 1: the object takes the mean and contrast of its surroundings."""

    def test_full_amount_moves_the_object_to_the_surroundings(self):
        tables = plan.colour_match_tables([(100, 100, 100), (140, 140, 140)],
                                          [(160, 80, 40), (200, 120, 80)], amount=1.0)
        self.assertEqual([tables[c][100] for c in range(3)], [160, 80, 40])
        self.assertEqual([tables[c][140] for c in range(3)], [200, 120, 80])

    def test_zero_amount_changes_nothing(self):
        tables = plan.colour_match_tables([(10, 20, 30)], [(200, 200, 200)], amount=0.0)
        self.assertEqual(tables, [bytes(range(256))] * 3)

    def test_partial_amount_mixes_and_values_stay_in_range(self):
        tables = plan.colour_match_tables([(100, 100, 100)], [(200, 200, 200)], amount=0.5)
        self.assertEqual(tables[0][100], 150)
        self.assertEqual(tables[0][255], 255)  # clamped
        self.assertTrue(all(len(table) == 256 for table in tables))

    def test_contrast_change_is_limited(self):
        # a flat object would otherwise be stretched without bound
        tables = plan.colour_match_tables([(100, 0, 0), (101, 0, 0)], [(0, 0, 0), (255, 0, 0)],
                                          amount=1.0)
        self.assertLessEqual(tables[0][101] - tables[0][100], 2)

    def test_needs_pixels_on_both_sides(self):
        with self.assertRaises(ValueError):
            plan.colour_match_tables([], [(1, 2, 3)], amount=1.0)
        with self.assertRaises(ValueError):
            plan.colour_match_tables([(1, 2, 3)], [(1, 2, 3)], amount=1.5)


class IntegratePromptTest(unittest.TestCase):
    def test_asks_for_the_scene_light_shadows_and_quality(self):
        positive, negative = plan.integrate_prompt("a red armchair", "left")
        self.assertTrue(positive.startswith("a red armchair, "))
        for phrase in ("lighting from the left", "contact shadows", "matching colour grading",
                       "film grain", "well-formed"):
            self.assertIn(phrase, positive)
        for phrase in ("pasted", "halo", "mismatched lighting", "malformed"):
            self.assertIn(phrase, negative)

    def test_works_without_a_description(self):
        positive, _ = plan.integrate_prompt("  ", "right")
        self.assertTrue(positive.startswith("seamlessly integrated"))
        self.assertIn("lighting from the right", positive)

    def test_light_side_is_checked(self):
        with self.assertRaises(ValueError):
            plan.integrate_prompt("x", "above")
        self.assertIn("lighting from above", plan.integrate_prompt("x", "top")[0])
        self.assertIn("backlit", plan.integrate_prompt("x", "behind")[0])

    def test_integrate_keeps_a_margin_for_contact_shadows(self):
        self.assertEqual(plan.mask_softening((0, 0, 400, 100), "integrate"), (32, 16))
        self.assertEqual(plan.mask_softening((0, 0, 50, 20), "integrate"), (8, 4))


class DepthBlurAreaTest(unittest.TestCase):
    """Depth of field from DA3: 0 (sharp) at the subject's depth, 255 (full blur) at `span` grey
    levels of depth away or more; near is bright in the depth map, the sky counts as farthest."""

    def test_blur_grows_with_the_distance_from_the_subject_depth(self):
        depth = bytes([200, 200, 200, 150, 100, 0])
        subject = bytes([255, 255, 0, 0, 0, 0])
        area = plan.depth_blur_area(depth, subject, None, span=100)
        self.assertEqual(list(area), [0, 0, 0, 127, 255, 255])

    def test_the_subject_stays_sharp_even_where_its_depth_differs(self):
        depth = bytes([200, 60, 200, 60])
        subject = bytes([255, 255, 255, 0])
        self.assertEqual(list(plan.depth_blur_area(depth, subject, None, span=100))[:3], [0, 0, 0])

    def test_nearer_than_the_subject_blurs_too(self):
        area = plan.depth_blur_area(bytes([100, 150]), bytes([255, 0]), None, span=100)
        self.assertEqual(list(area), [0, 127])

    def test_the_sky_is_the_farthest_whatever_its_depth_says(self):
        # DA3-Small has no sky head: a clear sky came out lighter (nearer) than the far city
        depth = bytes([220, 200, 200])
        subject = bytes([255, 0, 0])
        sky = bytes([0, 255, 0])
        self.assertEqual(list(plan.depth_blur_area(depth, subject, sky, span=100)), [0, 255, 51])

    def test_it_needs_a_subject_and_matching_sizes(self):
        with self.assertRaises(ValueError):
            plan.depth_blur_area(bytes([1, 2]), bytes([0, 0]), None)
        with self.assertRaises(ValueError):
            plan.depth_blur_area(bytes([1, 2]), bytes([255]), None)
        with self.assertRaises(ValueError):
            plan.depth_blur_area(bytes([1, 2]), bytes([255, 0]), bytes([0]))


class CutOutTest(unittest.TestCase):
    """Integrate: a pasted object still on its own rectangle of background is cut out first."""

    @staticmethod
    def alpha(width, height, box, value=255):
        data = bytearray(width * height)
        x, y, w, h = box
        for row in range(y, y + h):
            data[row * width + x:row * width + x + w] = bytes([value]) * w
        return bytes(data)

    def test_an_opaque_pasted_rectangle_is_found(self):
        alpha = self.alpha(100, 80, (20, 10, 30, 40))
        self.assertEqual(plan.opaque_box(alpha, 100, 80), (20, 10, 30, 40))

    def test_a_cut_out_or_empty_layer_is_not_a_rectangle(self):
        ring = bytearray(self.alpha(100, 80, (20, 10, 30, 40)))
        for row in range(20, 40):  # a hole: it already has a shape of its own
            ring[row * 100 + 25:row * 100 + 45] = bytes(20)
        self.assertIsNone(plan.opaque_box(bytes(ring), 100, 80))
        self.assertIsNone(plan.opaque_box(bytes(8000), 100, 80))
        half = self.alpha(100, 80, (20, 10, 30, 40), value=128)  # see-through, not pasted
        self.assertIsNone(plan.opaque_box(half, 100, 80))

    def test_a_layer_as_big_as_the_picture_is_the_photo(self):
        self.assertIsNone(plan.opaque_box(self.alpha(100, 80, (0, 0, 100, 80)), 100, 80))
        self.assertIsNone(plan.opaque_box(self.alpha(100, 80, (2, 2, 96, 76)), 100, 80))

    def test_a_matte_is_used_only_when_it_found_an_object(self):
        self.assertTrue(plan.matte_usable(bytes([255]) * 30 + bytes(70)))
        self.assertFalse(plan.matte_usable(bytes(100)))  # nothing found
        self.assertFalse(plan.matte_usable(bytes([255]) * 99 + bytes(1)))  # all of it: no cut

    def test_the_mark_keeps_only_the_object(self):
        self.assertEqual(plan.cut_mark(bytes([255, 255, 128, 0]), bytes([0, 200, 255, 255])),
                         bytes([0, 200, 128, 0]))
        with self.assertRaises(ValueError):
            plan.cut_mark(bytes(3), bytes(4))
