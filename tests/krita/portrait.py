"""Headless check (run with scripts/krita-headless.sh): Portrait finds faces and parts with the
fake engine, shows the parts as editable mask layers, previews every change only inside its part,
and applies the preview to the face or discards it."""
import json
import os
import traceback

from operations_fake import FAKE_COLORS, FakeEngine


def _rgb(doc, x, y):
    from PyQt5.QtGui import QColor
    doc.refreshProjection()
    doc.waitForDone()
    return list(QColor(doc.projection(x, y, 1, 1).pixel(0, 0)).getRgb()[:3])


def _box_mask(w, h, box):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(w, h, QImage.Format_Grayscale8)
    image.fill(QColor(0, 0, 0))
    x0, y0, bw, bh = box
    for y in range(y0, y0 + bh):
        for x in range(x0, x0 + bw):
            image.setPixelColor(x, y, QColor(255, 255, 255))
    return image


def _doc(name, w, h):
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(w, h, name, "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(QColor(170, 120, 100))
    nodes.add_paint_layer(doc, doc.rootNode(), "Photo", image)
    return doc


def _top(doc):
    return [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]


def build():
    from PyQt5.QtCore import QByteArray
    from krita_atelier.operations import _krita, jobs, portrait
    from krita_atelier.workbench import face_parts as fp
    out = {}
    settings = jobs.OperationSettings()

    # with the fake SAM a face is the middle box of the picture; its parts the middle of the crop
    doc = _doc("portrait-find", 400, 400)
    faces = portrait.analyze(doc, FakeEngine(), settings)
    out["faces"] = [[f.number, list(f.box), f.eligible, mask.width()] for f, mask in faces]
    small = _doc("portrait-small", 200, 200)
    out["small"] = [[f.number, f.eligible] for f, _ in portrait.analyze(small, FakeEngine(),
                                                                        settings)]
    small.close()
    parts = portrait.find_parts(doc, faces[0][0], FakeEngine(), settings)
    out["found"] = sorted(parts.masks)
    out["rect"] = list(parts.rect)
    out["mask_sizes"] = sorted({(m.width(), m.height()) for m in parts.masks.values()})
    out["original"] = [parts.original.width(), parts.original.height()]
    out["skin_rgb"] = list(parts.skin_rgb) if parts.skin_rgb else None
    # with Krita Atelier's face parser in ComfyUI the parts come from its class map (the fake
    # parser has the lips the fake SAM puts out of their zone); without it, SAM as above
    parsing = FakeEngine()
    parsing.nodes = {"AtelierFaceParse"}
    parsed = portrait.find_parts(doc, faces[0][0], parsing, settings)
    out["parsed_found"] = sorted(parsed.masks)
    out["parsed_graphs"] = [g["types"] for g in parsing.graphs if "AtelierFaceParse" in g["types"]] != []
    eyes = parsed.masks.get("eyes")
    out["parsed_eye"] = None if eyes is None else [
        eyes.pixelColor(eyes.width() // 2, eyes.height() // 2).red(),  # between the eyes: no
        max(eyes.pixelColor(x, y).red() for x in range(eyes.width()) for y in range(eyes.height()))]
    # a parser that sees no eyes (a face cut by the frame): SAM's eyes are not kept either (on a
    # real photo SAM drew "lips" around an eye where the mouth was out of the picture)
    blind = FakeEngine()
    blind.nodes = {"AtelierFaceParse"}
    blind.face_labels = {c: box for c, box in blind.face_labels.items() if c not in (4, 5)}
    out["parsed_no_eyes"] = sorted(portrait.find_parts(doc, faces[0][0], blind, settings).masks)
    doc.close()

    # known parts: eyes in a top band, lips in a bottom band, skin around them
    doc = _doc("portrait-live", 300, 300)
    face = fp.Face(1, (50, 50, 200, 200), True)
    rect = (50, 50, 200, 200)
    masks = {"eyes": _box_mask(200, 200, (40, 50, 120, 30)),
             "lips": _box_mask(200, 200, (60, 150, 80, 20)),
             "skin": _box_mask(200, 200, (0, 100, 200, 40))}
    live = portrait.Parts(face, rect, masks, _krita.projection(doc).copy(*rect),
                          skin_rgb=(170, 120, 100), lips_rgb=(170, 120, 100))
    points = {"eyes": (150, 115), "lips": (150, 210), "skin": (60, 170), "outside": (10, 10)}
    out["before"] = {k: _rgb(doc, *p) for k, p in points.items()}

    # the masks: one coloured layer per part, every part, on top
    group = portrait.show_masks(doc, live)
    out["masks"] = {"top": _top(doc), "layers": [c.name() for c in group.childNodes()],
                    "eyes_colour": _rgb(doc, *points["eyes"]),
                    "opacity": sorted({c.opacity() for c in group.childNodes()})}
    out["masks_hidden"] = [portrait.set_masks_visible(doc, 1, False), _rgb(doc, *points["eyes"])]

    out["shown"] = portrait.apply(doc, live, {"eyes": {"brightness": 80},
                                              "lips": {"saturation": 80},
                                              "skin": {"warmth": 100}})
    from PyQt5.QtGui import QColor as _RC
    doc.waitForDone()  # what the canvas shows, read before anything forces a refresh
    out["live_eyes"] = list(_RC(doc.projection(*points["eyes"], 1, 1).pixel(0, 0)).getRgb()[:3])
    out["after"] = {k: _rgb(doc, *p) for k, p in points.items()}
    out["masks_stay_on_top"] = _top(doc)
    preview = portrait.find_group(doc, 1)
    out["group"] = {"name": preview.name(), "pass_through": preview.passThroughMode(),
                    "layers": [c.name() for c in preview.childNodes()],
                    "ids": [str(c.uniqueId()) for c in preview.childNodes()]}
    out["live_shown"] = portrait.apply(doc, live, {"eyes": {"sharpness": 50}})
    out["live_ids"] = [str(c.uniqueId()) for c in portrait.find_group(doc, 1).childNodes()]
    out["tone_shown"] = portrait.apply(doc, live, {}, tone=(9, "neutral", 80))
    out["tone"] = {k: _rgb(doc, *p) for k, p in points.items()}
    out["lips_shown"] = portrait.apply(doc, live, {}, lips=("red", 100))
    out["lips"] = {k: _rgb(doc, *p) for k, p in points.items()}

    # realistic: the fake Klein paints one flat colour, which the skin's pixels take
    klein = FakeEngine()
    gains = portrait.realistic_gains(doc, live, 6, "warm", seed=3, engine=klein,
                                     settings=settings)
    realistic = portrait.realistic_image(live, gains)
    out["realistic"] = {"size": [realistic.width(), realistic.height()],
                        "prompt": klein.graphs[-1]["prompts"][0],
                        "inside_alpha": realistic.pixelColor(10, 120).alpha(),
                        "outside_alpha": realistic.pixelColor(10, 10).alpha()}
    out["real_shown"] = portrait.apply(doc, live, {}, tone=(6, "warm", 100), realistic=realistic)
    out["real"] = {k: _rgb(doc, *p) for k, p in points.items()}
    out["fake_klein"] = list(FAKE_COLORS["generate"])

    # compare: the photo without the preview while pressed
    portrait.apply(doc, live, {"eyes": {"brightness": 80}})
    out["compare"] = [portrait.compare(doc, 1, True), _rgb(doc, *points["eyes"])]
    portrait.compare(doc, 1, False)
    out["compare_back"] = _rgb(doc, *points["eyes"])

    # the user erases the eyes' mask and paints the lower lip: read back, the preview follows
    group = portrait.show_masks(doc, live)
    layers = {c.name(): c for c in group.childNodes()}
    x, y, w, h = rect
    layers["Mask: eyes"].setPixelData(QByteArray(bytes(4 * w * h)), x, y, w, h)
    lips_layer = layers["Mask: lips"]
    painted = bytearray(lips_layer.pixelData(x, y, w, h))
    for yy in range(170, 185):  # a lower lip under the one SAM found
        for xx in range(60, 140):
            painted[4 * (yy * w + xx) + 3] = 255
    lips_layer.setPixelData(QByteArray(bytes(painted)), x, y, w, h)
    edited = portrait.read_masks(doc, live)
    out["edited"] = {"parts": sorted(edited.masks), "version": edited.version,
                     "lower_lip": edited.masks["lips"].pixelColor(100, 178).red()}
    portrait.set_masks_visible(doc, 1, False)
    out["edited_shown"] = portrait.apply(doc, edited, {"eyes": {"brightness": 80},
                                                       "lips": {"brightness": 80}})
    out["edited_layers"] = [c.name() for c in portrait.find_group(doc, 1).childNodes()]
    out["edited_px"] = {"eyes": _rgb(doc, *points["eyes"]), "lower_lip": _rgb(doc, 150, 228)}

    # apply to the face: one layer, the preview and the masks gone, the retouch kept
    retouched = portrait.commit(doc, edited)
    out["commit"] = {"layer": retouched.name(), "top": _top(doc),
                     "lower_lip": _rgb(doc, 150, 228), "outside": _rgb(doc, *points["outside"])}
    out["after_commit_discard"] = portrait.discard(doc, 1)
    doc.close()

    doc = _doc("portrait-discard", 300, 300)
    live = portrait.Parts(face, rect, masks, _krita.projection(doc).copy(*rect),
                          skin_rgb=(170, 120, 100), lips_rgb=(170, 120, 100))
    portrait.show_masks(doc, live)
    portrait.apply(doc, live, {"eyes": {"brightness": 80}})
    out["discard"] = [portrait.discard(doc, 1), portrait.discard(doc, 1), _top(doc),
                      _rgb(doc, *points["eyes"])]
    doc.close()

    # a dark mole on the cheek, painted on the heal mask; a dark circle under the eyes
    doc = _doc("portrait-heal", 300, 300)
    from PyQt5.QtGui import QColor
    photo = doc.rootNode().childNodes()[0]
    mole = bytearray(photo.pixelData(140, 180, 10, 10))
    for i in range(0, len(mole), 4):
        mole[i:i + 3] = bytes((40, 50, 80))  # BGR: a dark brown spot
    photo.setPixelData(QByteArray(bytes(mole)), 140, 180, 10, 10)
    circle = bytearray(photo.pixelData(90, 135, 120, 15))
    for i in range(0, len(circle), 4):
        circle[i:i + 3] = bytes((105, 80, 120))  # BGR: a darker, bluish band under the eyes
    photo.setPixelData(QByteArray(bytes(circle)), 90, 135, 120, 15)
    out["mole_before"] = _rgb(doc, 145, 185)
    heal_masks = dict(masks, under_eyes=_box_mask(200, 200, (40, 85, 120, 15)))
    healing = portrait.Parts(face, rect, heal_masks, _krita.projection(doc).copy(*rect),
                             skin_rgb=(170, 120, 100), lips_rgb=(170, 120, 100))
    group = portrait.show_masks(doc, healing)
    layers = {c.name(): c for c in group.childNodes()}
    heal = layers["Mask: heal"]
    out["heal_empty"] = not any(bytes(heal.pixelData(x, y, w, h))[3::4])
    stroke = bytearray(heal.pixelData(x, y, w, h))
    for yy in range(128, 142):  # the user's stroke over the mole (rect coordinates)
        for xx in range(88, 102):
            stroke[4 * (yy * w + xx) + 3] = 255
    heal.setPixelData(QByteArray(bytes(stroke)), x, y, w, h)
    healing = portrait.read_masks(doc, healing)
    portrait.set_masks_visible(doc, 1, False)
    out["heal_shown"] = portrait.apply(doc, healing, {"under_eyes": {"reduce": 100}})
    out["heal_layers"] = [c.name() for c in portrait.find_group(doc, 1).childNodes()]
    out["healed"] = {"mole": _rgb(doc, 145, 185), "under_eye": _rgb(doc, 150, 142),
                     "cheek": _rgb(doc, 120, 230)}
    retouched = portrait.commit(doc, healing)
    out["heal_commit"] = {"top": _top(doc), "mole": _rgb(doc, 145, 185)}
    doc.close()

    # the hairline: dark hair above row 80, skin below; SAM's skin starts 8 rows lower
    doc = _doc("portrait-hairline", 300, 300)
    photo = doc.rootNode().childNodes()[0]
    hair = bytearray(photo.pixelData(0, 0, 300, 80))
    for i in range(0, len(hair), 4):
        hair[i:i + 3] = bytes((40, 45, 55))
    photo.setPixelData(QByteArray(bytes(hair)), 0, 0, 300, 80)
    line = portrait.Parts(face, rect, {"skin": _box_mask(200, 200, (0, 38, 200, 162))},
                          _krita.projection(doc).copy(*rect), skin_rgb=(170, 120, 100))
    hairline = {"hair": (150, 70), "gap": (150, 84), "skin": (150, 200)}
    out["hairline_before"] = {k: _rgb(doc, *p) for k, p in hairline.items()}
    portrait.apply(doc, line, {}, tone=(9, "neutral", 100))
    out["hairline"] = {k: _rgb(doc, *p) for k, p in hairline.items()}
    portrait.commit(doc, line)
    out["hairline_commit"] = {k: _rgb(doc, *p) for k, p in hairline.items()}
    doc.close()
    return out


def __main__(args):
    try:
        result = {"ok": True, **build()}
    except Exception:  # noqa: BLE001 - reported to the test
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
