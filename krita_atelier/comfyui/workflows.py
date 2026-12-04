"""ComfyUI workflow graphs built in code (API format: {node_id: {class_type, inputs}}).

Node names and model files were verified against the Krita AI Diffusion managed server
(`/object_info`). Every graph ends in a SaveImage node.
"""
from dataclasses import dataclass

FOOOCUS_HEAD = "fooocus_inpaint_head.pth"
FOOOCUS_PATCH = "inpaint_v26.fooocus.patch"
IPADAPTER_SDXL = "ip-adapter_sdxl_vit-h.safetensors"
IPADAPTER_FACE_SDXL = "ip-adapter-plus-face_sdxl_vit-h.safetensors"
CLIP_VISION = "clip-vision_vit-h.safetensors"
UPSCALE_MODELS = {2: "OmniSR_X2_DIV2K.safetensors", 4: "OmniSR_X4_DIV2K.safetensors"}
# Phips's 4x model for real photos (OpenModelDB): on a real face, at OmniSR's speed (2 s for a
# 512 px crop), it drew hair strands and skin texture where OmniSR and 4xNomos2 DAT2 (5x slower)
# stayed soft. Used by the Upscale tab when installed; x2 is its 4x scaled down.
PHOTO_UPSCALE = "4xNomosWebPhoto_RealPLKSR.safetensors"
# Phips's 1x JPEG cleaner: on a real JPEG it smoothed the compression blocks of a cheek and kept
# the hair (about 10 s on a 2.6 MP photo); Upscale's "Clean JPEG artifacts first".
DEJPEG = "1xDeJPG_realplksr_otf.safetensors"
SAM3_MODEL = "sam3.1_multiplex_fp16.safetensors"
SAM3_DEFAULT_THRESHOLD = 0.35
CONTROLNET_UNION_SDXL = "xinsir-controlnet-union-sdxl-1.0-promax.safetensors"
DEPTH_MODEL = "depth_anything_v2_vits.pth"  # the small one, installed with Krita AI Diffusion
DEPTH_STRENGTH_RANGE = (0.0, 2.0)  # exclusive minimum

# The KSampler names ComfyUI accepts, offered in the Settings tab (an unknown name in a hand-edited
# settings file falls back to the default instead of failing the job).
SAMPLER_NAMES = ("euler", "euler_ancestral", "dpmpp_2m", "dpmpp_2m_sde", "dpmpp_2s_ancestral",
                 "dpmpp_sde", "dpmpp_3m_sde", "dpm_2", "dpm_2_ancestral", "lms", "heun", "ddpm",
                 "lcm", "uni_pc")
SCHEDULER_NAMES = ("normal", "karras", "exponential", "sgm_uniform", "simple", "ddim_uniform",
                   "beta", "linear_quadratic", "kl_optimal")



@dataclass
class Sampler:
    checkpoint: str
    seed: int
    steps: int = 30
    cfg: float = 5.0
    sampler_name: str = "dpmpp_2m"
    scheduler: str = "karras"


@dataclass
class Reference:
    image: str  # name of an image already uploaded to ComfyUI
    weight: float = 0.6
    face: bool = False  # a cropped face: use the plus-face adapter instead of the generic one
    style: bool = False  # pass on only the look (colours, brushwork), never the content
    mask: str = None  # an uploaded grayscale image: the reference acts only where it is white
    weight_type: str = ""  # an IPAdapterAdvanced weight type ("style transfer", "composition");
    # empty keeps the default chosen by `style`


@dataclass
class DepthGuide:
    """Follow the depth (the 3D layout) of an uploaded photo: Depth Anything V2 reads it and the
    SDXL union ControlNet in its depth mode conditions the prompt on it."""
    image: str  # name of an image already uploaded to ComfyUI
    strength: float = 0.6  # 0 < s <= 2
    end: float = 0.8  # the last steps are free, so the details are not traced
    model: str = CONTROLNET_UNION_SDXL
    depth_model: str = DEPTH_MODEL
    resolution: int = 1024


@dataclass
class Structure:
    """Keep the edges of an image-to-image source: the SDXL union ControlNet in its canny mode
    follows ComfyUI's Canny of the source, so a high denoise restyles without redrawing it."""
    strength: float = 0.65  # how strictly the edges are followed (0 < s <= 1.5)
    end: float = 0.8  # the last steps are free, so the brushwork is not traced
    model: str = CONTROLNET_UNION_SDXL
    low_threshold: float = 0.1  # low enough that dark, smoky areas keep their edges
    high_threshold: float = 0.3


class Graph:
    def __init__(self):
        self.nodes = {}

    def add(self, class_type, **inputs):
        node_id = str(len(self.nodes) + 1)
        self.nodes[node_id] = {"class_type": class_type, "inputs": inputs}
        return node_id

    @staticmethod
    def out(node_id, index=0):
        return [node_id, index]


def _base(g, sampler, positive, negative):
    ckpt = g.add("CheckpointLoaderSimple", ckpt_name=sampler.checkpoint)
    pos = g.add("CLIPTextEncode", clip=g.out(ckpt, 1), text=positive)
    neg = g.add("CLIPTextEncode", clip=g.out(ckpt, 1), text=negative)
    return ckpt, pos, neg


