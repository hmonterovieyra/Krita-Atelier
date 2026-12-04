"""Headless check: Move the camera (fake engine). ComfyUI's reprojection gives the moved view
and its holes (the left quarter); FLUX.2 Klein fills them; a group over the untouched photo holds
Klein's fill under the moved view, whose mask is the seen area. The photo is grey with a white
subject."""
import hashlib
import json
import os
import traceback

from background import photo_document
from operations_fake import CAMERA_COLOR, FAKE_COLORS, FakeEngine, tree


def digest(doc, name):
    node = doc.nodeByName(name)
    return hashlib.sha1(bytes(node.pixelData(0, 0, doc.width(), doc.height()))).hexdigest()


def seen(doc, x, y):
    from krita_atelier.operations import _krita
    colour = _krita.projection(doc).pixelColor(x, y)
    return [colour.red(), colour.green(), colour.blue()]


def failure(fn):
    try:
        fn()
        return None
    except Exception as exc:  # noqa: BLE001 - the message is the observed effect
        return f"{type(exc).__name__}: {exc}"


def names(node):
    return [[c["name"], names_of(c)] for c in tree(node)]


def names_of(entry):
    return [[c["name"], names_of(c)] for c in entry["children"]]


def ready():
    engine = FakeEngine()
    engine.nodes, engine.depth3 = ["AtelierReproject"], ["depth_anything_3_small.safetensors"]
    return engine


def build():
    from krita_atelier.operations import camera
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.workbench import camera as cam
    settings = OperationSettings(save_recipes=False)
    out = {"ok": True, "generated": list(FAKE_COLORS["generate"]), "moved": list(CAMERA_COLOR),
           "filled_by_model": list(FAKE_COLORS["cleanup"])}
    doc = photo_document("camera")  # 200 x 120
    before = digest(doc, "Photo")

    engine = ready()
    result = camera.move(doc, cam.Move(yaw=-12.0, dolly=0.1), seed=3, engine=engine,
                         settings=settings)
    reproject = next(g for g in engine.graphs if "AtelierReproject" in g["types"])
    out["move"] = {"tree": names(doc.rootNode()), "hole": seen(doc, 5, 60),
                   "seen": seen(doc, 150, 60),
                   "node": reproject["inputs"]["AtelierReproject"],
                   "edits": sum("EmptyFlux2LatentImage" in g["types"] for g in engine.graphs),
                   "klein_upload_centre": engine.uploads[-1]["centre"],
                   "operation": result.recipe.operation, "model": result.recipe.checkpoint,
                   "seed": result.recipe.seed, "params": result.recipe.params,
                   "kept": digest(doc, "Photo") == before}
    result.layer.remove()

    engine = ready()
    engine.camera_holes = False
    result = camera.move(doc, cam.PRESETS["step_right"], engine=engine, settings=settings)
    out["no_holes"] = {"tree": names(doc.rootNode()), "model": result.recipe.checkpoint,
                       "edits": sum("EmptyFlux2LatentImage" in g["types"] for g in engine.graphs),
                       "seen": seen(doc, 5, 60)}
    result.layer.remove()

    out["still"] = failure(lambda: camera.move(doc, cam.Move(), engine=ready(), settings=settings))
    out["no_node"] = failure(lambda: camera.move(doc, cam.Move(yaw=5), engine=FakeEngine(),
                                                 settings=settings))
    engine = FakeEngine()
    engine.nodes = ["AtelierReproject"]
    out["no_depth"] = failure(lambda: camera.move(doc, cam.Move(yaw=5), engine=engine,
                                                  settings=settings))
    out["tree_after"] = names(doc.rootNode())
    out["photo_kept"] = digest(doc, "Photo") == before
    doc.close()
    return out


def __main__(args):
    out_path = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build()
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out_path, "w") as f:
        json.dump(result, f, default=str)
