import unittest

from krita_atelier.comfyui import workflows as wf

CKPT = "RealVisXL_V5.0_fp16.safetensors"


def by_type(graph, class_type):
    return [(nid, n) for nid, n in graph.items() if n["class_type"] == class_type]


def node_id(graph, class_type):
    return one(graph, class_type)[0]


def one(graph, class_type):
    nodes = by_type(graph, class_type)
    assert len(nodes) == 1, f"expected one {class_type}, got {len(nodes)}"
    return nodes[0]


def source(graph, link):
    return graph[link[0]]["class_type"]


class TextToImageTest(unittest.TestCase):
    def setUp(self):
        self.sampler = wf.Sampler(checkpoint=CKPT, seed=7)
        self.g = wf.text_to_image(self.sampler, "a cat", "blurry", 1216, 832, prefix="atelier")

    def test_sampler_settings_and_size(self):
        _, ks = one(self.g, "KSampler")
        i = ks["inputs"]
        self.assertEqual((i["seed"], i["steps"], i["cfg"]), (7, 30, 5.0))
        self.assertEqual((i["sampler_name"], i["scheduler"], i["denoise"]), ("dpmpp_2m", "karras", 1.0))
        _, latent = one(self.g, "EmptyLatentImage")
        self.assertEqual((latent["inputs"]["width"], latent["inputs"]["height"]), (1216, 832))

    def test_prompts_and_output(self):
        texts = sorted(n["inputs"]["text"] for _, n in by_type(self.g, "CLIPTextEncode"))
        self.assertEqual(texts, ["a cat", "blurry"])
        _, save = one(self.g, "SaveImage")
        self.assertEqual(save["inputs"]["filename_prefix"], "atelier")
        self.assertEqual(source(self.g, save["inputs"]["images"]), "VAEDecode")

    def test_all_links_point_to_existing_nodes(self):
        for node in self.g.values():
            for value in node["inputs"].values():
                if isinstance(value, list):
                    self.assertIn(value[0], self.g)


class ReferencesTest(unittest.TestCase):
    def test_each_reference_chains_an_ip_adapter_into_the_sampler_model(self):
        refs = [wf.Reference("ref_a.png", 0.6), wf.Reference("ref_b.png", 0.4)]
        g = wf.text_to_image(wf.Sampler(CKPT, seed=1), "x", "y", 1024, 1024, references=refs)
        adapters = by_type(g, "IPAdapterAdvanced")
        self.assertEqual(sorted(n["inputs"]["weight"] for _, n in adapters), [0.4, 0.6])
        loads = sorted(n["inputs"]["image"] for _, n in by_type(g, "LoadImage"))
        self.assertEqual(loads, ["ref_a.png", "ref_b.png"])
        _, ks = one(g, "KSampler")
        self.assertEqual(source(g, ks["inputs"]["model"]), "IPAdapterAdvanced")
        _, loader = one(g, "IPAdapterModelLoader")
        self.assertEqual(loader["inputs"]["ipadapter_file"], "ip-adapter_sdxl_vit-h.safetensors")
        _, vision = one(g, "CLIPVisionLoader")
        self.assertEqual(vision["inputs"]["clip_name"], "clip-vision_vit-h.safetensors")

    def test_a_style_reference_passes_on_its_look_not_its_content(self):
        g = wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.9,
                              references=[wf.Reference("look.png", 1.0, style=True),
                                          wf.Reference("ref.png", 0.4)])
        kinds = [n["inputs"]["weight_type"] for _, n in by_type(g, "IPAdapterAdvanced")]
        self.assertEqual(sorted(kinds), ["linear", "strong style transfer"])

    def test_a_face_reference_acts_only_inside_its_mask(self):
        # two people: each real face is kept only where it is, or the faces would blend
        g = wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.8,
                              references=[wf.Reference("face0.png", 0.6, face=True, mask="area0.png"),
                                          wf.Reference("face1.png", 0.6, face=True, mask="area1.png"),
                                          wf.Reference("ref.png", 0.4)])
        files = sorted(n["inputs"]["ipadapter_file"] for _, n in by_type(g, "IPAdapterModelLoader"))
        self.assertEqual(files, ["ip-adapter-plus-face_sdxl_vit-h.safetensors",
                                 "ip-adapter_sdxl_vit-h.safetensors"])
        masked = {}
        for _, adapter in by_type(g, "IPAdapterAdvanced"):
            image = g[adapter["inputs"]["image"][0]]["inputs"]["image"]
            attn = adapter["inputs"].get("attn_mask")
            masked[image] = g[attn[0]]["inputs"] if attn else None
        self.assertEqual(masked, {"face0.png": {"image": "area0.png", "channel": "red"},
                                  "face1.png": {"image": "area1.png", "channel": "red"},
                                  "ref.png": None})

    def test_no_references_means_no_ip_adapter_nodes(self):
        g = wf.text_to_image(wf.Sampler(CKPT, seed=1), "x", "y", 1024, 1024)
        self.assertEqual(by_type(g, "IPAdapterAdvanced"), [])

    def test_a_weight_type_chooses_what_the_reference_lends(self):
        g = wf.text_to_image(wf.Sampler(CKPT, seed=1), "x", "y", 1024, 1024,
                             references=[wf.Reference("look.png", 0.8, weight_type="style transfer"),
                                         wf.Reference("layout.png", 0.5, weight_type="composition"),
                                         wf.Reference("ref.png", 0.6)])
        kinds = {g[n["inputs"]["image"][0]]["inputs"]["image"]: n["inputs"]["weight_type"]
                 for _, n in by_type(g, "IPAdapterAdvanced")}
        self.assertEqual(kinds, {"look.png": "style transfer", "layout.png": "composition",
                                 "ref.png": "linear"})