def _with_references(g, model, references):
    if not references:
        return model
    vision = g.add("CLIPVisionLoader", clip_name=CLIP_VISION)
    loaders = {}
    for ref in references:
        file = IPADAPTER_FACE_SDXL if ref.face else IPADAPTER_SDXL
        if file not in loaders:
            loaders[file] = g.add("IPAdapterModelLoader", ipadapter_file=file)
        image = g.add("LoadImage", image=ref.image)
        extra = {}
        if ref.mask:
            extra["attn_mask"] = g.out(g.add("LoadImageMask", image=ref.mask, channel="red"))
        adapted = g.add(
            "IPAdapterAdvanced", model=model, ipadapter=g.out(loaders[file]), image=g.out(image),
            clip_vision=g.out(vision), weight=ref.weight,
            weight_type=ref.weight_type or ("strong style transfer" if ref.style else "linear"),
            combine_embeds="concat", start_at=0.0, end_at=1.0, embeds_scaling="V only", **extra,
        )
        model = g.out(adapted)
    return model


def _ksampler(g, sampler, model, pos, neg, latent, denoise):
    return g.add(
        "KSampler", model=model, positive=pos, negative=neg, latent_image=latent,
        seed=sampler.seed, steps=sampler.steps, cfg=sampler.cfg,
        sampler_name=sampler.sampler_name, scheduler=sampler.scheduler, denoise=denoise,
    )


def text_to_image(sampler, positive, negative, width, height, references=(), prefix="atelier",
                  guides=()):
    """txt2img; `guides` (DepthGuide) condition it on the depth of their photos."""
    _check_guides(guides)
    g = Graph()
    ckpt, pos, neg = _base(g, sampler, positive, negative)
    model = _with_references(g, g.out(ckpt, 0), references)
    latent = g.add("EmptyLatentImage", width=width, height=height, batch_size=1)
    positive, negative = _with_guides(g, guides, g.out(pos), g.out(neg), g.out(ckpt, 2))
    ks = _ksampler(g, sampler, model, positive, negative, g.out(latent), 1.0)
    decoded = g.add("VAEDecode", samples=g.out(ks), vae=g.out(ckpt, 2))
    g.add("SaveImage", images=g.out(decoded), filename_prefix=prefix)
    return g.nodes


def _with_structure(g, structure, pixels, positive, negative, vae):
    loader = g.add("ControlNetLoader", control_net_name=structure.model)
    typed = g.add("SetUnionControlNetType", control_net=g.out(loader),
                  type="canny/lineart/anime_lineart/mlsd")
    edges = g.add("Canny", image=pixels, low_threshold=structure.low_threshold,
                  high_threshold=structure.high_threshold)
    applied = g.add("ControlNetApplyAdvanced", positive=positive, negative=negative,
                    control_net=g.out(typed), image=g.out(edges), strength=structure.strength,
                    start_percent=0.0, end_percent=structure.end, vae=vae)
    return g.out(applied, 0), g.out(applied, 1)


def _check_guides(guides):
    low, high = DEPTH_STRENGTH_RANGE
    for guide in guides:
        if not low < guide.strength <= high:
            raise ValueError(f"depth guide strength must be {low} < s <= {high}, got {guide.strength}")


def _with_guides(g, guides, positive, negative, vae):
    """Chain one depth ControlNet per guide onto the conditioning; none leaves it untouched."""
    for guide in guides:
        image = g.add("LoadImage", image=guide.image)
        depth = g.add("DepthAnythingV2Preprocessor", image=g.out(image), ckpt_name=guide.depth_model,
                      resolution=guide.resolution)
        loader = g.add("ControlNetLoader", control_net_name=guide.model)
        typed = g.add("SetUnionControlNetType", control_net=g.out(loader), type="depth")
        applied = g.add("ControlNetApplyAdvanced", positive=positive, negative=negative,
                        control_net=g.out(typed), image=g.out(depth), strength=guide.strength,
                        start_percent=0.0, end_percent=guide.end, vae=vae)
        positive, negative = g.out(applied, 0), g.out(applied, 1)
    return positive, negative


@dataclass
class Protect:
    """A lighter repaint inside a mask (the people of a photo): a strong repaint redraws faces as
    other people, a light one keeps them; the rest of the image keeps the full repaint."""
    mask: str  # name of an uploaded grayscale image, white where the light repaint goes
    denoise: float = 0.4
    grow: int = 8  # pixels added around the mask, so hair and outlines are covered
    blur: int = 15  # soft edge (ImageBlur radius), so no seam shows around a person


