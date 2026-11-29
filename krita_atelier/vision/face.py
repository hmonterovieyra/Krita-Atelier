"""Face crops for identity references (plus-face IP-Adapter on SDXL).

The vision analysis returns each face as a normalized box; this module turns that box into a square,
face-centred crop of the reference photo, which is what the plus-face adapter reads best.

Requires PyQt5 (QImage); it does not need Krita.
"""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage

FACE_SIZE = 512
MARGIN = 0.35  # grow the box by this fraction of its long side, keeping hair and jaw
MIN_SIDE = 32


def _load(source):
    image = source if isinstance(source, QImage) else QImage(str(source))
    if image.isNull():
        raise ValueError(f"could not read the reference image: {source!r}")
    return image


def _square(image, left, top, side, size):
    width, height = image.width(), image.height()
    side = max(MIN_SIDE, min(int(side), width, height))
    left = max(0, min(width - side, int(left)))
    top = max(0, min(height - side, int(top)))
    crop = image.copy(left, top, side, side)
    return crop.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def crop(source, bbox, size=FACE_SIZE, margin=MARGIN):
    """Square crop of `source` around a normalized (x, y, width, height) face box, at `size`."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise ValueError(f"a face box is (x, y, width, height), got {bbox!r}")
    x, y, width, height = (float(value) for value in bbox)
    if width <= 0 or height <= 0:
        raise ValueError(f"a face box needs a positive size, got {bbox!r}")
    image = _load(source)
    center_x = (x + width / 2) * image.width()
    center_y = (y + height / 2) * image.height()
    long_side = max(width * image.width(), height * image.height())
    side = long_side * (1 + 2 * margin)
    return _square(image, center_x - side / 2, center_y - side / 2, side, size)


def center(source, size=FACE_SIZE, fraction=0.7):
    """Central square crop, for a face the analysis saw but did not box."""
    image = _load(source)
    side = min(image.width(), image.height()) * fraction
    return _square(image, (image.width() - side) / 2, (image.height() - side) / 2, side, size)


def crop_from_analysis(analysis, source=None, size=FACE_SIZE):
    """Crop the first face of a `vision.analyze.ReferenceAnalysis`; ValueError when it saw none."""
    faces = analysis.data.get("faces") or []
    if not faces:
        raise ValueError("no face was detected in this reference; try a clearer, front-facing photo")
    image = source or analysis.path
    if not image:
        raise ValueError("the analysis has no image to crop the face from")
    box = faces[0].get("bbox")
    return crop(image, box, size=size) if box else center(image, size=size)