class DepthGuideTest(unittest.TestCase):
    def test_a_depth_guide_conditions_text_to_image_on_the_depth_of_its_photo(self):
        g = wf.text_to_image(wf.Sampler(CKPT, seed=1), "x", "y", 1024, 1024,
                             guides=[wf.DepthGuide("room.png", strength=0.7)])
        _, depth = one(g, "DepthAnythingV2Preprocessor")
        self.assertEqual(depth["inputs"]["ckpt_name"], "depth_anything_v2_vits.pth")
        self.assertEqual(g[depth["inputs"]["image"][0]]["inputs"]["image"], "room.png")
        _, typed = one(g, "SetUnionControlNetType")
        self.assertEqual(typed["inputs"]["type"], "depth")
        _, loader = one(g, "ControlNetLoader")
        self.assertEqual(loader["inputs"]["control_net_name"], wf.CONTROLNET_UNION_SDXL)
        _, applied = one(g, "ControlNetApplyAdvanced")
        self.assertEqual(applied["inputs"]["strength"], 0.7)
        self.assertEqual(source(g, applied["inputs"]["image"]), "DepthAnythingV2Preprocessor")
        _, ks = one(g, "KSampler")
        self.assertEqual(ks["inputs"]["positive"], [one(g, "ControlNetApplyAdvanced")[0], 0])
        self.assertEqual(ks["inputs"]["negative"], [one(g, "ControlNetApplyAdvanced")[0], 1])

    def test_without_guides_text_to_image_has_no_controlnet(self):
        g = wf.text_to_image(wf.Sampler(CKPT, seed=1), "x", "y", 1024, 1024)
        self.assertEqual(by_type(g, "ControlNetApplyAdvanced"), [])

    def test_image_to_image_chains_the_canvas_edges_and_the_depth_guide(self):
        g = wf.image_to_image(wf.Sampler(CKPT, seed=2), "canvas.png", "p", "n", 0.8,
                              structure=wf.Structure(strength=0.5),
                              guides=[wf.DepthGuide("room.png", strength=0.6)])
        applied = by_type(g, "ControlNetApplyAdvanced")
        self.assertEqual(sorted(n["inputs"]["strength"] for _, n in applied), [0.5, 0.6])
        types = sorted(n["inputs"]["type"] for _, n in by_type(g, "SetUnionControlNetType"))
        self.assertEqual(types, ["canny/lineart/anime_lineart/mlsd", "depth"])
        _, ks = one(g, "KSampler")
        last = g[ks["inputs"]["positive"][0]]
        self.assertEqual(last["class_type"], "ControlNetApplyAdvanced")
        self.assertEqual(source(g, last["inputs"]["positive"]), "ControlNetApplyAdvanced")

    def test_a_depth_guide_strength_must_be_in_range(self):
        for strength in (0, 2.5):
            with self.assertRaises(ValueError):
                wf.text_to_image(wf.Sampler(CKPT, seed=1), "x", "y", 1024, 1024,
                                 guides=[wf.DepthGuide("room.png", strength=strength)])


class KleinEraseTest(unittest.TestCase):
    def test_the_mark_is_erased_before_klein_sees_the_picture(self):
        g = wf.klein_edit(wf.Klein(seed=5), "draw", 1024, 768, ["crop.png"], exact=1,
                          erase="mask.png")
        _, fill = one(g, "INPAINT_InpaintWithModel")
        self.assertEqual(source(g, fill["inputs"]["inpaint_model"]), "INPAINT_LoadInpaintModel")
        self.assertEqual(one(g, "INPAINT_LoadInpaintModel")[1]["inputs"]["model_name"],
                         wf.MAT_MODEL)
        self.assertEqual(g[fill["inputs"]["image"][0]]["inputs"]["image"], "crop.png")
        mask = g[fill["inputs"]["mask"][0]]
        self.assertEqual((mask["class_type"], mask["inputs"]["image"], mask["inputs"]["channel"]),
                         ("LoadImageMask", "mask.png", "red"))
        _, encode = one(g, "VAEEncode")
        self.assertEqual(source(g, encode["inputs"]["pixels"]), "INPAINT_InpaintWithModel")

    def test_only_the_picture_being_edited_is_erased(self):
        g = wf.klein_edit(wf.Klein(seed=5), "draw", 1024, 768, ["crop.png", "ref.png"], exact=1,
                          erase="mask.png")
        self.assertEqual(len(by_type(g, "INPAINT_InpaintWithModel")), 1)

    def test_without_erase_nothing_is_filled(self):
        g = wf.klein_edit(wf.Klein(seed=5), "draw", 1024, 768, ["crop.png"], exact=1)
        self.assertEqual(by_type(g, "INPAINT_InpaintWithModel"), [])