def image_to_image(sampler, image, positive, negative, denoise, references=(), prefix="atelier",
                   structure=None, protect=None, guides=()):
    """Repaint a whole uploaded image: `denoise` (0 < d <= 1) is how far the result may move away
    from it (low keeps the composition, high follows the prompt). A `Structure` keeps the source's
    edges, so a high denoise changes the style without changing what is drawn; `guides`
    (DepthGuide) add the depth of reference photos."""
    _check_guides(guides)
    if not 0 < denoise <= 1:
        raise ValueError(f"image_to_image needs 0 < denoise <= 1, got {denoise}")
    if structure is not None and not 0 < structure.strength <= 1.5:
        raise ValueError(f"structure strength must be 0 < s <= 1.5, got {structure.strength}")
    if protect is not None and not 0 < protect.denoise < denoise:
        raise ValueError(f"the protected repaint must be lighter than {denoise}, "
                         f"got {protect.denoise}")
    g = Graph()
    ckpt, pos, neg = _base(g, sampler, positive, negative)
    model = _with_references(g, g.out(ckpt, 0), references)
    img = g.add("LoadImage", image=image)
    latent = g.add("VAEEncode", pixels=g.out(img), vae=g.out(ckpt, 2))
    positive, negative = g.out(pos), g.out(neg)
    if structure is not None:
        positive, negative = _with_structure(g, structure, g.out(img), positive, negative,
                                             g.out(ckpt, 2))
    positive, negative = _with_guides(g, guides, positive, negative, g.out(ckpt, 2))
    ks = _ksampler(g, sampler, model, positive, negative, g.out(latent), denoise)
    decoded = g.add("VAEDecode", samples=g.out(ks), vae=g.out(ckpt, 2))
    if protect is not None:
        light = _ksampler(g, sampler, model, positive, negative, g.out(latent), protect.denoise)
        light_decoded = g.add("VAEDecode", samples=g.out(light), vae=g.out(ckpt, 2))
        decoded = g.add("ImageCompositeMasked", destination=g.out(decoded),
                        source=g.out(light_decoded), x=0, y=0, resize_source=False,
                        mask=_soft_mask(g, protect))
    g.add("SaveImage", images=g.out(decoded), filename_prefix=prefix)
    return g.nodes


def _soft_mask(g, protect):
    mask = g.add("LoadImageMask", image=protect.mask, channel="red")
    grown = g.add("GrowMask", mask=g.out(mask), expand=protect.grow, tapered_corners=True)
    blurred = g.add("ImageBlur", image=g.out(g.add("MaskToImage", mask=g.out(grown))),
                    blur_radius=protect.blur, sigma=protect.blur / 3)
    return g.out(g.add("ImageToMask", image=g.out(blurred), channel="red"))


def _fooocus_inpaint(g, sampler, ckpt, pos, neg, pixels, mask, denoise, references):
    patch = g.add("INPAINT_LoadFooocusInpaint", head=FOOOCUS_HEAD, patch=FOOOCUS_PATCH)
    enc = g.add("INPAINT_VAEEncodeInpaintConditioning", positive=g.out(pos), negative=g.out(neg),
                vae=g.out(ckpt, 2), pixels=pixels, mask=mask)
    model = _with_references(g, g.out(ckpt, 0), references)
    patched = g.add("INPAINT_ApplyFooocusInpaint", model=model, patch=g.out(patch), latent=g.out(enc, 2))
    # No DifferentialDiffusion: on a real photo (A/B, 2026-11-22) it changed more inside a soft
    # mask at denoise 0.55 (a logo's letters, a straw) and showed no better edge: the crop is
    # already composited back through the soft mask.
    ks = _ksampler(g, sampler, g.out(patched), g.out(enc, 0), g.out(enc, 1), g.out(enc, 3), denoise)
    return g.add("VAEDecode", samples=g.out(ks), vae=g.out(ckpt, 2))


MAT_MODEL = "MAT_Places512_G_fp16.safetensors"  # comfyui-inpaint-nodes, installed with Krita AI
LAMA_MODEL = "big-lama.pt"  # advimman/lama (Apache-2.0), downloaded into models/inpaint


FILLS = ("mat", "lama")  # Clean up's Fill with menu, MAT first: it did better on thin cables


def fill_model(choice, installed):
    """The file of Clean up's fill model `choice` ("mat" or "lama"). Measured on real crops
    (2026-11-28) neither wins: MAT is closer on thin cables, LaMa on pole-sized holes, so the
    user picks. LaMa chosen but not in `installed` (the server's list) is an error, never a
    silent switch to MAT."""
    if choice == "mat":
        return MAT_MODEL
    if choice != "lama":
        raise ValueError(f"unknown fill model: {choice!r}")
    if LAMA_MODEL not in (installed or ()):
        raise ValueError(f"LaMa is not installed: put {LAMA_MODEL} in ComfyUI's models/inpaint")
    return LAMA_MODEL


def mat_fill(tiles, seed=0, prefix="atelier_cleanup", model=MAT_MODEL):
    """Fill the masked part of each (image, mask) tile with an inpaint model (MAT or LaMa), which
    needs no prompt (Clean up: it removed poles, lamps and cables where Klein drew grey beams).
    The model loads once; returns (graph, the SaveImage node id of each tile, in order). MAT
    works on a 512 square: tiles of that size keep the fill sharp."""
    tiles = list(tiles)
    if not tiles:
        raise ValueError("mat_fill needs at least one tile")
    g = Graph()
    model = g.add("INPAINT_LoadInpaintModel", model_name=model)
    saves = []
    for index, (image, mask) in enumerate(tiles):
        img = g.add("LoadImage", image=image)
        msk = g.add("LoadImageMask", image=mask, channel="red")
        filled = g.add("INPAINT_InpaintWithModel", inpaint_model=g.out(model), image=g.out(img),
                       mask=g.out(msk), seed=int(seed))
        saves.append(g.add("SaveImage", images=g.out(filled), filename_prefix=f"{prefix}_{index}"))
    return g.nodes, saves


