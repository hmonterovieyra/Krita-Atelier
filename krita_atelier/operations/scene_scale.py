"""Size from the scene: SAM 3.1 finds the things of known height in the photo (workbench.scale)
and their boxes give how many pixels a metre measures where an added object stands.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..vision import detect, segment
from ..workbench import scale
from . import _krita, preview

LIMIT = 20  # instances of each reference kind


def measure(doc, engine=None, settings=None):
    """(SceneScale or None, the references it rests on) for the visible picture, marks and the
    Detect preview hidden."""
    engine, settings = _krita.defaults(engine, settings)
    with preview.hidden(doc):
        canvas = detect._canvas(doc)
    with _krita.scratch() as folder:
        image, _size = segment.upload_canvas(engine, canvas, folder, "scale")
    found = detect.segment_concepts(engine, image, list(scale.REFERENCES),
                                    (doc.width(), doc.height()), settings.timeout, limit=LIMIT)
    refs = [scale.Reference(concept, obj.bbox) for concept, objects in found.items()
            for obj in objects]
    refs = scale.usable(refs, doc.width(), doc.height())
    return scale.fit(refs), refs
