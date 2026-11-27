"""Headless check (run with scripts/krita-headless.sh): several images in one document. Each layer
the plugin adds is tagged with the image it came from, and one image can be consolidated into a
"Final image" layer with only its own changes."""
import json
import os
import traceback

from operations_fake import new_document


def _layer(doc, name, rgba, visible=True):
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    img = QImage(doc.width(), doc.height(), QImage.Format_ARGB32)
    img.fill(QColor(*rgba))
    node = nodes.add_paint_layer(doc, doc.rootNode(), name, img,
                                 above=doc.rootNode().childNodes()[-1])
    node.setVisible(visible)
    return node


def _rgb(node_or_doc, x=5, y=5):
    if hasattr(node_or_doc, "pixelData"):
        data = bytes(node_or_doc.pixelData(x, y, 1, 1))
    else:
        node_or_doc.refreshProjection()
        data = bytes(node_or_doc.pixelData(x, y, 1, 1))
    return list(data[:3][::-1])


def build(out_dir):
    from krita_atelier.operations import mark, sources
    res = {"ok": True}
    doc = new_document("two-images", 60, 40)  # "Background": the first image
    photo2 = _layer(doc, "foto dos", (0, 0, 200), visible=False)
    res["sources_start"] = sources.visible_sources(doc)

    # a job adds layers: they are tagged with the visible image
    before = sources.snapshot(doc)
    _layer(doc, "Removed object", (200, 0, 0))
    mark.ensure_mark(doc, "remove")  # a mark is never tagged
    res["tagged"] = sources.tag_new(doc, before)
    res["names_after_first"] = [n.name() for n in doc.rootNode().childNodes()]

    # the second image is worked on while the first is hidden
    for node in doc.rootNode().childNodes():
        if node.name() in ("Background", "Removed object · Background"):
            node.setVisible(False)
    photo2.setVisible(True)
    res["sources_second"] = sources.visible_sources(doc)
    before = sources.snapshot(doc)
    _layer(doc, "Technique: Goya", (0, 150, 0))
    sources.tag_new(doc, before)
    # a derived layer alone still says which image it belongs to
    photo2.setVisible(False)
    res["sources_from_tag"] = sources.visible_sources(doc)
    photo2.setVisible(True)
    res["images"] = sources.image_sources(doc)

    # both images visible: the new layer carries both
    for node in doc.rootNode().childNodes():
        if node.name() == "Background":
            node.setVisible(True)
    before = sources.snapshot(doc)
    _layer(doc, "Swapped face", (90, 90, 90), visible=False)
    res["both"] = sources.tag_new(doc, before)

    # consolidating one image keeps the others out and hides its own layers
    for node in doc.rootNode().childNodes():
        if node.name() == "Removed object · Background":
            node.setVisible(True)
    final = sources.consolidate(doc, "Background")
    names = {n.name(): n for n in doc.rootNode().childNodes()}
    res["final"] = {"name": final.name(), "top": doc.rootNode().childNodes()[-1].name(),
                    "pixel": _rgb(final),  # the red removal over the background, no Goya green
                    "background_visible": names["Background"].visible(),
                    "removed_visible": names["Removed object · Background"].visible(),
                    "goya_visible": names["Technique: Goya · foto dos"].visible(),
                    "photo2_visible": names["foto dos"].visible()}
    res["final_again"] = [n.name() for n in doc.rootNode().childNodes()].count(final.name())
    sources.consolidate(doc, "Background")  # again: the previous final is replaced
    res["final_count"] = [n.name() for n in doc.rootNode().childNodes()].count("Final image · Background")
    res["unknown"] = _error(lambda: sources.consolidate(doc, "nope"))
    doc.close()
    res["flat"] = _flat()
    res["flat_all"] = _flat_all()
    return res


def _flat_all():
    """Flatten completely: one layer with everything the screen shows (the plugin's previews
    included), without its marks, masks and points; hidden layers and the helpers are gone."""
    from krita_atelier.operations import mark, mask_points, sources
    out = {}
    doc = new_document("flat-all", 60, 40)
    _layer(doc, "hidden photo", (0, 0, 200), visible=False)
    _layer(doc, "Removed object", (200, 0, 0))
    group = doc.createGroupLayer("Atelier landscape")  # a live preview: part of what is seen
    doc.rootNode().addChildNode(group, doc.rootNode().childNodes()[-1])
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    half = QImage(30, 40, QImage.Format_ARGB32)
    half.fill(QColor(0, 150, 0))
    nodes.add_paint_layer(doc, group, "New sky", half)
    mark.ensure_mark(doc, "remove")
    mask_points.ensure_layer(doc)
    layer = sources.flatten_all(doc)
    out["layers"] = [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]
    out["name"] = layer.name()
    out["left"], out["right"] = _rgb(layer, 5, 5), _rgb(layer, 50, 5)
    out["size"] = [layer.bounds().width(), layer.bounds().height()]
    out["sources"] = sources.visible_sources(doc)
    layer.setVisible(False)
    out["nothing"] = _error(lambda: sources.flatten_all(doc))
    doc.close()
    return out


def _flat():
    """Flatten what is visible: a "Flat image" layer under the plugin's helpers, made of what the
    screen shows without them; every layer that went into it is hidden, never deleted."""
    from krita_atelier.operations import mark, mask_points, sources
    out = {}
    doc = new_document("flat", 60, 40)
    hidden = _layer(doc, "hidden photo", (0, 0, 200), visible=False)
    _layer(doc, "Removed object", (200, 0, 0))
    mark.ensure_mark(doc, "remove")  # cyan-ish helpers on screen, never in the flat image
    mask_points.ensure_layer(doc)
    flat = sources.flatten_visible(doc)
    names = [n.name() for n in doc.rootNode().childNodes()]
    by_name = {n.name(): n for n in doc.rootNode().childNodes()}
    out["first"] = {"name": flat.name(), "pixel": _rgb(flat), "names": names,
                    "visible": [n for n in names if by_name[n].visible()],
                    "hidden_untouched": not hidden.visible(),
                    "sources": sources.visible_sources(doc)}
    _layer(doc, "Technique: Goya", (0, 150, 0))
    again = sources.flatten_visible(doc)  # step by step: a new flat of what is seen now
    out["second"] = {"name": again.name(), "pixel": _rgb(again),
                     "first_visible": flat.visible()}
    for node in doc.rootNode().childNodes():
        if not node.name().startswith("Atelier"):
            node.setVisible(False)
    out["nothing"] = _error(lambda: sources.flatten_visible(doc))
    doc.close()
    return out


def _error(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__}: {exc}"
    return None


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