def inpaint(sampler, image, mask, positive, negative, denoise=1.0, references=(), prefix="atelier",
            upscale_to=None):
    """Fooocus inpaint inside `mask`. denoise=1.0 replaces the content (remove/fill);
    lower values refine what is there (blend an inserted object). With `upscale_to` (width,
    height) the uploaded image is a small crop enlarged here with the 4x upscale model: a plain
    enlargement is blurry, and a low denoise would keep that blur."""
    g = Graph()
    ckpt, pos, neg = _base(g, sampler, positive, negative)
    img = g.add("LoadImage", image=image)
    msk = g.add("LoadImageMask", image=mask, channel="red")
    if upscale_to is not None:
        model = g.add("UpscaleModelLoader", model_name=UPSCALE_MODELS[4])
        sharp = g.add("ImageUpscaleWithModel", upscale_model=g.out(model), image=g.out(img))
        img = g.add("ImageScale", image=g.out(sharp), upscale_method="lanczos",
                    width=int(upscale_to[0]), height=int(upscale_to[1]), crop="disabled")
    pixels = g.out(img)
    if denoise >= 1.0:
        pixels = g.out(g.add("INPAINT_MaskedFill", image=pixels, mask=g.out(msk), fill="navier-stokes", falloff=0))
    decoded = _fooocus_inpaint(g, sampler, ckpt, pos, neg, pixels, g.out(msk), denoise, references)
    comp = g.add("ImageCompositeMasked", destination=g.out(img), source=g.out(decoded),
                 x=0, y=0, resize_source=False, mask=g.out(msk))
    g.add("SaveImage", images=g.out(comp), filename_prefix=prefix)
    return g.nodes


def outpaint(sampler, image, positive, negative, left=0, top=0, right=0, bottom=0,
             feathering=48, references=(), prefix="atelier"):
    if not any((left, top, right, bottom)):
        raise ValueError("outpaint needs at least one side to expand")
    g = Graph()
    ckpt, pos, neg = _base(g, sampler, positive, negative)
    img = g.add("LoadImage", image=image)
    pad = g.add("ImagePadForOutpaint", image=g.out(img), left=left, top=top, right=right,
                bottom=bottom, feathering=feathering)
    filled = g.add("INPAINT_MaskedFill", image=g.out(pad, 0), mask=g.out(pad, 1), fill="navier-stokes", falloff=0)
    decoded = _fooocus_inpaint(g, sampler, ckpt, pos, neg, g.out(filled), g.out(pad, 1), 1.0, references)
    comp = g.add("ImageCompositeMasked", destination=g.out(pad, 0), source=g.out(decoded),
                 x=0, y=0, resize_source=False, mask=g.out(pad, 1))
    g.add("SaveImage", images=g.out(comp), filename_prefix=prefix)
    return g.nodes


KLEIN_UNET = "flux-2-klein-4b-Q4_K_M.gguf"  # ComfyUI/models/diffusion_models (ComfyUI-GGUF)
KLEIN_TEXT_ENCODER = "qwen_3_4b_fp4_flux2.safetensors"  # ComfyUI/models/text_encoders
KLEIN_VAE = "flux2-vae.safetensors"  # ComfyUI/models/vae
KLEIN_FILES = {"UnetLoaderGGUF": ("unet_name", KLEIN_UNET),
               "CLIPLoader": ("clip_name", KLEIN_TEXT_ENCODER),
               "VAELoader": ("vae_name", KLEIN_VAE)}


# fal's object-remove LoRA (Apache-2.0, ComfyUI-converted file, renamed): removes what a red box
# frames, prompt klein_text.REMOVE_HIGHLIGHTED, strength 1.1 as its card says. On a real photo it
# filled the mark with the background where the grey patch made Klein draw a new stick.
REMOVE_LORA = "flux-2-klein-4B-object-remove.safetensors"
REMOVE_LORA_STRENGTH = 1.1


@dataclass
class Klein:
    """FLUX.2 Klein 4B, the distilled model: a few steps at CFG 1."""
    seed: int
    steps: int = 4
    cfg: float = 1.0
    sampler_name: str = "euler"
    unet: str = KLEIN_UNET
    text_encoder: str = KLEIN_TEXT_ENCODER
    vae: str = KLEIN_VAE
    loras: tuple = ()  # ((file name in models/loras, strength), ...), applied in order


def klein_edit(model, instruction, width, height, images, prefix="atelier_edit"):
    """Edit with FLUX.2 Klein: `images` are uploaded names, the picture to edit first and then
    the references; each is scaled to about one megapixel, encoded and chained as a reference
    latent on both conditionings. Without images it is text to image. The result is
    width x height (multiples of 16)."""
    if width % 16 or height % 16:
        raise ValueError(f"klein_edit needs a size in multiples of 16, got {width}x{height}")
    g = Graph()
    unet = g.add("UnetLoaderGGUF", unet_name=model.unet)
    clip = g.add("CLIPLoader", clip_name=model.text_encoder, type="flux2", device="default")
    vae = g.add("VAELoader", vae_name=model.vae)
    positive = g.out(g.add("CLIPTextEncode", clip=g.out(clip), text=instruction))
    negative = g.out(g.add("CLIPTextEncode", clip=g.out(clip), text=""))
    for image in images:
        loaded = g.add("LoadImage", image=image)
        scaled = g.add("ImageScaleToTotalPixels", image=g.out(loaded), upscale_method="lanczos",
                       megapixels=1.0, resolution_steps=1)
        latent = g.out(g.add("VAEEncode", pixels=g.out(scaled), vae=g.out(vae)))
        positive = g.out(g.add("ReferenceLatent", conditioning=positive, latent=latent))
        negative = g.out(g.add("ReferenceLatent", conditioning=negative, latent=latent))
    patched = g.out(unet)
    for name, strength in model.loras:
        patched = g.out(g.add("LoraLoaderModelOnly", model=patched, lora_name=name,
                              strength_model=float(strength)))
    guider = g.add("CFGGuider", model=patched, positive=positive, negative=negative,
                   cfg=model.cfg)
    noise = g.add("RandomNoise", noise_seed=model.seed)
    sampler = g.add("KSamplerSelect", sampler_name=model.sampler_name)
    sigmas = g.add("Flux2Scheduler", steps=model.steps, width=width, height=height)
    empty = g.add("EmptyFlux2LatentImage", width=width, height=height, batch_size=1)
    sampled = g.add("SamplerCustomAdvanced", noise=g.out(noise), guider=g.out(guider),
                    sampler=g.out(sampler), sigmas=g.out(sigmas), latent_image=g.out(empty))
    decoded = g.add("VAEDecode", samples=g.out(sampled), vae=g.out(vae))
    g.add("SaveImage", images=g.out(decoded), filename_prefix=prefix)
    return g.nodes