class KleinEditTest(unittest.TestCase):
    def setUp(self):
        self.g = wf.klein_edit(wf.Klein(seed=5), "make it a watercolor", 1024, 768,
                               ["canvas.png", "ref_a.png", "ref_b.png"], prefix="atelier_edit")

    def test_loads_the_klein_files(self):
        self.assertEqual(one(self.g, "UnetLoaderGGUF")[1]["inputs"]["unet_name"],
                         "flux-2-klein-4b-Q4_K_M.gguf")
        clip = one(self.g, "CLIPLoader")[1]["inputs"]
        self.assertEqual((clip["clip_name"], clip["type"]),
                         ("qwen_3_4b_fp4_flux2.safetensors", "flux2"))
        self.assertEqual(one(self.g, "VAELoader")[1]["inputs"]["vae_name"], "flux2-vae.safetensors")

    def test_every_image_is_a_reference_latent_on_both_conditionings_canvas_first(self):
        refs = by_type(self.g, "ReferenceLatent")
        self.assertEqual(len(refs), 6)
        _, guider = one(self.g, "CFGGuider")
        for key in ("positive", "negative"):
            chain, link = [], guider["inputs"][key]
            while self.g[link[0]]["class_type"] == "ReferenceLatent":
                node = self.g[link[0]]
                encoded = self.g[node["inputs"]["latent"][0]]
                scaled = self.g[encoded["inputs"]["pixels"][0]]
                chain.append(self.g[scaled["inputs"]["image"][0]]["inputs"]["image"])
                link = node["inputs"]["conditioning"]
            self.assertEqual(source(self.g, link), "CLIPTextEncode")
            self.assertEqual(list(reversed(chain)), ["canvas.png", "ref_a.png", "ref_b.png"])
        texts = sorted(n["inputs"]["text"] for _, n in by_type(self.g, "CLIPTextEncode"))
        self.assertEqual(texts, ["", "make it a watercolor"])

    def test_the_picture_being_edited_is_encoded_at_the_output_size(self):
        # rescaled to one megapixel it landed on a grid 0.3 % larger than the output and Klein
        # moved every edge by up to ~13 px of a 4032 px photo (doubled edges in Back to photo)
        g = wf.klein_edit(wf.Klein(seed=5), "x", 1184, 880, ["canvas.png", "ref_a.png"], exact=1)
        encoded = {}
        for _, node in by_type(g, "VAEEncode"):
            pixels = g[node["inputs"]["pixels"][0]]
            loaded = pixels if pixels["class_type"] == "LoadImage" else g[pixels["inputs"]["image"][0]]
            encoded[loaded["inputs"]["image"]] = pixels["class_type"]
        self.assertEqual(encoded, {"canvas.png": "LoadImage", "ref_a.png": "ImageScaleToTotalPixels"})
        self.assertEqual(len(by_type(self.g, "ImageScaleToTotalPixels")), 3)  # default: all scaled

    def test_distilled_sampling_at_the_requested_size(self):
        _, guider = one(self.g, "CFGGuider")
        self.assertEqual(guider["inputs"]["cfg"], 1.0)
        self.assertEqual(one(self.g, "RandomNoise")[1]["inputs"]["noise_seed"], 5)
        self.assertEqual(one(self.g, "KSamplerSelect")[1]["inputs"]["sampler_name"], "euler")
        sigmas = one(self.g, "Flux2Scheduler")[1]["inputs"]
        self.assertEqual((sigmas["steps"], sigmas["width"], sigmas["height"]), (4, 1024, 768))
        latent = one(self.g, "EmptyFlux2LatentImage")[1]["inputs"]
        self.assertEqual((latent["width"], latent["height"]), (1024, 768))
        _, save = one(self.g, "SaveImage")
        self.assertEqual(save["inputs"]["filename_prefix"], "atelier_edit")
        self.assertEqual(source(self.g, save["inputs"]["images"]), "VAEDecode")

    def test_size_must_be_a_multiple_of_16(self):
        with self.assertRaises(ValueError):
            wf.klein_edit(wf.Klein(seed=1), "x", 1000, 768, ["canvas.png"])

    def test_no_lora_by_default(self):
        _, guider = one(self.g, "CFGGuider")
        self.assertEqual(source(self.g, guider["inputs"]["model"]), "UnetLoaderGGUF")
        self.assertEqual(by_type(self.g, "LoraLoaderModelOnly"), [])

    def test_loras_patch_the_model_in_order(self):
        model = wf.Klein(seed=1, loras=(("remove.safetensors", 1.1), ("style.safetensors", 0.5)))
        g = wf.klein_edit(model, "Remove the highlighted object from the scene", 512, 512,
                          ["canvas.png"])
        _, guider = one(g, "CFGGuider")
        last = g[guider["inputs"]["model"][0]]
        self.assertEqual(last["class_type"], "LoraLoaderModelOnly")
        self.assertEqual((last["inputs"]["lora_name"], last["inputs"]["strength_model"]),
                         ("style.safetensors", 0.5))
        first = g[last["inputs"]["model"][0]]
        self.assertEqual((first["inputs"]["lora_name"], first["inputs"]["strength_model"]),
                         ("remove.safetensors", 1.1))
        self.assertEqual(source(g, first["inputs"]["model"]), "UnetLoaderGGUF")

    def test_without_images_it_is_text_to_image(self):
        g = wf.klein_edit(wf.Klein(seed=2), "a red fox", 1024, 1024, [])
        self.assertEqual(by_type(g, "ReferenceLatent"), [])
        self.assertEqual(by_type(g, "LoadImage"), [])
        _, guider = one(g, "CFGGuider")
        self.assertEqual(source(g, guider["inputs"]["positive"]), "CLIPTextEncode")


class InpaintTest(unittest.TestCase):
    def test_full_inpaint_uses_fooocus_patch_and_composites_only_the_mask(self):
        g = wf.inpaint(wf.Sampler(CKPT, seed=3), "img.png", "mask.png", "remove", "neg")
        one(g, "INPAINT_LoadFooocusInpaint")
        _, apply = one(g, "INPAINT_ApplyFooocusInpaint")
        _, ks = one(g, "KSampler")
        self.assertEqual(ks["inputs"]["denoise"], 1.0)
        self.assertEqual(source(g, ks["inputs"]["model"]), "INPAINT_ApplyFooocusInpaint")
        _, fill = one(g, "INPAINT_MaskedFill")
        self.assertEqual(fill["inputs"]["fill"], "navier-stokes")
        _, comp = one(g, "ImageCompositeMasked")
        self.assertEqual(source(g, comp["inputs"]["mask"]), "LoadImageMask")

    def test_refine_keeps_original_pixels_as_start(self):
        g = wf.inpaint(wf.Sampler(CKPT, seed=3), "img.png", "mask.png", "p", "n", denoise=0.42)
        _, ks = one(g, "KSampler")
        self.assertEqual(ks["inputs"]["denoise"], 0.42)
        self.assertEqual(by_type(g, "INPAINT_MaskedFill"), [])


