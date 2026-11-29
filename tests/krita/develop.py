"""Headless check (run with scripts/krita-headless.sh): Develop builds live filter layers in one
pass-through group, at 8 and 16 bits, and replaces or removes it."""
import json
import os
import traceback

XS = (10, 40, 128, 220, 250)


def _gradient_doc(depth):
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(256, 8, f"develop-{depth}", "RGBA", depth, "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    image = QImage(256, 8, QImage.Format_ARGB32)
    for x in range(256):
        for y in range(8):
            image.setPixelColor(x, y, QColor(x, x, max(0, x - 40)))
    nodes.add_paint_layer(doc, doc.rootNode(), "Photo", image)
    return doc


def _row(doc):
    from PyQt5.QtGui import QColor
    doc.refreshProjection()
    doc.waitForDone()
    return [list(QColor(doc.projection(x, 4, 1, 1).pixel(0, 0)).getRgb()[:3]) for x in XS]


def _stack(doc):
    out = []
    for node in doc.rootNode().childNodes():
        if node.type() == "selectionmask":
            continue
        entry = {"name": node.name(), "type": node.type()}
        if node.type() == "grouplayer":
            entry["pass_through"] = node.passThroughMode()
            entry["children"] = [[child.name(), child.type(), child.filter().name()]
                                 for child in node.childNodes()]
            entry["shown"] = [child.name() for child in node.childNodes() if child.visible()]
            entry["ids"] = [str(child.uniqueId()) for child in node.childNodes()]
        out.append(entry)
    return out


def _single(depth, **controls):
    from krita_atelier.imaging import tone
    from krita_atelier.operations import develop
    doc = _gradient_doc(depth)
    try:
        names = develop.apply(doc, tone.Develop(**controls))
        return {"names": names, "row": _row(doc)}
    finally:
        doc.close()


def _depth(depth):
    from krita_atelier.imaging import tone
    from krita_atelier.operations import develop
    doc = _gradient_doc(depth)
    out = {"before": _row(doc)}
    out["auto"] = develop.analyze(doc).__dict__
    names = develop.apply(doc, tone.Develop(brightness=20, contrast=20, shadows=60, highlights=60, detail=40,
                                            local_contrast=30, vibrance=30))
    out["names"] = names
    out["stack"] = _stack(doc)
    out["after"] = _row(doc)
    out["live_names"] = develop.apply(doc, tone.Develop(shadows=40))
    out["live"] = _stack(doc)
    out["live_row"] = _row(doc)
    out["neutral_names"] = develop.apply(doc, tone.Develop())
    out["neutral"] = _stack(doc)
    out["neutral_row"] = _row(doc)
    out["removed"] = develop.remove(doc)
    out["after_remove"] = _stack(doc)
    out["removed_again"] = develop.remove(doc)
    out["neutral_builds_nothing"] = develop.apply(doc, tone.Develop())
    out["still_empty"] = _stack(doc)
    doc.close()
    out["shadows"] = _single(depth, shadows=80)
    out["highlights"] = _single(depth, highlights=80)
    out["vibrance"] = _single(depth, vibrance=80)
    out["zone"] = _zoned(depth)
    return out


def _zoned(depth):
    """Develop limited to a zone: the left half of the gradient (x < 128)."""
    from krita_atelier.imaging import tone
    from krita_atelier.operations import develop
    doc = _gradient_doc(depth)
    zone = bytes(255 if x < 128 else 0 for _y in range(8) for x in range(256))
    try:
        out = {"before": _row(doc)}
        out["names"] = develop.apply(doc, tone.Develop(brightness=60, shadows=80), zone=zone,
                                     rebuild=True)
        out["zoned"] = _row(doc)
        develop.apply(doc, tone.Develop(brightness=80, shadows=80))  # a slider moves: still zoned
        out["live"] = _row(doc)
        develop.apply(doc, tone.Develop(brightness=80, shadows=80), zone=None, rebuild=True)
        out["whole"] = _row(doc)
        out["groups"] = [n.name() for n in doc.rootNode().childNodes() if n.type() == "grouplayer"]
        return out
    finally:
        doc.close()


def __main__(args):
    result = {"ok": True}
    try:
        for depth in ("U8", "U16"):
            result[depth] = _depth(depth)
    except Exception:  # noqa: BLE001 - reported to the test
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