GEOCALIB_NODE = "AtelierGeoCalib"  # comfyui_nodes/atelier_geocalib: GeoCalib (CC BY 4.0 weights)


def geocalib(image):
    """The camera's roll, pitch and focal length of the uploaded `image` (Krita Atelier's own
    node, comfyui_nodes/atelier_geocalib); read with the client's `run_text`."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    g.add(GEOCALIB_NODE, image=g.out(img))
    return g.nodes


def upscale(image, factor, prefix="atelier", model=None, size=None, clean=None):
    """Upscale with the factor's OmniSR model, or with `model` (a 4x one), then lanczos to `size`
    (width, height) when given (a 4x model asked for x2); `clean` is a 1x model run on the photo
    first (DEJPEG)."""
    if factor not in UPSCALE_MODELS:
        raise ValueError(f"unsupported upscale factor {factor}; use one of {sorted(UPSCALE_MODELS)}")
    g = Graph()
    img = g.add("LoadImage", image=image)
    if clean:
        cleaner = g.add("UpscaleModelLoader", model_name=clean)
        img = g.add("ImageUpscaleWithModel", upscale_model=g.out(cleaner), image=g.out(img))
    loader = g.add("UpscaleModelLoader", model_name=model or UPSCALE_MODELS[factor])
    up = g.add("ImageUpscaleWithModel", upscale_model=g.out(loader), image=g.out(img))
    if size is not None:
        up = g.add("ImageScale", image=g.out(up), upscale_method="lanczos", width=int(size[0]),
                   height=int(size[1]), crop="disabled")
    g.add("SaveImage", images=g.out(up), filename_prefix=prefix)
    return g.nodes


def restore_1x(image, model, prefix="atelier"):
    """A 1x model (denoise, JPEG artifacts) over the uploaded image, at its size."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    loader = g.add("UpscaleModelLoader", model_name=model)
    out = g.add("ImageUpscaleWithModel", upscale_model=g.out(loader), image=g.out(img))
    g.add("SaveImage", images=g.out(out), filename_prefix=prefix)
    return g.nodes


FACE_SWAP_MODEL = "inswapper_128.onnx"  # ReActor's swap model (ComfyUI/models/insightface)
# FaceFusion's HyperSwap (ComfyUI/models/hyperswap), used when ReActor lists it: on a real photo
# it drew the new face sharp at 256 px, kept the gaze and the expression and looked more like the
# reference, in 3 s; inswapper came out blurred, or smooth and younger once restored.
HYPERSWAP = "hyperswap_1a_256.onnx"
FACE_RESTORE_MODEL = "codeformer-v0.1.0.pth"  # ComfyUI/models/facerestore_models
EVERY_FACE = ",".join(str(i) for i in range(8))


def face_swap(image, reference, restore=True, prefix="atelier_face_swap", model=None):
    """ReActor: every face found in `image` takes the first face of `reference` (both uploaded
    images), restored with CodeFormer unless `restore` is False (a sharper, less smooth face).
    With inswapper (`model` None) restored faces are also boosted before they are pasted: it
    draws a face at 128 px, which came out blurred on a large face; HyperSwap draws at 256."""
    model = model or FACE_SWAP_MODEL
    g = Graph()
    target = g.add("LoadImage", image=image)
    source = g.add("LoadImage", image=reference)
    extra = {}
    if restore and model == FACE_SWAP_MODEL:
        extra["face_boost"] = g.out(g.add(
            "ReActorFaceBoost", enabled=True, boost_model=FACE_RESTORE_MODEL, interpolation="Bicubic",
            visibility=1.0, codeformer_weight=0.5, restore_with_main_after=False))
    swapped = g.add("ReActorFaceSwap", enabled=True, input_image=g.out(target), **extra,
                    source_image=g.out(source), swap_model=model,
                    facedetection="retinaface_resnet50",
                    face_restore_model=FACE_RESTORE_MODEL if restore else "none",
                    face_restore_visibility=1.0, codeformer_weight=0.5, detect_gender_input="no",
                    detect_gender_source="no", input_faces_index=EVERY_FACE,
                    source_faces_index="0", console_log_level=0)
    g.add("SaveImage", images=g.out(swapped), filename_prefix=prefix)
    return g.nodes


SAM3_MAX_DETECTIONS = 8


def sam3_prompt(text, limit=SAM3_MAX_DETECTIONS):
    """SAM 3 text for up to `limit` instances: the node returns ONE detection per prompt unless
    the text ends in ":N", and a comma would split it into several prompts."""
    return f"{' '.join(text.replace(',', ' ').split())}:{limit}"