class OutpaintTest(unittest.TestCase):
    def test_pads_image_and_inpaints_the_new_area(self):
        g = wf.outpaint(wf.Sampler(CKPT, seed=5), "img.png", "beach", "neg", left=256, right=0, top=0, bottom=128)
        _, pad = one(g, "ImagePadForOutpaint")
        i = pad["inputs"]
        self.assertEqual((i["left"], i["top"], i["right"], i["bottom"]), (256, 0, 0, 128))
        _, enc = one(g, "INPAINT_VAEEncodeInpaintConditioning")
        self.assertEqual(enc["inputs"]["mask"], [pad_id(g), 1])

    def test_rejects_no_expansion(self):
        with self.assertRaises(ValueError):
            wf.outpaint(wf.Sampler(CKPT, seed=5), "img.png", "p", "n")


def pad_id(g):
    return one(g, "ImagePadForOutpaint")[0]


class UpscaleTest(unittest.TestCase):
    def test_factor_selects_model(self):
        g2 = wf.upscale("img.png", 2)
        g4 = wf.upscale("img.png", 4)
        self.assertEqual(one(g2, "UpscaleModelLoader")[1]["inputs"]["model_name"], "OmniSR_X2_DIV2K.safetensors")
        self.assertEqual(one(g4, "UpscaleModelLoader")[1]["inputs"]["model_name"], "OmniSR_X4_DIV2K.safetensors")
        self.assertEqual(source(g2, one(g2, "SaveImage")[1]["inputs"]["images"]), "ImageUpscaleWithModel")

    def test_unsupported_factor(self):
        with self.assertRaises(ValueError):
            wf.upscale("img.png", 3.5)

    def test_jpeg_artifacts_cleaned_before_the_upscale(self):
        g = wf.upscale("img.png", 4, model=wf.PHOTO_UPSCALE, clean=wf.DEJPEG)
        names = [n["inputs"]["model_name"] for _, n in by_type(g, "UpscaleModelLoader")]
        self.assertEqual(sorted(names), sorted([wf.DEJPEG, wf.PHOTO_UPSCALE]))
        _, save = one(g, "SaveImage")
        last = g[save["inputs"]["images"][0]]
        first = g[last["inputs"]["image"][0]]
        self.assertEqual(g[first["inputs"]["upscale_model"][0]]["inputs"]["model_name"],
                         wf.DEJPEG)  # the 1x cleaner first, on the photo itself
        self.assertEqual(source(g, first["inputs"]["image"]), "LoadImage")

    def test_a_4x_photo_model_scaled_to_the_size_asked(self):
        g = wf.upscale("img.png", 2, model=wf.PHOTO_UPSCALE, size=(400, 300))
        self.assertEqual(one(g, "UpscaleModelLoader")[1]["inputs"]["model_name"],
                         "4xNomosWebPhoto_RealPLKSR.safetensors")
        _, scale = one(g, "ImageScale")
        self.assertEqual((scale["inputs"]["width"], scale["inputs"]["height"],
                          scale["inputs"]["upscale_method"]), (400, 300, "lanczos"))
        self.assertEqual(source(g, one(g, "SaveImage")[1]["inputs"]["images"]), "ImageScale")


class ImageToImageTest(unittest.TestCase):
    def test_encodes_the_source_image_and_samples_it_at_the_strength(self):
        g = wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "oil", "blurry", 0.55)
        _, load = one(g, "LoadImage")
        self.assertEqual(load["inputs"]["image"], "canvas.png")
        _, enc = one(g, "VAEEncode")
        self.assertEqual(source(g, enc["inputs"]["pixels"]), "LoadImage")
        _, ks = one(g, "KSampler")
        self.assertEqual(ks["inputs"]["denoise"], 0.55)
        self.assertEqual(source(g, ks["inputs"]["latent_image"]), "VAEEncode")
        self.assertEqual(by_type(g, "EmptyLatentImage"), [])
        self.assertEqual(source(g, one(g, "SaveImage")[1]["inputs"]["images"]), "VAEDecode")

    def test_references_guide_the_model(self):
        g = wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.5,
                              references=[wf.Reference("ref.png", 0.4)])
        _, ks = one(g, "KSampler")
        self.assertEqual(source(g, ks["inputs"]["model"]), "IPAdapterAdvanced")

    def test_without_structure_there_is_no_controlnet(self):
        g = wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.5)
        self.assertEqual(by_type(g, "ControlNetLoader"), [])

    def test_structure_holds_the_edges_of_the_source_image(self):
        g = wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.85,
                              structure=wf.Structure(strength=0.6))
        _, loader = one(g, "ControlNetLoader")
        self.assertEqual(loader["inputs"]["control_net_name"], wf.CONTROLNET_UNION_SDXL)
        _, typed = one(g, "SetUnionControlNetType")
        self.assertEqual(typed["inputs"]["type"], "canny/lineart/anime_lineart/mlsd")
        _, edges = one(g, "Canny")
        self.assertEqual(source(g, edges["inputs"]["image"]), "LoadImage")
        _, apply = one(g, "ControlNetApplyAdvanced")
        self.assertEqual(source(g, apply["inputs"]["control_net"]), "SetUnionControlNetType")
        self.assertEqual(source(g, apply["inputs"]["image"]), "Canny")
        self.assertEqual((apply["inputs"]["strength"], apply["inputs"]["start_percent"],
                          apply["inputs"]["end_percent"]), (0.6, 0.0, wf.Structure().end))
        _, ks = one(g, "KSampler")
        self.assertEqual(ks["inputs"]["positive"], [one(g, "ControlNetApplyAdvanced")[0], 0])
        self.assertEqual(ks["inputs"]["negative"], [one(g, "ControlNetApplyAdvanced")[0], 1])
        self.assertEqual(ks["inputs"]["denoise"], 0.85)

    def test_structure_strength_is_checked(self):
        for value in (0, 1.6):
            with self.assertRaises(ValueError, msg=value):
                wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.5,
                                  structure=wf.Structure(strength=value))

    def test_strength_must_be_a_partial_denoise(self):
        for value in (0, -0.1, 1.2):
            with self.assertRaises(ValueError, msg=value):
                wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", value)


