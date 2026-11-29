"""Headless end-to-end check (run with scripts/krita-headless.sh): `generate` on a 512x512
document against the real ComfyUI, writing the observed layer to $ATELIER_RESULT."""
import json
import os
import traceback


def build():
    from krita import Krita
    from krita_atelier.comfyui.client import ComfyClient
    from krita_atelier.operations.generate import generate
    from krita_atelier.operations.jobs import DEFAULT_CHECKPOINT, OperationSettings

    doc = Krita.instance().createDocument(512, 512, "real-it", "RGBA", "U8", "", 300.0)
    settings = OperationSettings(checkpoint=os.environ.get("ATELIER_CHECKPOINT", DEFAULT_CHECKPOINT),
                                 steps=4)
    result = generate(doc, "a red apple on a wooden table", seed=1, engine=ComfyClient(),
                      settings=settings)
    data = bytes(result.layer.pixelData(0, 0, 512, 512))
    alpha = data[3::4]
    out = {"ok": True, "layer": result.layer.name(),
           "top_level": [n.name() for n in doc.rootNode().childNodes()],
           "opaque_pixels": sum(1 for a in alpha if a), "distinct_colors": len(set(data[0::40])),
           "warnings": result.warnings}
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
