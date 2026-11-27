"""Upscale x2/x4: Krita scales the document, the model's result goes on an "AI upscale" layer.
The photo model (workflows.PHOTO_UPSCALE) is used when the server has it, OmniSR otherwise.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from . import _krita, jobs, progress

LAYER_NAME = "AI upscale"


def upscale(doc, factor, engine=None, settings=None, on_progress=None, clean=False):
    """Upscale the projection with the model, scale the document with doc.scaleImage so the
    existing layers follow, then add the model's result on top. With `clean` the JPEG artifacts
    are cleaned first (workflows.DEJPEG), when the server has that model."""
    if factor not in wf.UPSCALE_MODELS:
        raise ValueError(f"unsupported upscale factor {factor}; use one of {sorted(wf.UPSCALE_MODELS)}")
    engine, settings = _krita.defaults(engine, settings)
    stages = progress.Stages(on_progress, ("upload", "upscale", "layers"))
    width, height = doc.width(), doc.height()
    new_w, new_h = width * factor, height * factor

    stages.start("upload")
    with _krita.scratch() as folder:
        image = _krita.upload(engine, _krita.projection(doc), folder, "upscale", "image")
    listing = getattr(engine, "upscalers", None)
    installed = listing() if listing is not None else []
    photo = wf.PHOTO_UPSCALE in installed
    clean = bool(clean) and wf.DEJPEG in installed
    model = wf.PHOTO_UPSCALE if photo else wf.UPSCALE_MODELS[factor]
    graph = wf.upscale(image, factor, model=model if photo else None,
                       size=(new_w, new_h) if photo and factor != 4 else None,
                       clean=wf.DEJPEG if clean else None)
    result = _krita.run_image(engine, graph, settings, new_w, new_h,
                              progress=stages.start("upscale"))

    stages.start("layers")

    _krita.breathe()
    doc.scaleImage(new_w, new_h, int(doc.xRes()), int(doc.yRes()), "Bicubic")
    doc.waitForDone()
    _krita.breathe()
    layer = _krita.add_top_layer(doc, LAYER_NAME, result)
    recipe = jobs.build_recipe("upscale", "", None, settings, 0,
                               {"factor": factor, "old_size": [width, height], "new_size": [new_w, new_h],
                                **({"clean": True} if clean else {})},
                               model=model)
    return _krita.finish(doc, layer, recipe, [], settings)