def sam3_detect(image, text=None, boxes=(), threshold=SAM3_DEFAULT_THRESHOLD, refine_iterations=2,
                individual_masks=True, prefix="atelier_segment", checkpoint=SAM3_MODEL,
                positive=None, negative=None):
    """Segment what `text` describes (open vocabulary), what is inside `boxes` or what the
    `positive` points touch (leaving out what the `negative` ones do), with SAM 3.1.

    `boxes` holds at most one (x, y, width, height) rectangle in the image's pixels; the points are
    JSON pixel coordinates ([{"x": .., "y": ..}], workbench.mask_points.coords). The graph saves one
    image per mask, so each detected object comes back as a grayscale PNG."""
    if not text and not boxes and not positive:
        raise ValueError("sam3_detect needs a text prompt, a box or a point to take in")
    if len(boxes) > 1:
        raise ValueError("sam3_detect takes one box (a PrimitiveBoundingBox node)")
    g = Graph()
    ckpt = g.add("CheckpointLoaderSimple", ckpt_name=checkpoint)
    img = g.add("LoadImage", image=image)
    inputs = {"model": g.out(ckpt, 0), "image": g.out(img), "threshold": threshold,
              "refine_iterations": refine_iterations, "individual_masks": individual_masks}
    if text:
        inputs["conditioning"] = g.out(g.add("CLIPTextEncode", clip=g.out(ckpt, 1),
                                             text=sam3_prompt(text)))
    if boxes:  # SAM3_Detect refuses a literal box: it must come from a node
        (x, y, width, height), = boxes
        inputs["bboxes"] = g.out(g.add("PrimitiveBoundingBox", x=int(x), y=int(y),
                                       width=int(width), height=int(height)))
    if positive:
        inputs["positive_coords"] = positive
    if negative:
        inputs["negative_coords"] = negative
    detected = g.add("SAM3_Detect", **inputs)
    masks = g.add("MaskToImage", mask=g.out(detected, 0))
    g.add("SaveImage", images=g.out(masks), filename_prefix=prefix)
    return g.nodes


DEPTH3_MODEL = "depth_anything_3_small.safetensors"  # Apache-2.0, ComfyUI core nodes
DEPTH3_RESOLUTION = 504  # DA3's default (a multiple of 14): 2 s on a 4310 px photo, upsampled back


def depth_map(image, prefix="atelier_depth", resolution=DEPTH3_RESOLUTION, checkpoint=SAM3_MODEL):
    """One graph: DA3-Small's depth of `image` (min-max grey, near is bright) and SAM 3.1's sky
    in one mask, which the depth map lacks (DA3-Small has no sky head). Returns (graph,
    {"depth": SaveImage id, "sky": SaveImage id})."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    model = g.add("LoadDA3Model", model_name=DEPTH3_MODEL, weight_dtype="fp16")
    geometry = g.add("DA3Inference", da3_model=g.out(model), image=g.out(img),
                     resolution=int(resolution), resize_method="upper_bound_resize", mode="mono")
    render = g.add("DA3Render", da3_geometry=g.out(geometry), output="depth",
                   **{"output.normalization": "min_max", "output.apply_sky_clip": False})
    saves = {"depth": g.add("SaveImage", images=g.out(render), filename_prefix=f"{prefix}_depth")}
    ckpt = g.add("CheckpointLoaderSimple", ckpt_name=checkpoint)
    encoded = g.add("CLIPTextEncode", clip=g.out(ckpt, 1), text=sam3_prompt("sky"))
    detected = g.add("SAM3_Detect", model=g.out(ckpt, 0), image=g.out(img),
                     conditioning=g.out(encoded), threshold=SAM3_DEFAULT_THRESHOLD,
                     refine_iterations=2, individual_masks=False)
    sky = g.add("MaskToImage", mask=g.out(detected, 0))
    saves["sky"] = g.add("SaveImage", images=g.out(sky), filename_prefix=f"{prefix}_sky")
    return g.nodes, saves


FACE_PARSE_NODE = "AtelierFaceParse"  # comfyui_nodes/atelier_faceparse: BiSeNet (code MIT)


def face_parse(image, prefix="atelier_face_parse"):
    """A face crop's class map (Krita Atelier's face parsing node): each pixel's grey value is its
    CelebAMask-HQ class (workbench.face_parts.PARSER_CLASSES)."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    out = g.add(FACE_PARSE_NODE, image=g.out(img))
    g.add("SaveImage", images=g.out(out), filename_prefix=prefix)
    return g.nodes


HARMONIZE_NODE = "AtelierPCTNet"  # comfyui_nodes/atelier_pctnet: PCT-Net CNN (MPL-2.0)


