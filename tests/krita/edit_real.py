"""Headless end-to-end check (run with scripts/krita-headless.sh): the Klein `edit` on a small
painted document against the real ComfyUI; writes the observed layer to $ATELIER_RESULT and the
edited image to $ATELIER_OUT_DIR/edited.png."""
import json
import os
import traceback


def build():
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage, QPainter
    from krita_atelier.comfyui.client import ComfyClient
    from krita_atelier.operations.klein_edit import edit
    from krita_atelier.workbench import nodes

    doc = Krita.instance().createDocument(640, 480, "edit-real-it", "RGBA", "U8", "", 300.0)
    picture = QImage(640, 480, QImage.Format_ARGB32)
    picture.fill(QColor(120, 170, 230))  # sky
    painter = QPainter(picture)
    painter.fillRect(0, 330, 640, 150, QColor(70, 140, 60))  # meadow
    painter.setBrush(QColor(250, 210, 60))
    painter.drawEllipse(470, 60, 90, 90)  # sun
    painter.setBrush(QColor(150, 80, 40))
    painter.drawRect(150, 220, 160, 120)  # a house
    painter.end()
    nodes.add_paint_layer(doc, doc.rootNode(), "Drawing", picture)
    doc.refreshProjection()
    result = edit(doc, "make it a detailed watercolor painting of a cottage in a meadow", seed=3,
                  engine=ComfyClient())
    out_dir = os.environ.get("ATELIER_OUT_DIR", "/tmp")
    data = bytes(result.layer.pixelData(0, 0, 640, 480))
    QImage(data, 640, 480, QImage.Format_ARGB32).save(os.path.join(out_dir, "edited.png"))
    out = {"ok": True, "layer": result.layer.name(),
           "top_level": [n.name() for n in doc.rootNode().childNodes()],
           "opaque_pixels": sum(1 for a in data[3::4] if a), "distinct_colors": len(set(data[0::40])),
           "recipe": result.recipe.operation, "warnings": result.warnings}
    doc.close()
    return out


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build()
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f)
