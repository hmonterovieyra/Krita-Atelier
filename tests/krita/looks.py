"""Headless check: Wardrobe, Hair and Expression change one region of a person with FLUX.2 Klein
(fake engine): the region is what SAM 3 finds (clothes, hair, face) or the active selection; the
change lands on its own layer limited to the region, the photo never changes, and Wardrobe refuses
words that remove or reduce clothing. The photo is grey with a white subject."""
import hashlib
import json
import os
import traceback

from background import SUBJECT, photo_document, subject_mask
from operations_fake import FAKE_COLORS, FakeEngine, tree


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
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import looks
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.vision import segment
    settings = OperationSettings(save_recipes=False)
    out = {"ok": True, "generated": list(FAKE_COLORS["generate"])}
    doc = photo_document("portrait")  # 200 x 120; the fake SAM finds (50, 30, 100, 60)
    before = digest(doc, "Photo")

    engine = FakeEngine()
    result = looks.hair(doc, "a chin-length bob", room=0.1, seed=7, engine=engine,
                        settings=settings)
    out["hair"] = {"tree": names(doc), "inside": seen(doc, 100, 60), "outside": seen(doc, 5, 5),
                   "operation": result.recipe.operation, "params": result.recipe.params,
                   "model": result.recipe.checkpoint, "seed": result.recipe.seed,
                   "sam": [g["prompts"] for g in engine.graphs
                           if "SAM3_Detect" in g["types"]],
                   "kept": digest(doc, "Photo") == before}
    result.layer.remove()

    engine = FakeEngine()
    result = looks.expression(doc, "a warm, gentle smile", region=subject_mask(), variants=3,
                              seed=10, engine=engine, settings=settings)
    group = doc.rootNode().childNodes()[-1]
    out["variants"] = {"tree": names(doc),
                       "visible": [n.visible() for n in group.childNodes()],
                       "seeds": result.recipe.params["seeds"],
                       "region": result.recipe.params["region"],
                       "edits": sum("EmptyFlux2LatentImage" in g["types"] for g in engine.graphs),
                       "sam": sum("SAM3_Detect" in g["types"] for g in engine.graphs),
                       "layer": result.layer.name()}
    out_unjudged_warnings = list(result.warnings)
    group.remove()

    engine = FakeEngine()
    engine.nodes, engine.judge_identity = ["AtelierJudge"], [0.3, 0.8, 0.5]
    result = looks.expression(doc, "a warm, gentle smile", region=subject_mask(), variants=3,
                              seed=10, engine=engine, settings=settings)
    group = doc.rootNode().childNodes()[-1]
    judged = next(g for g in engine.graphs if "AtelierJudge" in g["types"])
    out["judged"] = {"names": [n.name() for n in group.childNodes()],
                     "visible": [n.visible() for n in group.childNodes()],
                     "seeds": result.recipe.params["seeds"],
                     "scores": result.recipe.params["scores"],
                     "layer": result.layer.name(), "key": judged["key"],
                     "warnings": list(result.warnings)}
    group.remove()
    out["unjudged_warnings"] = out_unjudged_warnings

    engine = FakeEngine()  # the expression's intensity reaches Klein's words and the recipe
    result = looks.expression(doc, "a warm, gentle smile", region=subject_mask(), seed=10,
                              engine=engine, settings=settings, intensity=5)
    out["intensity"] = {"recipe": result.recipe.params.get("intensity"),
                        "prompts": [p for g in engine.graphs for p in g["prompts"]]}
    result.layer.remove()

    garment = os.path.join(os.environ.get("ATELIER_OUT_DIR", "/tmp"), "garment.png")
    image = QImage(40, 40, QImage.Format_ARGB32)
    image.fill(QColor(200, 30, 30))
    image.save(garment, "PNG")
    engine = FakeEngine()
    result = looks.wardrobe(doc, "", garment="jacket", reference=garment, seed=3, engine=engine,
                            settings=settings)
    out["wardrobe"] = {"tree": names(doc), "uploads": len(engine.uploads),
                       "instruction": result.recipe.params["instruction"],
                       "found": result.recipe.params["found"],
                       "references": len(result.recipe.references or [])}
    result.layer.remove()

    # the new clothes or hair Klein painted are found in its result and added to the mask, so a
    # longer garment or hairstyle is kept whole (the fake SAM finds the middle half of any image)
    from PyQt5.QtGui import QColor as _QColor
    small = QImage(doc.width(), doc.height(), QImage.Format_Grayscale8)
    small.fill(_QColor(0, 0, 0))
    for yy in range(50, 70):
        for xx in range(90, 110):
            small.setPixelColor(xx, yy, _QColor(255, 255, 255))

    def mask_of(result):
        mask_node = next(n for n in result.layer.childNodes() if n.type() == "transparencymask")
        data = bytes(mask_node.pixelData(0, 0, doc.width(), doc.height()))
        return {"white": sum(1 for v in data if v > 127),
                "new_part": data[42 * doc.width() + 82] > 127,  # inside the found new part only
                "far": data[5 * doc.width() + 5] > 127}
    for kind, run in (("wardrobe", lambda e: looks.wardrobe(doc, "a red coat", garment="jacket",
                                                             region=bytes(small.bits().asstring(
                                                                 doc.width() * doc.height())),
                                                             room=0, seed=3, engine=e,
                                                             settings=settings)),
                      ("hair", lambda e: looks.hair(doc, "a long bob", region=bytes(
                          small.bits().asstring(doc.width() * doc.height())), room=0, seed=3,
                          engine=e, settings=settings)),
                      ("expression", lambda e: looks.expression(doc, "a smile", region=bytes(
                          small.bits().asstring(doc.width() * doc.height())), seed=3, engine=e,
                          settings=settings))):
        engine = FakeEngine()
        result = run(engine)
        out[f"grown_{kind}"] = dict(mask_of(result),
                                    sam=[g["prompts"] for g in engine.graphs
                                         if "SAM3_Detect" in g["types"]],
                                    added=result.recipe.params.get("new_part"))
        result.layer.remove()

    # two people: SAM finds two jackets; a stroke on the "who" mark picks the one it touches,
    # without being the mask; a stroke on nobody says so; no stroke changes both, as before
    from krita_atelier.operations import mark as marks

    def paint_who(x, y, w, h):
        node = marks.ensure_mark(doc, "who")
        node.setPixelData(QByteArray(bytes([0, 200, 0, 255]) * (w * h)), x, y, w, h)
        doc.refreshProjection()
    from PyQt5.QtCore import QByteArray
    two = [(0.05, 0.2, 0.3, 0.6), (0.6, 0.2, 0.3, 0.6)]  # left person 10..70, right 120..180
    who = {}
    for label, stroke in (("right", (140, 50, 6, 6)), ("none", None), ("nobody", (90, 5, 6, 6))):
        if stroke is not None:
            paint_who(*stroke)
        engine = FakeEngine()
        engine.sam_boxes = two
        try:
            result = looks.wardrobe(doc, "a red coat", garment="jacket", room=0, seed=3,
                                    engine=engine, settings=settings)
            who[label] = {"region": result.recipe.params["region"],
                          "mark_kept": marks.find_mark(doc, "who") is not None,
                          "mark_seen_by_sam": any("SAM3_Detect" in g["types"] for g in engine.graphs)
                          and None}
            result.layer.remove()
        except Exception as exc:  # noqa: BLE001 - the message is the observed effect
            who[label] = {"error": f"{type(exc).__name__}: {exc}"}
        marks.clear_mark(doc, "who")
    out["who"] = who

    # Humanize: two cats; strokes on the "who" mark pick which ones change, none changes both
    which = {}
    for label, strokes in (("right", [(140, 50, 6, 6)]),
                           ("both", [(40, 50, 6, 6), (140, 50, 6, 6)]),
                           ("none", []), ("nobody", [(90, 5, 6, 6)])):
        for stroke in strokes:
            paint_who(*stroke)
        engine = FakeEngine()
        engine.sam_boxes = two
        try:
            result = looks.humanize(doc, "cat", "animal", 50, room=0, seed=3, engine=engine,
                                    settings=settings)
            which[label] = {"region": result.recipe.params["region"],
                            "mark_kept": marks.find_mark(doc, "who") is not None}
            result.layer.remove()
        except Exception as exc:  # noqa: BLE001 - the message is the observed effect
            which[label] = {"error": f"{type(exc).__name__}: {exc}",
                            "ui_key": getattr(exc, "ui_key", None)}
        marks.clear_mark(doc, "who")
    out["humanize_which"] = which

    # with the word empty, each thing the strokes point at becomes its own picture for the vision
    # model (the stroke drawn in lime); a selection is one picture with an outline
    paint_who(40, 50, 6, 6)
    paint_who(140, 50, 6, 6)
    lime = 0
    pictures = looks.subject_pngs(doc)
    for png, _pointer in pictures:
        image = QImage.fromData(png)
        lime += any(image.pixelColor(x, y).green() > 200 and image.pixelColor(x, y).red() < 180
                    and image.pixelColor(x, y).blue() < 90
                    for y in range(image.height()) for x in range(image.width()))
    marks.clear_mark(doc, "who")
    from krita import Selection
    selection = Selection()
    selection.select(20, 20, 40, 40, 255)
    out["subject_pngs"] = {"pointers": [p for _png, p in pictures], "lime": lime,
                           "selection": [p for _png, p in looks.subject_pngs(doc, selection)],
                           "nothing": looks.subject_pngs(doc)}

    # a neighbour's garment in Klein's result that only grazes the region is not added
    engine = FakeEngine()
    engine.sam_boxes = [(0.25, 0.25, 0.5, 0.5), (0.6, 0.1, 0.4, 0.8)]
    result = looks.wardrobe(doc, "a red coat", garment="jacket",
                            region=bytes(small.bits().asstring(doc.width() * doc.height())),
                            room=0, seed=3, engine=engine, settings=settings)
    neighbour = mask_of(result)
    node = next(n for n in result.layer.childNodes() if n.type() == "transparencymask")
    data = bytes(node.pixelData(0, 0, doc.width(), doc.height()))
    neighbour["neighbour"] = data[60 * doc.width() + 133] > 127  # only in the grazing box
    out["neighbour"] = neighbour
    result.layer.remove()

    engine = FakeEngine()  # humanize: SAM looks for the user's word, Klein gets the traits
    from krita_atelier.workbench import humanize as hz
    result = looks.humanize(doc, "cat", "animal",
                            {"eyes": 75, "expression": 30, "face": 75, "limbs": 60, "posture": 55},
                            medium=hz.Medium(False, "pencil sketch"), seed=7, engine=engine,
                            settings=settings)
    out["humanize"] = {"tree": names(doc), "layer": result.layer.name(),
                       "operation": result.recipe.operation,
                       "params": {k: result.recipe.params.get(k)
                                  for k in ("kind", "strengths", "level", "aspects", "keep", "room",
                                            "found", "context", "instruction", "medium")},
                       "sam": [g["prompts"] for g in engine.graphs if "SAM3_Detect" in g["types"]],
                       "prompts": [p for g in engine.graphs if "SAM3_Detect" not in g["types"]
                                   for p in g["prompts"]],
                       "warnings": list(result.warnings), "kept": digest(doc, "Photo") == before}
    result.layer.remove()
    engine = FakeEngine()
    result = looks.humanize(doc, "teapot", "object", 25, region=subject_mask(), seed=7,
                            engine=engine, settings=settings)
    out["humanize_object"] = {"keep": result.recipe.params["keep"],
                              "aspects": result.recipe.params["aspects"],
                              "sam": sum("SAM3_Detect" in g["types"] for g in engine.graphs),
                              "warnings": list(result.warnings)}
    result.layer.remove()
    out["humanize_nothing"] = failure(lambda: looks.humanize(doc, "cat", "animal", 50, enabled=(),
                                                             engine=FakeEngine(),
                                                             settings=settings))

    before_tree = names(doc)
    out["reduces"] = failure(lambda: looks.wardrobe(doc, "a red bikini", engine=FakeEngine(),
                                                    settings=settings))
    engine = FakeEngine()
    engine.sam_error = segment.NO_MATCH
    out["no_region"] = failure(lambda: looks.hair(doc, "a bob", engine=engine, settings=settings))
    engine = FakeEngine()  # SAM 3 sometimes takes the whole picture for a garment
    engine.sam_boxes = [(0, 0, 1, 1)]
    out["whole"] = failure(lambda: looks.find_region(doc, "dress", engine=engine,
                                                     settings=settings))
    engine = FakeEngine()  # beside a real find, the whole-picture one is left out
    engine.sam_boxes = [(0, 0, 1, 1), (0.25, 0.25, 0.5, 0.5)]
    found = looks.find_region(doc, "dress", engine=engine, settings=settings)
    out["whole_beside"] = round(sum(1 for v in found if v > 127) / len(found), 2)
    engine = FakeEngine()  # a close-up the user marked: the whole-picture find is the one
    engine.sam_boxes = [(0, 0, 1, 1)]
    near = bytes(doc.width() * doc.height())
    near = near[:doc.width() * 10 + 10] + b"\xff" + near[doc.width() * 10 + 11:]
    found = looks.find_region(doc, "cat", engine=engine, settings=settings, near=near)
    out["whole_marked"] = round(sum(1 for v in found if v > 127) / len(found), 2)
    out["tree_after_refusals"] = names(doc) == before_tree
    out["photo_kept"] = digest(doc, "Photo") == before
    out["subject"] = list(SUBJECT)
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
