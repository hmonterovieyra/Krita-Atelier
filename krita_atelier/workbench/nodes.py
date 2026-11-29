"""Thin helpers over Krita's Python API for building non-destructive layer stacks.

Requires Krita (krita) and PyQt5; import only from code running inside Krita.
"""
from krita import InfoObject, Krita, Selection
from PyQt5.QtGui import QColor, QImage


def _packed(img, bytes_per_pixel):
    """Raw pixel rows without the per-row padding QImage may add (stride > width * bpp)."""
    w, h, stride = img.width(), img.height(), img.bytesPerLine()
    ptr = img.constBits()
    ptr.setsize(img.byteCount())
    raw = bytes(ptr)
    row = w * bytes_per_pixel
    if stride == row:
        return raw[:row * h]
    return b"".join(raw[y * stride:y * stride + row] for y in range(h))


def bgra_bytes(img):
    """Pixel data for a Krita RGBA/U8 node (BGRA byte order, non-premultiplied)."""
    return _packed(img.convertToFormat(QImage.Format_ARGB32), 4)


def gray_bytes(img):
    """8-bit grayscale pixel data for masks (transparency/selection)."""
    return _packed(img.convertToFormat(QImage.Format_Grayscale8), 1)


def gray_image(data, width, height):
    """Grayscale8 QImage owning a copy of `data` (width * height bytes)."""
    return QImage(bytes(data), width, height, width, QImage.Format_Grayscale8).copy()


def mask_image(doc, area):
    """A document-sized Grayscale8 image from raw mask bytes."""
    return gray_image(area, doc.width(), doc.height())


def top_level(doc):
    """The document's own layers: the root's children, without the selection-mask pseudo node."""
    return [node for node in doc.rootNode().childNodes() if node.type() != "selectionmask"]


def solid(width, height, color):
    """A flat ARGB32 image of `color`, for the blend, vignette and effect layers."""
    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(QColor(*color))
    return image


def load_image(image):
    """Accept a QImage or a file path."""
    return image if isinstance(image, QImage) else QImage(str(image))


def style(node, blend=None, opacity=None, inherit_alpha=None):
    """Set blend mode (Krita id, e.g. "multiply"), opacity (0-255) and inherit alpha."""
    if blend is not None:
        node.setBlendingMode(blend)
    if opacity is not None:
        node.setOpacity(opacity)
    if inherit_alpha is not None:
        node.setInheritAlpha(inherit_alpha)
    return node


def add_paint_layer(doc, parent, name, image, x=0, y=0, above=None):
    """New paint layer under parent (stacked just above `above`, or at the bottom)."""
    image = load_image(image)
    node = doc.createNode(name, "paintlayer")
    node.setPixelData(bgra_bytes(image), x, y, image.width(), image.height())
    parent.addChildNode(node, above)
    return node


def add_group(doc, parent, name, above=None):
    group = doc.createGroupLayer(name)
    parent.addChildNode(group, above)
    return group


def configured_filter(name, properties=None):
    """A Krita filter (e.g. "gaussian blur", "colorbalance") with its properties set."""
    krita_filter = Krita.instance().filter(name)
    if krita_filter is None:
        raise ValueError(f"Krita filter not available: {name!r}")
    config = krita_filter.configuration()
    for key, value in (properties or {}).items():
        config.setProperty(key, value)
    krita_filter.setConfiguration(config)
    return krita_filter


def apply_filter(doc, node, name, properties=None, rect=None):
    """Apply a Krita filter destructively to the node's pixels (default: whole canvas)."""
    x, y, w, h = rect or (0, 0, doc.width(), doc.height())
    configured_filter(name, properties).apply(node, x, y, w, h)
    return node


def add_filter_mask(doc, node, mask_name, filter_name, properties=None, above=None):
    """Non-destructive filter mask on node (stays editable in Krita)."""
    mask = doc.createFilterMask(mask_name, configured_filter(filter_name, properties), node)
    node.addChildNode(mask, above)
    return mask


def add_filter_layer(doc, name, filter_name, properties=None, above=None, selection=None):
    """Top-level filter layer (applies to the image below it), above `above` when given."""
    layer = doc.createFilterLayer(name, configured_filter(filter_name, properties),
                                  selection or Selection())
    if layer is None:
        raise ValueError(f"Krita could not create a filter layer for {filter_name!r}")
    if above is not None:
        layer.remove()
        doc.rootNode().addChildNode(layer, above)
    return layer


def add_transparency_mask(doc, node, mask_name, mask_image, x=0, y=0):
    """Transparency mask on node painted from a grayscale image (white = visible)."""
    mask_image = load_image(mask_image)
    mask = doc.createTransparencyMask(mask_name)
    node.addChildNode(mask, None)
    mask.setPixelData(gray_bytes(mask_image), x, y, mask_image.width(), mask_image.height())
    return mask


def open_document(path):
    doc = Krita.instance().openDocument(str(path))
    if doc is None:
        raise IOError(f"Krita could not open {path}")
    return doc


def save_document(doc, kra_path=None, png_path=None):
    """Save the layered .kra (saveAs when a path is given) and export a flattened PNG."""
    doc.refreshProjection()
    doc.waitForDone()
    if kra_path is not None:
        doc.saveAs(str(kra_path))
    else:
        doc.save()
    doc.waitForDone()
    if png_path is not None:
        doc.setBatchmode(True)
        doc.exportImage(str(png_path), InfoObject())
        doc.waitForDone()
