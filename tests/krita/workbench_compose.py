"""Headless check (run with scripts/krita-headless.sh): build a small document with the
workbench adapter (compose_object + add_refine_layer), save .kra + PNG into $ATELIER_OUT_DIR
and write the observed layer tree as JSON to $ATELIER_RESULT."""
import json
import os
import traceback


def describe(node):
    info = {
        "name": node.name(),
        "type": node.type(),
        "blend": node.blendingMode(),
        "opacity": node.opacity(),
        "inherit_alpha": node.inheritAlpha(),
        "children": [describe(child) for child in node.childNodes()],
    }
    if node.type() == "filtermask":
        info["filter"] = node.filter().name()
    return info


def build(out_dir):
    from krita import Krita
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QColor, QImage

    from krita_atelier.workbench import compose, nodes
    from krita_atelier.workbench.options import ComposeOptions

    doc = Krita.instance().createDocument(160, 120, "atelier-it", "RGBA", "U8", "", 300.0)
    root = doc.rootNode()
    for default_layer in root.childNodes():  # createDocument adds its own layer
        default_layer.remove()
    background = QImage(160, 120, QImage.Format_ARGB32)
    background.fill(QColor(200, 180, 150))
    bg = nodes.add_paint_layer(doc, root, "Background", background, 0, 0)

    obj = QImage(50, 80, QImage.Format_ARGB32)  # transparent margin around an opaque bbox
    obj.fill(Qt.transparent)
    for y in range(10, 70):
        for x in range(5, 45):
            obj.setPixelColor(x, y, QColor(90, 60, 30, 255))
    group = compose.compose_object(doc, obj, bbox=(5, 10, 40, 60), target_height=60,
                                   feet_x=80, feet_y=100, name="Ferret",
                                   options=ComposeOptions(light_from="right"), above=bg)

    patch = QImage(40, 30, QImage.Format_ARGB32)
    patch.fill(QColor(120, 90, 60))
    mask = QImage(40, 30, QImage.Format_Grayscale8)
    mask.fill(255)
    compose.add_refine_layer(doc, patch, mask, x=60, y=50)

    kra = os.path.join(out_dir, "it.kra")
    png = os.path.join(out_dir, "it.png")
    nodes.save_document(doc, kra, png)
    tree = describe(doc.rootNode())
    doc.close()

    reopened = nodes.open_document(kra)
    reopened_names = [n.name() for n in reopened.rootNode().childNodes()]
    reopened.close()
    exported = QImage(png)
    return {
        "ok": True,
        "group": group.name(),
        "tree": tree,
        "kra_exists": os.path.isfile(kra),
        "png_exists": os.path.isfile(png),
        "png_size": [exported.width(), exported.height()],
        # canvas corner (background), object (above the refine patch), refine patch area
        "pixels": {name: list(exported.pixelColor(x, y).getRgb()[:3])
                   for name, (x, y) in {"corner": (2, 2), "object": (80, 45),
                                        "refine": (65, 55)}.items()},
        "reopened_top_level": reopened_names,
        "gray_bytes_len": len(nodes.gray_bytes(QImage(13, 3, QImage.Format_Grayscale8))),
        "bgra_bytes_len": len(nodes.bgra_bytes(QImage(13, 3, QImage.Format_ARGB32))),
    }


def lights():
    """The cast shadow's extent, the rim's lit pixel and the exposure filter for each light."""
    from krita import Krita
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QColor, QImage

    from krita_atelier.workbench import compose, nodes
    from krita_atelier.workbench.geometry import LIGHT_SIDES
    from krita_atelier.workbench.options import ComposeOptions

    out = {}
    for side in LIGHT_SIDES:
        doc = Krita.instance().createDocument(200, 160, f"light-{side}", "RGBA", "U8", "", 72.0)
        for node in doc.rootNode().childNodes():
            node.remove()
        obj = QImage(40, 60, QImage.Format_ARGB32)
        obj.fill(QColor(90, 60, 30, 255))
        group = compose.compose_object(doc, obj, bbox=(0, 0, 40, 60), target_height=60,
                                       feet_x=100, feet_y=110, name="Thing",
                                       options=ComposeOptions(light_from=side, cast_blur=0))
        layers = {child.name(): child for child in group.childNodes()}
        cast = layers["Cast shadow"]
        alpha = bytes(cast.pixelData(0, 0, 200, 160))[3::4]
        rows = [y for y in range(160) if any(alpha[y * 200:(y + 1) * 200])]
        rim = layers["Lamp rim light"]
        rim_alpha = bytes(rim.pixelData(0, 0, 200, 160))[3::4]
        thing = layers["Thing"]
        exposure = next((m for m in thing.childNodes() if m.name() == "Match scene exposure"),
                        None)
        out[side] = {
            "cast_rows": [rows[0], rows[-1]] if rows else None,
            "rim": {"left": rim_alpha[80 * 200 + 81], "right": rim_alpha[80 * 200 + 118],
                    "top": rim_alpha[51 * 200 + 100], "bottom": rim_alpha[108 * 200 + 100],
                    "middle": rim_alpha[80 * 200 + 100]},
            "exposure_v": exposure.filter().configuration().property("v") if exposure else None}
        doc.close()
    return out


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
        result["lights"] = lights()
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f)