class ProtectTest(unittest.TestCase):
    """People get a light repaint, the rest the full one: a high strength redraws faces as other
    people, a low one barely paints. Two samplers, one image, joined through the people mask."""

    def setUp(self):
        self.g = wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.8,
                                   structure=wf.Structure(strength=0.45),
                                   protect=wf.Protect("people.png", 0.4))

    def test_two_samplers_share_the_canvas_the_prompt_and_the_seed(self):
        samplers = [n["inputs"] for _, n in by_type(self.g, "KSampler")]
        self.assertEqual(sorted(s["denoise"] for s in samplers), [0.4, 0.8])
        for key in ("latent_image", "positive", "negative", "model", "seed"):
            self.assertEqual(samplers[0][key], samplers[1][key], key)

    def test_the_light_repaint_covers_the_people_with_soft_edges(self):
        nid, composite = one(self.g, "ImageCompositeMasked")
        inputs = composite["inputs"]
        denoise = {d: self.g[self.g[inputs[d][0]]["inputs"]["samples"][0]]["inputs"]["denoise"]
                   for d in ("destination", "source")}
        self.assertEqual(denoise, {"destination": 0.8, "source": 0.4})
        self.assertEqual(one(self.g, "LoadImageMask")[1]["inputs"],
                         {"image": "people.png", "channel": "red"})
        self.assertEqual(source(self.g, inputs["mask"]), "ImageToMask")
        self.assertEqual(len(by_type(self.g, "ImageBlur")), 1)  # no hard seam around a person
        self.assertGreater(one(self.g, "GrowMask")[1]["inputs"]["expand"], 0)  # hair and edges too
        self.assertEqual(one(self.g, "SaveImage")[1]["inputs"]["images"], [nid, 0])

    def test_the_light_strength_must_be_below_the_full_one(self):
        for value in (0, 0.8, 0.9):
            with self.assertRaises(ValueError, msg=value):
                wf.image_to_image(wf.Sampler(CKPT, seed=9), "canvas.png", "p", "n", 0.8,
                                  protect=wf.Protect("people.png", value))


class SharpInpaintTest(unittest.TestCase):
    def test_a_small_crop_is_enlarged_with_the_upscale_model_before_repainting(self):
        g = wf.inpaint(wf.Sampler(CKPT, seed=1), "crop.png", "mask.png", "p", "n", denoise=0.4,
                       upscale_to=(1024, 880))
        _, loader = one(g, "UpscaleModelLoader")
        self.assertEqual(loader["inputs"]["model_name"], wf.UPSCALE_MODELS[4])
        scale_id, scale = one(g, "ImageScale")
        self.assertEqual((scale["inputs"]["width"], scale["inputs"]["height"]), (1024, 880))
        self.assertEqual(source(g, scale["inputs"]["image"]), "ImageUpscaleWithModel")
        # the repaint and the composite both work on the enlarged image
        _, comp = one(g, "ImageCompositeMasked")
        self.assertEqual(comp["inputs"]["destination"], [scale_id, 0])
        _, enc = one(g, "INPAINT_VAEEncodeInpaintConditioning")
        self.assertEqual(enc["inputs"]["pixels"], [scale_id, 0])

    def test_without_it_the_crop_is_used_as_uploaded(self):
        g = wf.inpaint(wf.Sampler(CKPT, seed=1), "crop.png", "mask.png", "p", "n", denoise=0.4)
        self.assertEqual(by_type(g, "ImageUpscaleWithModel"), [])