def harmonize(image, mask, prefix="atelier_harmonize"):
    """The pasted object (`mask`, white) of the uploaded `image` takes the light and colour of
    the rest of the picture (PCT-Net, Krita Atelier's node); the result has the image's size."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    msk = g.add("LoadImageMask", image=mask, channel="red")
    out = g.add(HARMONIZE_NODE, image=g.out(img), mask=g.out(msk))
    g.add("SaveImage", images=g.out(out), filename_prefix=prefix)
    return g.nodes


BIREFNET_NODE = "AtelierBiRefNet"  # comfyui_nodes/atelier_birefnet, BiRefNet_HR-matting (MIT)
BIREFNET_RESOLUTION = 1024  # a multiple of 32; 2048 is the model's training size


def birefnet(image, resolution=BIREFNET_RESOLUTION, prefix="atelier_matte"):
    """BiRefNet's matte of `image` (the salient object's alpha) saved as one grey PNG. Returns
    (graph, the SaveImage id)."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    matte = g.add(BIREFNET_NODE, image=g.out(img), resolution=int(resolution))
    grey = g.add("MaskToImage", mask=g.out(matte))
    return g.nodes, g.add("SaveImage", images=g.out(grey), filename_prefix=prefix)


def sam3_detect_many(image, texts, threshold=SAM3_DEFAULT_THRESHOLD, refine_iterations=2,
                     prefix="atelier_detect", checkpoint=SAM3_MODEL, limit=SAM3_MAX_DETECTIONS,
                     individual=True):
    """One graph that segments every prompt in `texts` (each once) with one SAM 3.1 model and one
    image, so the model loads once; each prompt asks for up to `limit` instances. Returns (graph, {text: [its node ids, SaveImage last]}): run it
    with `run_nodes` to get each prompt's masks, one PNG per detected instance (one PNG with
    them all when not `individual`)."""
    texts = list(dict.fromkeys(text for text in texts if text))
    if not texts:
        raise ValueError("sam3_detect_many needs at least one prompt")
    g = Graph()
    ckpt = g.add("CheckpointLoaderSimple", ckpt_name=checkpoint)
    img = g.add("LoadImage", image=image)
    outputs = {}
    for index, text in enumerate(texts):
        encoded = g.add("CLIPTextEncode", clip=g.out(ckpt, 1), text=sam3_prompt(text, limit))
        detected = g.add("SAM3_Detect", model=g.out(ckpt, 0), image=g.out(img),
                         conditioning=g.out(encoded), threshold=threshold,
                         refine_iterations=refine_iterations, individual_masks=individual)
        masks = g.add("MaskToImage", mask=g.out(detected, 0))
        saved = g.add("SaveImage", images=g.out(masks), filename_prefix=f"{prefix}_{index}")
        outputs[text] = [encoded, detected, masks, saved]
    return g.nodes, outputs


ICLIGHT_NODE = "LoadAndApplyICLightUnet"  # kijai/ComfyUI-IC-Light (Apache-2.0)
ICLIGHT_FC = "iclight_sd15_fc.safetensors"  # lllyasviel/ic-light, models/diffusion_models
ICLIGHT_FBC = "iclight_sd15_fbc.safetensors"
ICLIGHT_CHECKPOINT = "Realistic_Vision_V5.1_fp16-no-ema.safetensors"  # SD 1.5, models/checkpoints
ICLIGHT_FILES = (("LoadAndApplyICLightUnet", "model_path", ICLIGHT_FC),
                 ("LoadAndApplyICLightUnet", "model_path", ICLIGHT_FBC),
                 ("CheckpointLoaderSimple", "ckpt_name", ICLIGHT_CHECKPOINT))
ICLIGHT_NEGATIVE = "lowres, bad anatomy, bad hands, cropped, worst quality, blurry, deformed"
ICLIGHT_GREY = 0x7F7F7F  # the foreground model's background


