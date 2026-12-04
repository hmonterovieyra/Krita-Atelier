"""Move the camera: the photo seen from a slightly moved camera. Depth Anything 3 Small's depth
lifts every pixel to 3D and the plugin's ComfyUI node (comfyui_nodes/atelier_reproject) draws it
again from the new camera (workbench.camera.Move: orbit, tilt, dolly, a step sideways or up);
MAT or LaMa fills what the move uncovered and FLUX.2 Klein repaints that fill as photo detail. An "Atelier camera" group over the untouched
photo holds Klein's "Filled" picture under the "Moved view", whose "Seen area" mask (feathered a
little into the holes) keeps the photo's own pixels wherever the camera saw them.

Honest for small and medium moves: what was never in the photo (the far side of a face) is
Klein's invention. Requires Krita and PyQt5.
"""
from PyQt5.QtGui import QImage

from ..comfyui import workflows as wf
from ..workbench import camera as cam
from ..workbench import nodes
from . import _krita, jobs, mark, plan, progress
from .finishing import depth_ready
from .klein_edit import _params, _run

OPERATION = "camera_move"
GROUP = "Atelier camera"
STEPS = 4
STAGES = ("upload", "move", "edit", "layers")
SEAM = 6  # px (at the document's size) the seen area's edge is feathered into the holes


class CameraMissing(RuntimeError):
    """ComfyUI lacks the reprojection node or DA3-Small."""
    ui_key = "error_camera_missing"


def _ready(engine):
    has_node = getattr(engine, "has_node", None)
    return has_node is not None and has_node(wf.REPROJECT_NODE) and depth_ready(engine)


def _seen_area(holes, width, height):
    """The moved view's mask: white where the camera saw, fading over SEAM px into the holes."""
    grey = holes.convertToFormat(QImage.Format_Grayscale8)
    grey = _krita.scaled(grey, width, height).convertToFormat(QImage.Format_Grayscale8)
    soft = nodes.blurred(grey, SEAM).convertToFormat(QImage.Format_Grayscale8)
    grown = bytes(nodes.gray_bytes(soft)).translate(  # any blur of a hole counts as hole
        bytes(255 - min(255, v * 3) for v in range(256)))
    return grown


def _share(holes):
    data = bytes(nodes.gray_bytes(holes.convertToFormat(QImage.Format_Grayscale8)))
    return sum(1 for v in data if v >= 128) / max(1, len(data))


def move(doc, camera_move, seed=None, engine=None, settings=None, on_progress=None):
    """The picture seen after `camera_move` (workbench.camera.Move), in a group on top."""
    if camera_move.still():
        raise ValueError("the camera did not move")
    engine, settings = _krita.defaults(engine, settings)
    if not _ready(engine):
        raise CameraMissing("Move the camera needs the plugin's AtelierReproject node and "
                            "Depth Anything 3 Small in ComfyUI")
    seed = jobs.resolve_seed(seed)
    stages = progress.Stages(on_progress, STAGES)
    width, height = doc.width(), doc.height()
    work = cam.working_size(width, height)
    with mark.hidden_marks(doc, None):
        picture = _krita.projection(doc)
    stages.start("upload")
    with _krita.scratch() as folder:
        name = _krita.upload(engine, _krita.scaled(picture, *work), folder, OPERATION, "photo")
    stages.start("move")
    listing = getattr(engine, "inpaint_models", None)
    fill_model = wf.LAMA_MODEL if wf.LAMA_MODEL in (listing() if listing else []) else wf.MAT_MODEL
    graph, saves = wf.camera_move(name, fill_model=fill_model, seed=seed,
                                  **cam.to_dict(camera_move))
    result = engine.run_nodes(graph, timeout=settings.timeout)
    if result.error is not None:
        raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")
    moved = QImage.fromData(engine.download(result.outputs[saves["moved"]][0]), "PNG")
    holes = QImage.fromData(engine.download(result.outputs[saves["holes"]][0]), "PNG")
    rough = QImage.fromData(engine.download(result.outputs[saves["filled"]][0]), "PNG")
    share = _share(holes)
    filled, size, instruction = None, None, None
    if share > 0:
        instruction = cam.fill_instruction()
        size = plan.klein_size(width, height)
        with _krita.scratch() as folder:
            klein_name = _krita.upload(engine, _krita.scaled(rough, *size), folder, OPERATION,
                                       "moved")
        filled = _run(engine, settings, seed, STEPS, instruction, size, [klein_name],
                      (width, height), stages.start("edit"))
    stages.start("layers")
    existing = nodes.top_level(doc)
    group = nodes.add_group(doc, doc.rootNode(), GROUP, above=existing[-1] if existing else None)
    group.setVisible(False)
    try:
        below = None
        if filled is not None:
            below = nodes.add_paint_layer(doc, group, "Filled", filled)
        view = nodes.add_paint_layer(doc, group, "Moved view",
                                     _krita.scaled(moved, width, height)
                                     .convertToFormat(QImage.Format_ARGB32), above=below)
        nodes.add_transparency_mask(doc, view, "Seen area",
                                    nodes.gray_image(_seen_area(holes, width, height), width,
                                                     height))
    except Exception:
        group.remove()
        raise
    group.setVisible(True)
    params = {"move": cam.to_dict(camera_move), "holes": round(share, 4),
              "working_size": list(work), "depth_resolution": wf.CAMERA_DEPTH_RESOLUTION,
              "fill_model": fill_model,
              "width": width, "height": height}
    if filled is not None:
        params.update(_params(width, height, size, STEPS, instruction=instruction))
        recipe = jobs.build_recipe(OPERATION, "", None, settings, seed, params,
                                   model=wf.KLEIN_UNET)
    else:
        from dataclasses import replace
        recipe = replace(jobs.build_recipe(OPERATION, "", None, settings, seed, params, model=""),
                         checkpoint="")
    return _krita.finish(doc, group, recipe, [], settings)