class Sam3Test(unittest.TestCase):
    def test_many_prompts_share_one_model_and_image_with_one_output_each(self):
        g, outputs = wf.sam3_detect_many("img.png", ["person", "face", "person"])
        self.assertEqual(len(by_type(g, "CheckpointLoaderSimple")), 1)
        self.assertEqual(len(by_type(g, "LoadImage")), 1)
        self.assertEqual(len(by_type(g, "SAM3_Detect")), 2)  # each prompt once
        self.assertEqual(list(outputs), ["person", "face"])
        for text, node_ids in outputs.items():
            self.assertEqual(g[node_ids[-1]]["class_type"], "SaveImage")
            encoder = next(nid for nid in node_ids if g[nid]["class_type"] == "CLIPTextEncode")
            self.assertEqual(g[encoder]["inputs"]["text"], f"{text}:8")

    def test_every_instance_is_asked_for_not_only_the_best_one(self):
        # SAM 3 returns one detection per prompt unless the text says "name:N": two people or
        # two hands came back as one
        g = wf.sam3_detect("img.png", text="person")
        self.assertEqual(one(g, "CLIPTextEncode")[1]["inputs"]["text"], "person:8")
        g, outputs = wf.sam3_detect_many("img.png", ["red car, blue car"])
        encoder = next(n for n in outputs["red car, blue car"] if g[n]["class_type"] == "CLIPTextEncode")
        self.assertEqual(g[encoder]["inputs"]["text"], "red car blue car:8")  # a comma splits prompts
        g = wf.sam3_detect("img.png", text="cat", individual_masks=False)
        self.assertEqual(one(g, "CLIPTextEncode")[1]["inputs"]["text"], "cat:8")  # union of them all

    def test_many_prompts_can_give_one_mask_each(self):
        # Landscape needs each area as one mask: 40 masks of every concept took 126 s
        g, outputs = wf.sam3_detect_many("img.png", ["tree", "sky"], individual=False)
        for node in (n for n in g.values() if n["class_type"] == "SAM3_Detect"):
            self.assertFalse(node["inputs"]["individual_masks"])
        g, _ = wf.sam3_detect_many("img.png", ["tree"])
        self.assertTrue(one(g, "SAM3_Detect")[1]["inputs"]["individual_masks"])

    def test_many_prompts_can_ask_for_more_instances(self):
        # Clean up: 8 found only part of the cables of a street (checked on a real image)
        g, outputs = wf.sam3_detect_many("img.png", ["power line"], limit=40)
        encoder = next(n for n in outputs["power line"] if g[n]["class_type"] == "CLIPTextEncode")
        self.assertEqual(g[encoder]["inputs"]["text"], "power line:40")

    def test_mat_fills_each_tile_with_one_model(self):
        g, saves = wf.mat_fill([("t0.png", "m0.png"), ("t1.png", "m1.png")], seed=3)
        model = one(g, "INPAINT_LoadInpaintModel")[1]["inputs"]
        self.assertEqual(model["model_name"], "MAT_Places512_G_fp16.safetensors")
        fills = by_type(g, "INPAINT_InpaintWithModel")
        self.assertEqual(len(fills), 2)
        self.assertEqual({fill["inputs"]["seed"] for _, fill in fills}, {3})
        self.assertEqual([g[s]["class_type"] for s in saves], ["SaveImage", "SaveImage"])
        images = sorted(n["inputs"]["image"] for _, n in by_type(g, "LoadImage"))
        masks = sorted((n["inputs"]["image"], n["inputs"]["channel"])
                       for _, n in by_type(g, "LoadImageMask"))
        self.assertEqual((images, masks), (["t0.png", "t1.png"], [("m0.png", "red"), ("m1.png", "red")]))
        with self.assertRaises(ValueError):
            wf.mat_fill([])

    def test_fill_is_mat_unless_lama_is_chosen(self):
        both = ["MAT_Places512_G_fp16.safetensors", "big-lama.pt"]
        self.assertEqual(wf.FILLS, ("mat", "lama"))
        self.assertEqual(wf.fill_model("mat", both), "MAT_Places512_G_fp16.safetensors")
        self.assertEqual(wf.fill_model("lama", both), "big-lama.pt")
        self.assertEqual(wf.fill_model("mat", []), "MAT_Places512_G_fp16.safetensors")

    def test_lama_chosen_but_not_installed_says_where_it_goes(self):
        with self.assertRaises(ValueError) as caught:
            wf.fill_model("lama", ["MAT_Places512_G_fp16.safetensors"])
        self.assertEqual(str(caught.exception),
                         "LaMa is not installed: put big-lama.pt in ComfyUI's models/inpaint")
        with self.assertRaises(ValueError):
            wf.fill_model("sd", [])

    def test_mat_fill_loads_the_model_it_is_given(self):
        g, _ = wf.mat_fill([("t0.png", "m0.png")], model="big-lama.pt")
        self.assertEqual(one(g, "INPAINT_LoadInpaintModel")[1]["inputs"]["model_name"],
                         "big-lama.pt")

    def test_depth_map_runs_da3_small_and_finds_the_sky(self):
        g, saves = wf.depth_map("photo.png")
        loader = one(g, "LoadDA3Model")[1]["inputs"]
        self.assertEqual(loader, {"model_name": "depth_anything_3_small.safetensors",
                                  "weight_dtype": "fp16"})
        run = one(g, "DA3Inference")[1]["inputs"]
        self.assertEqual((run["mode"], run["resolution"] % 14), ("mono", 0))
        render = one(g, "DA3Render")[1]["inputs"]
        self.assertEqual((render["output"], render["output.normalization"],
                          render["output.apply_sky_clip"]), ("depth", "min_max", False))
        detect = one(g, "SAM3_Detect")[1]["inputs"]
        self.assertFalse(detect["individual_masks"])  # the whole sky in one mask
        sky_text = one(g, "CLIPTextEncode")[1]["inputs"]["text"]
        self.assertTrue(sky_text.startswith("sky:"), sky_text)
        self.assertEqual(sorted(saves), ["depth", "sky"])
        self.assertEqual({g[saves[k]]["class_type"] for k in saves}, {"SaveImage"})
        self.assertEqual({n["inputs"]["image"] for _, n in by_type(g, "LoadImage")}, {"photo.png"})

    def test_face_parse_labels_the_crop(self):
        g = wf.face_parse("face.png")
        node = one(g, "AtelierFaceParse")[1]["inputs"]
        self.assertEqual(g[node["image"][0]]["inputs"]["image"], "face.png")
        self.assertEqual(one(g, "SaveImage")[1]["inputs"]["images"][0],
                         one(g, "AtelierFaceParse")[0])

    def test_harmonize_runs_pct_net_on_the_crop_and_its_mask(self):
        g = wf.harmonize("crop.png", "mask.png")
        node = one(g, "AtelierPCTNet")[1]["inputs"]
        self.assertEqual(g[node["image"][0]]["inputs"]["image"], "crop.png")
        self.assertEqual(g[node["mask"][0]]["inputs"], {"image": "mask.png", "channel": "red"})
        self.assertEqual(one(g, "SaveImage")[1]["inputs"]["images"][0],
                         one(g, "AtelierPCTNet")[0])

    def test_birefnet_mattes_the_image_into_one_mask(self):
        g, save = wf.birefnet("crop.png")
        node = one(g, "AtelierBiRefNet")[1]["inputs"]
        self.assertEqual(node["resolution"], 1024)
        self.assertEqual(node["resolution"] % 32, 0)
        self.assertEqual(one(g, "LoadImage")[1]["inputs"]["image"], "crop.png")
        self.assertEqual(g[save]["class_type"], "SaveImage")
        self.assertEqual(g[g[save]["inputs"]["images"][0]]["class_type"], "MaskToImage")

    def test_many_prompts_need_at_least_one(self):
        with self.assertRaises(ValueError):
            wf.sam3_detect_many("img.png", [])

    def test_text_prompt_segments_with_the_sam31_checkpoint(self):
        g = wf.sam3_detect("img.png", text="cat")
        ckpt = one(g, "CheckpointLoaderSimple")[1]["inputs"]["ckpt_name"]
        self.assertEqual(ckpt, "sam3.1_multiplex_fp16.safetensors")
        text = one(g, "CLIPTextEncode")[1]["inputs"]
        self.assertEqual(text["text"], "cat:8")
        detect = one(g, "SAM3_Detect")[1]["inputs"]
        self.assertEqual((detect["threshold"], detect["refine_iterations"], detect["individual_masks"]),
                         (0.35, 2, True))
        self.assertEqual(source(g, one(g, "SaveImage")[1]["inputs"]["images"]), "MaskToImage")

    def test_a_box_is_a_pixel_rectangle_from_a_primitive_node(self):
        # ComfyUI refuses a literal: SAM3_Detect's bboxes input must come from a node
        g = wf.sam3_detect("img.png", boxes=[(10, 20, 30, 40)], individual_masks=False)
        detect = one(g, "SAM3_Detect")[1]["inputs"]
        self.assertEqual(source(g, detect["bboxes"]), "PrimitiveBoundingBox")
        box = one(g, "PrimitiveBoundingBox")[1]["inputs"]
        self.assertEqual(box, {"x": 10, "y": 20, "width": 30, "height": 40})
        self.assertNotIn("conditioning", detect)
        self.assertFalse(detect["individual_masks"])

    def test_one_box_at_most(self):
        with self.assertRaises(ValueError):
            wf.sam3_detect("img.png", boxes=[(0, 0, 1, 1), (2, 2, 1, 1)])

    def test_points_take_in_and_leave_out_without_a_prompt(self):
        # SAM3_Detect takes JSON pixel points: checked on a real photo (a point on a beanie took
        # it whole, a point on the face left the face out)
        g = wf.sam3_detect("img.png", positive='[{"x": 1, "y": 2}]',
                           negative='[{"x": 3, "y": 4}]', individual_masks=False)
        detect = one(g, "SAM3_Detect")[1]["inputs"]
        self.assertEqual((detect["positive_coords"], detect["negative_coords"]),
                         ('[{"x": 1, "y": 2}]', '[{"x": 3, "y": 4}]'))
        self.assertNotIn("conditioning", detect)
        self.assertNotIn("bboxes", detect)
        g = wf.sam3_detect("img.png", positive='[{"x": 1, "y": 2}]')
        self.assertNotIn("negative_coords", one(g, "SAM3_Detect")[1]["inputs"])

    def test_points_to_leave_out_alone_are_not_a_prompt(self):
        with self.assertRaises(ValueError):
            wf.sam3_detect("img.png", negative='[{"x": 3, "y": 4}]')

    def test_needs_a_prompt_or_a_box(self):
        with self.assertRaises(ValueError):
            wf.sam3_detect("img.png")


