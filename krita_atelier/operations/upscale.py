"""Upscale x2/x4: Krita scales the document, the model's result goes on an "AI upscale" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from . import _krita, jobs, progress

LAYER_NAME = "AI upscale"


def upscale(doc, factor, engine=None, settings=None, on_progress=None):
    """Upscale the projection with the model, scale the document with doc.scaleImage so the
    existing layers follow, then add the model's result on top."""
    if factor not in wf.UPSCALE_MODELS:
        raise ValueError(f"unsupported upscale factor {factor}; use one of {sorted(wf.UPSCALE_MODELS)}")
    engine, settings = _krita.defaults(engine, settings)
    stages = progress.Stages(on_progress, ("upload", "upscale", "layers"))
    width, height = doc.width(), doc.height()
    new_w, new_h = width * factor, height * factor

    stages.start("upload")
    with _krita.scratch() as folder:
        image = _krita.upload(engine, _krita.projection(doc), folder, "upscale", "image")
    result = _krita.run_image(engine, wf.upscale(image, factor), settings, new_w, new_h,
                              progress=stages.start("upscale"))

    stages.start("layers")

    doc.scaleImage(new_w, new_h, int(doc.xRes()), int(doc.yRes()), "Bicubic")
    doc.waitForDone()
    layer = _krita.add_top_layer(doc, LAYER_NAME, result)
    recipe = jobs.build_recipe("upscale", "", None, settings, 0,
                               {"factor": factor, "old_size": [width, height], "new_size": [new_w, new_h]},
                               model=wf.UPSCALE_MODELS[factor])
    return _krita.finish(doc, layer, recipe, [], settings)
