"""Back to photo: the canvas (all of it, or the selected zone) repainted as one real camera
photograph, so what was added, drawn or changed belongs to the photo again.

SDXL repaints the canvas image-to-image at a denoise from the strength (plan.photo_denoise), with
a photo prompt (prompting.photo_text) and, when the SDXL union ControlNet is installed, the canvas
edges kept (`fidelity`). FLUX.2 Klein edits the canvas with klein_text.photo_instruction; it has no
denoise, so the strength is the result layer's opacity. Either way the result is a new "Back to
photo" layer, limited to `zone` (a document-sized grayscale QImage) by a transparency mask.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from ..prompting import klein_text
from ..prompting.enhancer import EnhancedPrompt
from ..prompting.photo_text import photo_prompt
from ..workbench import nodes
from . import _krita, jobs, plan, progress
from .technique_mix import _visible_canvas

OPERATION = "back_to_photo"
LAYER = "Back to photo"
ZONE_MASK = "Back to photo area"
STAGES = ("upload", "generate", "layers")


def _check_zone(doc, zone):
    if zone is not None and (zone.width(), zone.height()) != (doc.width(), doc.height()):
        raise ValueError(f"zone must be {doc.width()}x{doc.height()}, "
                         f"got {zone.width()}x{zone.height()}")


def _limited(doc, layer, zone):
    if zone is not None:
        nodes.add_transparency_mask(doc, layer, ZONE_MASK, zone)
        doc.refreshProjection()


def to_photo(doc, strength=plan.DEFAULT_PHOTO_STRENGTH, zone=None, description="", fidelity=None,
             seed=None, engine=None, settings=None, on_progress=None):
    """SDXL: the canvas repainted as a photo on a new top layer (jobs.OperationResult)."""
    denoise = plan.photo_denoise(strength)
    _check_zone(doc, zone)
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    gen_w, gen_h = plan.generation_size(width, height)
    canvas = _visible_canvas(doc)
    stages.start("upload")
    with _krita.scratch() as folder:
        name = _krita.upload(engine, _krita.scaled(canvas, gen_w, gen_h), folder, OPERATION,
                             "canvas")
    positive, negative = photo_prompt(description)
    graph = wf.image_to_image(settings.sampler(seed), name, positive, negative, denoise,
                              prefix="atelier_photo",
                              structure=wf.Structure(strength=fidelity) if fidelity else None)
    image = _krita.run_image(engine, graph, settings, width, height,
                             progress=stages.start("generate"))
    stages.start("layers")
    layer = _krita.add_top_layer(doc, LAYER, image)
    _limited(doc, layer, zone)
    enhanced = EnhancedPrompt(positive=positive, negative=negative, language="en")
    recipe = jobs.build_recipe(OPERATION, description, enhanced, settings, seed,
                               {"strength": strength, "denoise": denoise, "fidelity": fidelity,
                                "zone": zone is not None, "width": width, "height": height,
                                "generation_width": gen_w, "generation_height": gen_h})
    return _krita.finish(doc, layer, recipe, [], settings)


def to_photo_klein(doc, klein, strength=plan.DEFAULT_PHOTO_STRENGTH, zone=None, description="",
                   **common):
    """FLUX.2 Klein: the canvas edited into a photo (`klein`: operations.klein_edit) at
    `strength` (through the keep LoRA when installed, else the layer's opacity), the result
    renamed "Back to photo" and limited to `zone`."""
    plan.photo_denoise(strength)  # the same range check
    _check_zone(doc, zone)
    result = klein.edit(doc, klein_text.photo_instruction(description), strength=strength,
                        **common)
    result.layer.setName(LAYER)
    _limited(doc, result.layer, zone)
    return result