class FaceSwapTest(unittest.TestCase):
    def test_every_face_takes_the_reference_face_and_is_restored(self):
        g = wf.face_swap("canvas.png", "reference.png")
        swap = one(g, "ReActorFaceSwap")[1]["inputs"]
        loads = {nid: n["inputs"]["image"] for nid, n in by_type(g, "LoadImage")}
        self.assertEqual(loads[swap["input_image"][0]], "canvas.png")
        self.assertEqual(loads[swap["source_image"][0]], "reference.png")
        self.assertEqual(swap["swap_model"], "inswapper_128.onnx")
        self.assertEqual(swap["input_faces_index"], "0,1,2,3,4,5,6,7")  # every face found
        self.assertEqual(swap["source_faces_index"], "0")
        self.assertEqual((swap["face_restore_model"], swap["codeformer_weight"]),
                         ("codeformer-v0.1.0.pth", 0.5))
        self.assertEqual(source(g, one(g, "SaveImage")[1]["inputs"]["images"]), "ReActorFaceSwap")

    def test_the_new_face_is_boosted_before_it_is_pasted(self):
        # inswapper draws a face at 128 px: on a large face it came out blurred and smooth
        g = wf.face_swap("canvas.png", "reference.png")
        boost_id, boost = one(g, "ReActorFaceBoost")
        self.assertEqual((boost["inputs"]["boost_model"], boost["inputs"]["interpolation"]),
                         ("codeformer-v0.1.0.pth", "Bicubic"))
        self.assertEqual(one(g, "ReActorFaceSwap")[1]["inputs"]["face_boost"], [boost_id, 0])

    def test_hyperswap_draws_at_256_without_the_boost(self):
        # the boost made up for inswapper's 128 px; HyperSwap's face is sharp already
        g = wf.face_swap("canvas.png", "reference.png", model=wf.HYPERSWAP)
        swap = one(g, "ReActorFaceSwap")[1]["inputs"]
        self.assertEqual(swap["swap_model"], "hyperswap_1a_256.onnx")
        self.assertEqual(by_type(g, "ReActorFaceBoost"), [])
        self.assertEqual(swap["face_restore_model"], "codeformer-v0.1.0.pth")  # still asked for

    def test_the_restoration_can_be_turned_off(self):
        g = wf.face_swap("canvas.png", "reference.png", restore=False)
        self.assertEqual(one(g, "ReActorFaceSwap")[1]["inputs"]["face_restore_model"], "none")
        self.assertEqual(by_type(g, "ReActorFaceBoost"), [])