def iclight_relight(image, prompt, position, colour, width, height, seed, keep_background=False,
                    steps=25, cfg=2.0, prefix="atelier_iclight", checkpoint=ICLIGHT_CHECKPOINT):
    """IC-Light (SD 1.5) relights the subject of `image` (already `width` x `height`, multiples of
    64), found by BiRefNet and set on grey. New light (fc): the light's gradient from `position`
    (an IC-Light LightSource value, None for none) in `colour` ("#rrggbb") is the start and the
    background is invented to match; keep_background (fbc): the photo's own background conditions
    the light. Returns (graph, {"relit": SaveImage id, "matte": SaveImage id})."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    matte = g.add(BIREFNET_NODE, image=g.out(img), resolution=BIREFNET_RESOLUTION)
    grey = g.add("EmptyImage", width=int(width), height=int(height), batch_size=1,
                 color=ICLIGHT_GREY)
    subject = g.add("ImageCompositeMasked", destination=g.out(grey), source=g.out(img), x=0, y=0,
                    resize_source=False, mask=g.out(matte))
    ckpt = g.add("CheckpointLoaderSimple", ckpt_name=checkpoint)
    model = g.add(ICLIGHT_NODE, model=g.out(ckpt),
                  model_path=ICLIGHT_FBC if keep_background else ICLIGHT_FC)
    pos = g.add("CLIPTextEncode", clip=g.out(ckpt, 1), text=prompt)
    neg = g.add("CLIPTextEncode", clip=g.out(ckpt, 1), text=ICLIGHT_NEGATIVE)
    foreground = g.add("VAEEncode", pixels=g.out(subject), vae=g.out(ckpt, 2))
    inputs = dict(positive=g.out(pos), negative=g.out(neg), vae=g.out(ckpt, 2),
                  foreground=g.out(foreground), multiplier=0.18215)
    if keep_background:
        inputs["opt_background"] = g.out(g.add("VAEEncode", pixels=g.out(img), vae=g.out(ckpt, 2)))
    cond = g.add("ICLightConditioning", **inputs)
    if position is not None and not keep_background:
        light = g.add("LightSource", light_position=position, multiplier=1.0, start_color=colour,
                      end_color="#000000", width=int(width), height=int(height))
        latent, denoise = g.out(g.add("VAEEncode", pixels=g.out(light), vae=g.out(ckpt, 2))), 0.9
    else:
        latent, denoise = g.out(cond, 2), 1.0
    sampled = g.add("KSampler", model=g.out(model), seed=int(seed), steps=int(steps), cfg=float(cfg),
                    sampler_name="dpmpp_2m", scheduler="karras", positive=g.out(cond, 0),
                    negative=g.out(cond, 1), latent_image=latent, denoise=denoise)
    decoded = g.add("VAEDecode", samples=g.out(sampled), vae=g.out(ckpt, 2))
    saves = {"relit": g.add("SaveImage", images=g.out(decoded), filename_prefix=prefix)}
    grey_matte = g.add("MaskToImage", mask=g.out(matte))
    saves["matte"] = g.add("SaveImage", images=g.out(grey_matte), filename_prefix=prefix + "_matte")
    return g.nodes, saves


REPROJECT_NODE = "AtelierReproject"  # comfyui_nodes/atelier_reproject (torch only)
CAMERA_DEPTH_RESOLUTION = 1008  # DA3 at twice its default: sharper edges between near and far


def camera_move(image, yaw=0.0, pitch=0.0, dolly=0.0, truck_x=0.0, truck_y=0.0, fov=50.0,
                prefix="atelier_camera", resolution=CAMERA_DEPTH_RESOLUTION, fill_model=MAT_MODEL,
                seed=0):
    """One graph: DA3-Small's depth of `image`, the plugin's reprojection node sees the photo
    from the moved camera, and an inpaint model (MAT or LaMa) fills what it uncovered, which
    FLUX.2 Klein would otherwise keep as black. Returns (graph, {"moved": SaveImage id,
    "holes": SaveImage id of the uncovered areas, white, "filled": SaveImage id})."""
    g = Graph()
    img = g.add("LoadImage", image=image)
    model = g.add("LoadDA3Model", model_name=DEPTH3_MODEL, weight_dtype="fp16")
    geometry = g.add("DA3Inference", da3_model=g.out(model), image=g.out(img),
                     resolution=int(resolution), resize_method="upper_bound_resize", mode="mono")
    depth = g.add("DA3Render", da3_geometry=g.out(geometry), output="depth",
                  **{"output.normalization": "min_max", "output.apply_sky_clip": False})
    moved = g.add(REPROJECT_NODE, image=g.out(img), depth=g.out(depth), yaw=float(yaw),
                  pitch=float(pitch), dolly=float(dolly), truck_x=float(truck_x),
                  truck_y=float(truck_y), fov=float(fov))
    saves = {"moved": g.add("SaveImage", images=g.out(moved, 0), filename_prefix=prefix)}
    holes = g.add("MaskToImage", mask=g.out(moved, 1))
    saves["holes"] = g.add("SaveImage", images=g.out(holes), filename_prefix=prefix + "_holes")
    model = g.add("INPAINT_LoadInpaintModel", model_name=fill_model)
    filled = g.add("INPAINT_InpaintWithModel", inpaint_model=g.out(model), image=g.out(moved, 0),
                   mask=g.out(moved, 1), seed=int(seed))
    saves["filled"] = g.add("SaveImage", images=g.out(filled), filename_prefix=prefix + "_fill")
    return g.nodes, saves


LIGHT_TRANSFER_NODE = "AtelierLightTransfer"  # comfyui_nodes/atelier_lighttransfer (torch only)
LIGHT_TRANSFER_EPS = 0.004  # edges weaker than about 0.06 on 0..1 are smoothed over


def light_transfer(photo, relit, radius, eps=LIGHT_TRANSFER_EPS, prefix="atelier_light"):
    """One graph: the plugin's light transfer node splits the uploaded relit picture's light and
    the uploaded photo's detail along the photo's edges. Returns (graph, {"light": SaveImage id,
    "detail": SaveImage id}); the detail is around mid grey, for Krita's Grain merge."""
    g = Graph()
    split = g.add(LIGHT_TRANSFER_NODE, photo=g.out(g.add("LoadImage", image=photo)),
                  relit=g.out(g.add("LoadImage", image=relit)), radius=int(radius),
                  eps=float(eps))
    saves = {"light": g.add("SaveImage", images=g.out(split, 0), filename_prefix=prefix),
             "detail": g.add("SaveImage", images=g.out(split, 1),
                             filename_prefix=prefix + "_detail")}
    return g.nodes, saves


JUDGE_NODE = "AtelierJudge"  # comfyui_nodes/atelier_judge (torch; InsightFace for identity)


def judge(original, variants, mask):
    """One graph: the quality judge's measures of each uploaded variant against the uploaded
    original inside the uploaded grey region `mask`; the node shows them as JSON under
    "measures"."""
    if not variants:
        raise ValueError("the judge needs at least one variant")
    g = Graph()
    base = g.add("LoadImage", image=original)
    batch = g.out(g.add("LoadImage", image=variants[0]))
    for name in variants[1:]:
        batch = g.out(g.add("ImageBatch", image1=batch, image2=g.out(g.add("LoadImage", image=name))))
    region = g.add("ImageToMask", image=g.out(g.add("LoadImage", image=mask)), channel="red")
    g.add(JUDGE_NODE, original=g.out(base), candidates=batch, mask=g.out(region))
    return g.nodes
