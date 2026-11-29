"""Headless check (run with scripts/krita-headless.sh): Landscape finds its areas with the fake
engine, shows them as editable masks, previews each area's colour and a new sky only inside its
area (a cable across the sky kept), and applies or discards."""
import json
import os
import traceback

from operations_fake import FAKE_COLORS, FakeEngine

W, H = 240, 180
SKY, CABLE, TREES, WATER = (150, 190, 240), (25, 25, 30), (60, 120, 50), (70, 110, 150)


def _picture():
    from PyQt5.QtGui import QColor, QImage
    image = QImage(W, H, QImage.Format_ARGB32)
    for y in range(H):
        for x in range(W):
            colour = SKY if y < 70 else TREES if y < 120 else WATER
            if y == 35 or y == 36:  # a cable across the sky
                colour = CABLE
            image.setPixelColor(x, y, QColor(*colour))
    return image


def _band(y0, y1):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(W, H, QImage.Format_Grayscale8)
    image.fill(QColor(0, 0, 0))
    for y in range(y0, y1):
        for x in range(W):
            image.setPixelColor(x, y, QColor(255, 255, 255))
    return image


def _doc(name):
    from krita import Krita
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(W, H, name, "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    nodes.add_paint_layer(doc, doc.rootNode(), "Photo", _picture())
    return doc


def _rgb(doc, x, y):
    from PyQt5.QtGui import QColor
    doc.refreshProjection()
    doc.waitForDone()
    return list(QColor(doc.projection(x, y, 1, 1).pixel(0, 0)).getRgb()[:3])


def _top(doc):
    return [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]


def build():
    from PyQt5.QtCore import QByteArray
    from krita_atelier.operations import _krita, jobs, landscape
    from krita_atelier.workbench import nodes as nodes_mod
    out = {}
    settings = jobs.OperationSettings()

    doc = _doc("landscape-find")
    engine = FakeEngine()
    scene = landscape.analyze(doc, ("sky", "water"), engine, settings)
    out["found"] = {"areas": sorted(scene.masks), "rect": list(scene.rect),
                    "concepts": sorted(p for g in engine.graphs for p in g["prompts"])}
    out["found_pieces"] = {area: [[p.label, p.included] for p in pieces]
                           for area, pieces in scene.pieces.items()}
    doc.close()

    doc = _doc("landscape-live")
    raw_sky = _band(0, 70)  # SAM's sky holds the cable
    scene = landscape.Scene((0, 0, W, H), {"sky": landscape._refined_sky(_picture(), raw_sky),
                                           "vegetation": _band(70, 120),
                                           "water": _band(120, 180)},
                            _krita.projection(doc).copy(0, 0, W, H))
    out["refined"] = {"sky": scene.masks["sky"].pixelColor(100, 20).red(),
                      "cable": scene.masks["sky"].pixelColor(100, 35).red()}
    from PyQt5.QtGui import QColor as _PC
    poled = _picture()
    for y in range(0, 70):
        for x in range(60, 76):  # a pole: dark and thick, inside SAM's sky
            poled.setPixelColor(x, y, _PC(*CABLE))
    thick = landscape._refined_sky(poled, raw_sky)
    out["thick"] = {"pole": thick.pixelColor(68, 20).red(), "cable": thick.pixelColor(150, 35).red(),
                    "sky": thick.pixelColor(150, 20).red()}
    points = {"sky": (100, 20), "cable": (100, 35), "trees": (100, 95), "water": (100, 150)}
    out["before"] = {k: _rgb(doc, *p) for k, p in points.items()}
    group = landscape.show_masks(doc, scene)
    out["masks"] = {"top": _top(doc), "layers": [c.name() for c in group.childNodes()]}
    landscape.set_masks_visible(doc, False)
    out["shown"] = landscape.apply(doc, scene, {"vegetation": {"saturation": 80},
                                                "water": {"hue": 60}})
    from PyQt5.QtGui import QColor as _RC
    doc.waitForDone()  # what the canvas shows: read without forcing a refresh (the sliders had
    # no visible effect when apply left the redraw to Krita)
    out["live_trees"] = list(_RC(doc.projection(100, 95, 1, 1).pixel(0, 0)).getRgb()[:3])
    out["after"] = {k: _rgb(doc, *p) for k, p in points.items()}
    out["masks_on_top"] = _top(doc)
    klein = FakeEngine()
    painted = landscape.paint_area(doc, scene, "sky", "sunset", seed=2, engine=klein,
                                   settings=settings)
    sky = landscape.area_image(scene, "sky", painted)
    out["prompt"] = klein.graphs[-1]["prompts"][0]
    out["sky_shown"] = landscape.apply(doc, scene, {}, sky=sky, sky_strength=100,
                                       sky_warmth=landscape.ls.sky_warmth("sunset"))
    out["new_sky"] = {k: _rgb(doc, *p) for k, p in points.items()}
    out["fake_klein"] = list(FAKE_COLORS["generate"])
    out["compare"] = [landscape.compare(doc, True), _rgb(doc, *points["sky"])]
    landscape.compare(doc, False)
    # a new water from Klein, and the user's own photo as the sky (no Klein)
    painted = landscape.paint_area(doc, scene, "water", "stormy", seed=2, engine=klein,
                                   settings=settings)
    out["water_prompt"] = klein.graphs[-1]["prompts"][0]
    from PyQt5.QtGui import QColor, QImage
    own = QImage(60, 30, QImage.Format_ARGB32)
    own.fill(QColor(240, 140, 60))  # an orange evening sky
    own_sky = landscape.area_image(scene, "sky", landscape.placed_photo(scene, "sky", own))
    out["own_warmth"] = landscape.photo_warmth(own)
    out["own_shown"] = landscape.apply(doc, scene, {}, sky=own_sky,
                                       sky_warmth=out["own_warmth"],
                                       water=landscape.area_image(scene, "water", painted))
    out["own"] = {k: _rgb(doc, *p) for k, p in points.items()}
    landscape.compare(doc, False)

    # the user erases the water's mask: read back, the water is no longer an area
    group = landscape.show_masks(doc, scene)
    water = next(c for c in group.childNodes() if c.name() == "Mask: water")
    water.setPixelData(QByteArray(bytes(4 * W * H)), 0, 0, W, H)
    edited = landscape.read_masks(doc, scene)
    out["edited"] = {"areas": sorted(edited.masks), "version": edited.version}
    landscape.set_masks_visible(doc, False)
    out["edited_shown"] = landscape.apply(doc, edited, {"vegetation": {"saturation": 80}})
    retouched = landscape.commit(doc, edited)
    out["commit"] = {"layer": retouched.name(), "top": _top(doc),
                     "trees": _rgb(doc, *points["trees"]), "water": _rgb(doc, *points["water"])}
    doc.close()

    # a softened edge (what the blur brush leaves): the water's mask fades across x, read back
    # graded, and the change fades with it
    doc = _doc("landscape-soft")
    group = landscape.show_masks(doc, scene)
    water = next(c for c in group.childNodes() if c.name() == "Mask: water")
    ramp = bytearray(water.pixelData(0, 0, W, H))
    for y in range(120, 180):
        for x in range(W):
            ramp[4 * (y * W + x) + 3] = min(255, x * 255 // 120)  # 0 at the left, full at 120
    water.setPixelData(QByteArray(bytes(ramp)), 0, 0, W, H)
    soft = landscape.read_masks(doc, scene)
    out["soft_mask"] = [soft.masks["water"].pixelColor(x, 150).red() for x in (0, 60, 200)]
    landscape.set_masks_visible(doc, False)
    landscape.apply(doc, soft, {"water": {"hue": 100}})
    out["soft_water"] = [_rgb(doc, x, 150) for x in (2, 60, 200)]
    doc.close()

    # Refine edge on the water's mask layer: from the same base every time
    from krita_atelier.operations import mask_layers
    from krita_atelier.workbench import landscape as ls
    doc = _doc("landscape-refine")
    layer = landscape.mask_layer(doc, scene, "water")
    rect = scene.rect
    base = mask_layers.alpha(layer, rect)
    column = lambda mask: [mask[y * W + 100] for y in (110, 118, 122, 130)]  # noqa: E731
    refine = {"base": column(base)}
    for name, values in (("grow", {"shift": 100}), ("shrink", {"shift": -100}),
                         ("feather", {"feather": 100}),
                         ("feather_hard", {"feather": 100, "hardness": 100})):
        mask_layers.refine(doc, layer, rect, base, values, ls.MASK_COLOURS["water"])
        refine[name] = column(mask_layers.alpha(layer, rect))
    mask_layers.refine(doc, layer, rect, base, {}, ls.MASK_COLOURS["water"])
    refine["back"] = column(mask_layers.alpha(layer, rect))
    refine["colour"] = list(bytes(layer.pixelData(100, 150, 1, 1))[:3])
    refine["read"] = landscape.read_masks(doc, scene).masks["water"].pixelColor(100, 118).red()
    out["refine"] = refine
    doc.close()

    # pieces: the water found as two pieces (left, right); one left out, put back, touched
    doc = _doc("landscape-pieces")
    left, right = _band(120, 180), _band(120, 180)
    for image, x0, x1 in ((left, 120, W), (right, 0, 120)):  # blank the other half
        for y in range(120, 180):
            for x in range(x0, x1):
                image.setPixelColor(x, y, QColor(0, 0, 0))
    water_scene = landscape.Scene((0, 0, W, H), {"water": _band(120, 180)},
                                  _krita.projection(doc).copy(0, 0, W, H),
                                  pieces={"water": [
                                      mask_layers.piece_of("water", left, (0, 120, 120, 60),
                                                           (0, 0, W, H)),
                                      mask_layers.piece_of("sea", right, (120, 120, 120, 60),
                                                           (0, 0, W, H))]})
    layer = landscape.mask_layer(doc, water_scene, "water")
    colour = ls.MASK_COLOURS["water"]
    at = lambda: [mask_layers.alpha(layer, water_scene.rect)[150 * W + x] for x in (60, 180)]  # noqa: E731
    pieces = {"start": at()}
    mask_layers.set_piece(doc, layer, water_scene.rect, water_scene.pieces["water"][0], False,
                          colour)
    pieces["left_out"] = [at(), water_scene.pieces["water"][0].included]
    mask_layers.set_piece(doc, layer, water_scene.rect, water_scene.pieces["water"][0], True,
                          colour)
    pieces["left_back"] = at()
    base = mask_layers.alpha(layer, water_scene.rect)
    touch = bytearray(layer.pixelData(200, 150, 3, 3))
    for i in range(3, len(touch), 4):
        touch[i] = 0  # an eraser dab on the right piece
    layer.setPixelData(QByteArray(bytes(touch)), 200, 150, 3, 3)
    pieces["touched"] = mask_layers.touched(base, layer, water_scene.rect,
                                            water_scene.pieces["water"])
    out["pieces"] = pieces
    doc.close()

    # a lamp over the sky, left out of the sky's mask, then cleaned on its own layer: the sky's
    # mask (and its layer) take it in; the cleaned lamp foot over the trees stays out
    from PyQt5.QtGui import QImage as _QImage, QColor as _QColor
    doc = _doc("landscape-follow")
    lamp = _picture()
    for y in range(20, 100):
        for x in range(150, 160):
            lamp.setPixelColor(x, y, _QColor(40, 40, 40))  # the lamp: dark, over sky and trees
    doc.rootNode().childNodes()[0].setPixelData(QByteArray(nodes_mod.bgra_bytes(lamp)), 0, 0, W, H)
    sky_mask = _band(0, 70)
    for y in range(20, 70):
        for x in range(150, 160):
            sky_mask.setPixelColor(x, y, _QColor(0, 0, 0))  # the analysis left the lamp out
    lamp_scene = landscape.Scene((0, 0, W, H), {"sky": sky_mask, "vegetation": _band(70, 120)},
                                 _krita.projection(doc).copy(0, 0, W, H))
    landscape.show_masks(doc, lamp_scene)
    landscape.set_masks_visible(doc, False)
    out["follow_unchanged"] = landscape.follow_canvas(doc, lamp_scene) is lamp_scene
    cleaned = _picture()  # the clean up: the lamp gone, sky and trees as around it
    nodes_mod.add_paint_layer(doc, doc.rootNode(), "Cleaned", cleaned)
    followed = landscape.follow_canvas(doc, lamp_scene)
    group = next(n for n in doc.rootNode().childNodes() if n.name() == "Atelier landscape masks")
    sky_layer = next(c for c in group.childNodes() if c.name() == "Mask: sky")
    out["follow"] = {"version": followed.version,
                     "lamp_in_sky": followed.masks["sky"].pixelColor(155, 40).red(),
                     "lamp_on_trees": followed.masks["sky"].pixelColor(155, 90).red(),
                     "layer": bytes(sky_layer.pixelData(155, 40, 1, 1))[3],
                     "sky": followed.masks["sky"].pixelColor(60, 40).red()}
    doc.close()

    # a new sky first, then the cable cleaned: the clean up's layer lands on top of the new sky
    # (filled with the old sky along the cable); the preview takes it under itself and the new
    # sky covers where the cable was
    doc = _doc("landscape-clean-after-sky")
    cable_scene = landscape.Scene((0, 0, W, H), {"sky": landscape._refined_sky(_picture(),
                                                                               _band(0, 70))},
                                  _krita.projection(doc).copy(0, 0, W, H))
    landscape.show_masks(doc, cable_scene)
    landscape.set_masks_visible(doc, False)
    orange = _QImage(60, 30, _QImage.Format_ARGB32)
    orange.fill(_QColor(240, 140, 60))
    new_sky = lambda sc: landscape.area_image(sc, "sky", landscape.placed_photo(sc, "sky", orange))  # noqa: E731
    landscape.apply(doc, cable_scene, {}, sky=new_sky(cable_scene))
    before = _rgb(doc, 100, 35)
    cleaned = _picture()
    for y in (35, 36):
        for x in range(W):
            cleaned.setPixelColor(x, y, _QColor(*SKY))  # MAT's fill: the old sky
    nodes_mod.add_paint_layer(doc, doc.rootNode(), "Cleaned · Photo", cleaned,
                              above=doc.rootNode().childNodes()[-1])
    out["clean_after_sky_top_before"] = _top(doc)
    followed = landscape.follow_canvas(doc, cable_scene)
    landscape.apply(doc, followed, {}, sky=new_sky(followed))
    out["clean_after_sky"] = {"cable_before": before, "cable": _rgb(doc, 100, 35),
                              "sky": _rgb(doc, 100, 20), "top": _top(doc)}
    doc.close()

    # Klein's new sky keeps the cables it was shown: where the analysis found a cable in the
    # sky, the new sky is filled from the new sky around it (reported on a real photo)
    gaps_scene = landscape._scene(_picture(), {"sky": [_band(0, 70)]}, {}, W, H)
    gaps = gaps_scene.extra.get("sky_gaps")
    kleined = _QImage(W, H, _QImage.Format_ARGB32)
    kleined.fill(_QColor(240, 140, 60))
    for x in range(W):
        for y in (35, 36):
            kleined.setPixelColor(x, y, _QColor(*CABLE))  # Klein drew the cable again
    cut = landscape.area_image(gaps_scene, "sky", kleined)
    out["klein_cable"] = {"gap": gaps.pixelColor(100, 35).red() if gaps else None,
                          "no_gap": gaps.pixelColor(100, 20).red() if gaps else None,
                          "cable": list(_QColor(cut.pixel(100, 35)).getRgb()[:3]),
                          "sky": list(_QColor(cut.pixel(100, 20)).getRgb()[:3])}

    doc = _doc("landscape-discard")
    landscape.show_masks(doc, scene)
    landscape.apply(doc, scene, {"water": {"hue": 60}})
    out["discard"] = [landscape.discard(doc), landscape.discard(doc), _top(doc),
                      _rgb(doc, *points["water"])]
    doc.close()
    return out


def __main__(args):
    try:
        result = {"ok": True, **build()}
    except Exception:  # noqa: BLE001 - reported to the test
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