if __name__ == "__main__":
    unittest.main()


class IcLightWorkflowTest(unittest.TestCase):
    def graph(self, **kw):
        args = dict(image="photo.png", prompt="sunset light", position="Right Light",
                    colour="#ff8a3c", width=1024, height=448, seed=7)
        args.update(kw)
        return wf.iclight_relight(**args)

    def test_new_light_relights_the_subject_on_grey_from_its_gradient(self):
        g, saves = self.graph()
        self.assertEqual(one(g, "LoadAndApplyICLightUnet")[1]["inputs"]["model_path"],
                         wf.ICLIGHT_FC)
        self.assertEqual(one(g, "CheckpointLoaderSimple")[1]["inputs"]["ckpt_name"],
                         wf.ICLIGHT_CHECKPOINT)
        self.assertEqual(one(g, "AtelierBiRefNet")[1]["inputs"]["resolution"], 1024)
        grey = one(g, "EmptyImage")[1]["inputs"]
        self.assertEqual((grey["width"], grey["height"], grey["color"]), (1024, 448, 0x7F7F7F))
        light = one(g, "LightSource")[1]["inputs"]
        self.assertEqual((light["light_position"], light["start_color"], light["width"],
                          light["height"]), ("Right Light", "#ff8a3c", 1024, 448))
        cond = one(g, "ICLightConditioning")[1]["inputs"]
        self.assertNotIn("opt_background", cond)
        sampler = one(g, "KSampler")[1]["inputs"]
        self.assertEqual((sampler["seed"], sampler["steps"], sampler["cfg"], sampler["denoise"]),
                         (7, 25, 2.0, 0.9))
        self.assertEqual(g[sampler["latent_image"][0]]["class_type"], "VAEEncode")
        texts = [n["inputs"]["text"] for _, n in by_type(g, "CLIPTextEncode")]
        self.assertIn("sunset light", texts)
        self.assertEqual(sorted(saves), ["matte", "relit"])
        self.assertEqual(g[g[saves["matte"]]["inputs"]["images"][0]]["class_type"], "MaskToImage")

    def test_keep_background_uses_the_photo_s_background_and_starts_from_noise(self):
        g, saves = self.graph(keep_background=True)
        self.assertEqual(one(g, "LoadAndApplyICLightUnet")[1]["inputs"]["model_path"],
                         wf.ICLIGHT_FBC)
        self.assertIn("opt_background", one(g, "ICLightConditioning")[1]["inputs"])
        self.assertEqual(by_type(g, "LightSource"), [])
        sampler = one(g, "KSampler")[1]["inputs"]
        self.assertEqual(sampler["denoise"], 1.0)
        self.assertEqual(g[sampler["latent_image"][0]]["class_type"], "ICLightConditioning")

    def test_a_front_or_back_light_has_no_gradient(self):
        g, _ = self.graph(position=None)
        self.assertEqual(by_type(g, "LightSource"), [])
        self.assertEqual(one(g, "KSampler")[1]["inputs"]["denoise"], 1.0)


class JudgeWorkflowTest(unittest.TestCase):
    def test_the_variants_go_in_one_batch_with_the_original_and_the_region(self):
        g = wf.judge("original.png", ["v1.png", "v2.png", "v3.png"], "mask.png")
        node = one(g, "AtelierJudge")[1]["inputs"]
        self.assertEqual(g[node["original"][0]]["inputs"]["image"], "original.png")
        self.assertEqual(g[node["mask"][0]]["class_type"], "ImageToMask")
        self.assertEqual(len(by_type(g, "ImageBatch")), 2)
        loads = sorted(n["inputs"]["image"] for _, n in by_type(g, "LoadImage"))
        self.assertEqual(loads, ["mask.png", "original.png", "v1.png", "v2.png", "v3.png"])

    def test_one_variant_needs_no_batch_and_none_is_an_error(self):
        g = wf.judge("o.png", ["v.png"], "m.png")
        self.assertEqual(by_type(g, "ImageBatch"), [])
        with self.assertRaises(ValueError):
            wf.judge("o.png", [], "m.png")


class LightTransferWorkflowTest(unittest.TestCase):
    def test_the_relit_light_and_the_photo_s_detail_are_two_saves(self):
        g, saves = wf.light_transfer("photo.png", "relit.png", 17)
        node = g[node_id(g, wf.LIGHT_TRANSFER_NODE)]["inputs"]
        loads = {g[node[key][0]]["inputs"]["image"] for key in ("photo", "relit")}
        self.assertEqual(loads, {"photo.png", "relit.png"})
        self.assertEqual((node["radius"], node["eps"]), (17, wf.LIGHT_TRANSFER_EPS))
        self.assertEqual(sorted(saves), ["detail", "light"])
        self.assertEqual(g[saves["light"]]["inputs"]["images"][1], 0)
        self.assertEqual(g[saves["detail"]]["inputs"]["images"][1], 1)
        self.assertEqual(len(by_type(g, "SaveImage")), 2)
