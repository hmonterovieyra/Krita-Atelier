"""Headless check: Light Lab's light layers (a coloured layer per light, shaped by its field, plus
ambient fill and shadows, in a group over the untouched photo, limited to a region) and its AI
relight (FLUX.2 Klein's picture as the low frequencies, the photo's detail as the high ones), with
a fake engine. The photo is grey with a white subject."""
import hashlib
import json
import os
import traceback

from background import SUBJECT, photo_document, subject_mask
from operations_fake import FAKE_COLORS, LIGHT_COLOR, FakeEngine, tree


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


def names(doc):
    return [[n["name"], [c["name"] for c in n["children"]]] for n in tree(doc.rootNode())]


def build():
    from krita_atelier.operations import light_lab
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.workbench import light as lt
    settings = OperationSettings(save_recipes=False)
    out = {"ok": True, "generated": list(FAKE_COLORS["generate"]), "subject": list(SUBJECT)}
    doc = photo_document("light")  # 200 x 120, grey (100) with a white subject
    before = digest(doc, "Photo")

    result = light_lab.light_layers(doc, lt.preset("studio", "loop"), settings=settings)
    group = result.layer
    out["layers"] = {"tree": names(doc), "group": group.name(),
                     "blends": {c.name(): c.blendingMode() for c in group.childNodes()},
                     "left": seen(doc, 10, 60), "right": seen(doc, 190, 60),
                     "operation": result.recipe.operation, "model": result.recipe.checkpoint,
                     "lights": len(result.recipe.params["setup"]["lights"]),
                     "region": result.recipe.params["region"],
                     "kept": digest(doc, "Photo") == before}
    group.remove()

    result = light_lab.light_layers(doc, lt.preset("gels", "red"), region="subject",
                                    mask=subject_mask(), settings=settings)
    out["subject_only"] = {"tree": names(doc), "outside": seen(doc, 10, 60),
                           "inside": seen(doc, 70, 60)}
    result.layer.remove()

    out["bad_depth"] = failure(lambda: light_lab.light_layers(doc, lt.preset("time", "morning"),
                                                              depth=bytes(10), settings=settings))
    out["no_mask"] = failure(lambda: light_lab.light_layers(doc, lt.preset("time", "morning"),
                                                            region="subject", settings=settings))

    engine = FakeEngine()
    result = light_lab.relight(doc, lt.preset("time", "golden_hour"), "warm haze", seed=5,
                               engine=engine, settings=settings)
    out["relight"] = {"tree": names(doc), "flat": seen(doc, 5, 5),
                      "blends": {c.name(): c.blendingMode() for c in result.layer.childNodes()},
                      "operation": result.recipe.operation, "model": result.recipe.checkpoint,
                      "instruction": result.recipe.params["instruction"],
                      "radius": result.recipe.params["detail_radius"],
                      "transfer": result.recipe.params["detail_transfer"],
                      "edits": sum("EmptyFlux2LatentImage" in g["types"] for g in engine.graphs),
                      "kept": digest(doc, "Photo") == before}
    result.layer.remove()

    engine = FakeEngine()
    engine.nodes = ["AtelierLightTransfer"]
    result = light_lab.relight(doc, lt.preset("time", "golden_hour"), seed=5, engine=engine,
                               settings=settings)
    transfer = next(g for g in engine.graphs if "AtelierLightTransfer" in g["types"])
    out["relight_guided"] = {"tree": names(doc), "flat": seen(doc, 5, 5),
                             "light": list(LIGHT_COLOR),
                             "blends": {c.name(): c.blendingMode()
                                        for c in result.layer.childNodes()},
                             "transfer": result.recipe.params["detail_transfer"],
                             "radius": result.recipe.params["detail_radius"],
                             "node": transfer["inputs"]["AtelierLightTransfer"],
                             "uploads": [u["size"] for u in engine.uploads],
                             "kept": digest(doc, "Photo") == before}
    result.layer.remove()

    result = light_lab.relight(doc, lt.preset("time", "sunset"), region="background",
                               mask=subject_mask(), engine=FakeEngine(), settings=settings)
    out["relight_background"] = {"tree": names(doc), "subject": seen(doc, 100, 60),
                                 "background": seen(doc, 5, 5)}
    result.layer.remove()
    engine = FakeEngine()
    out["iclight_missing"] = failure(lambda: light_lab.iclight_relight(
        doc, lt.preset("time", "sunset"), engine=engine, settings=settings))
    out["iclight_missing_tree"] = names(doc)

    engine = FakeEngine()
    engine.iclight_absent, engine.nodes = [], ["AtelierBiRefNet"]
    result = light_lab.iclight_relight(doc, lt.preset("time", "sunset"), "warm haze", seed=4,
                                       engine=engine, settings=settings)
    high = next(c for c in result.layer.childNodes() if c.name() == "Original detail")
    background = next(c for c in result.layer.childNodes() if c.name() == "New background")
    out["iclight"] = {"tree": names(doc), "detail_masks": [c.name() for c in high.childNodes()],
                      "background_masks": [c.name() for c in background.childNodes()],
                      "upload": engine.uploads[0]["size"],
                      "operation": result.recipe.operation, "model": result.recipe.checkpoint,
                      "params": result.recipe.params, "seed": result.recipe.seed,
                      "types": engine.graphs[0]["types"]}
    result.layer.remove()

    engine = FakeEngine()
    engine.iclight_absent, engine.nodes = [], ["AtelierBiRefNet"]
    result = light_lab.iclight_relight(doc, lt.preset("cinematic", "noir"), keep_background=True,
                                       region="subject", mask=subject_mask(), engine=engine,
                                       settings=settings)
    high = next(c for c in result.layer.childNodes() if c.name() == "Original detail")
    out["iclight_keep"] = {"tree": names(doc),
                           "detail_masks": [c.name() for c in high.childNodes()],
                           "iclight": result.recipe.params["iclight"],
                           "outside": seen(doc, 5, 5)}
    result.layer.remove()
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
