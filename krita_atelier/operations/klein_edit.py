"""Edit what the canvas shows with FLUX.2 Klein, guided by reference images, into an "Edited" layer.

An alternative next to the SDXL operations, never a replacement. Requires Krita and PyQt5; import
only from code running inside Krita.
"""
from PyQt5.QtGui import QImage

from ..comfyui import workflows as wf
from ..workbench import nodes
from . import _krita, jobs, plan, progress
from .technique_mix import EmptyCanvasError

LAYER_NAME = "Edited"
OPERATION = "edit"
MAX_REFERENCES = 3  # Klein reads the canvas plus up to three references at 6 GB
REFERENCES_LIMITED = "references_limited"  # warning: only the first MAX_REFERENCES were used


def edit(doc, instruction, references=(), seed=None, engine=None, settings=None, on_progress=None,
         steps=4):
    """Klein edits the visible canvas following `instruction` (any language: Klein's text encoder
    reads it). `references`: paths or (path, weight); weights are kept in the recipe only, Klein
    has none. The result, at the document size, goes on a new top layer."""
    text = " ".join(str(instruction).split())
    if not text:
        raise ValueError("editing needs an instruction")
    refs = jobs.normalize_references(references)
    warnings = [REFERENCES_LIMITED] if len(refs) > MAX_REFERENCES else []
    refs = refs[:MAX_REFERENCES]
    stages = progress.Stages(on_progress, ("upload", "edit", "layers"))
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    edit_w, edit_h = plan.klein_size(width, height)
    canvas = _krita.projection(doc)
    probe = _krita.scaled(canvas, 64, 64).convertToFormat(QImage.Format_RGBA8888)
    if plan.canvas_is_blank(nodes._packed(probe, 4)):
        raise EmptyCanvasError("the canvas is empty: generate or open an image before editing it")

    stages.start("upload")
    with _krita.scratch() as folder:
        canvas_name = _krita.upload(engine, _krita.scaled(canvas, edit_w, edit_h), folder,
                                    OPERATION, "canvas")
    uploaded = [engine.upload(path, _krita.unique_name(OPERATION, "reference", path))
                for path, _ in refs]
    graph = wf.klein_edit(wf.Klein(seed=seed, steps=steps), text, edit_w, edit_h,
                          [canvas_name] + uploaded)
    image = _krita.run_image(engine, graph, settings, width, height, progress=stages.start("edit"))

    stages.start("layers")
    layer = _krita.add_top_layer(doc, LAYER_NAME, image)
    recipe = jobs.build_recipe(
        OPERATION, text, None, settings, seed,
        {"width": width, "height": height, "edit_width": edit_w, "edit_height": edit_h,
         "steps": steps, "text_encoder": wf.KLEIN_TEXT_ENCODER, "vae": wf.KLEIN_VAE},
        [{"path": path, "weight": weight, "uploaded": name}
         for (path, weight), name in zip(refs, uploaded)],
        model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, warnings)
