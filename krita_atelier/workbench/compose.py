"""Krita-native compositing pipelines built from workbench helpers.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QRadialGradient,
                         QTransform)

from . import geometry, nodes
from .options import ComposeOptions


def _canvas(doc):
    img = QImage(doc.width(), doc.height(), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    return img


def _silhouette(src, rgb):
    sil = QImage(src.size(), QImage.Format_ARGB32_Premultiplied)
    sil.fill(Qt.transparent)
    p = QPainter(sil)
    p.drawImage(0, 0, src)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(sil.rect(), QColor(*rgb))
    p.end()
    return sil


def _cast_shadow_image(doc, obj, placement, feet_y, opts):
    img = _canvas(doc)
    matrix = geometry.cast_shadow_matrix(placement.x, feet_y, obj.height(), opts.shadow_shear,
                                         opts.shadow_squash, opts.light_from)
    if matrix is None:  # a light from below casts no shadow on the ground
        return img
    p = QPainter(img)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setTransform(QTransform(*matrix))
    p.drawImage(0, 0, _silhouette(obj, opts.shadow_color))
    p.end()
    return img


def _contact_shadow_image(doc, feet_x, feet_y, width, opts):
    img = _canvas(doc)
    cx, cy, cw, ch = geometry.contact_ellipse(feet_x, feet_y, width, opts.contact_height)
    grad = QRadialGradient(QPointF(cx, cy), cw / 2)
    grad.setColorAt(0.0, QColor(*opts.shadow_color, 255))
    grad.setColorAt(1.0, QColor(*opts.shadow_color, 0))
    p = QPainter(img)
    p.setBrush(QBrush(grad))
    p.setPen(Qt.NoPen)
    p.translate(cx, cy)
    p.scale(1.0, ch / cw)
    p.translate(-cx, -cy)
    p.drawEllipse(QRectF(cx - cw / 2, cy - cw / 2, cw, cw))
    p.end()
    return img


def _rim_light_image(doc, placement, opts):
    img = _canvas(doc)
    points = geometry.rim_gradient(placement, opts.light_from)
    r, g, b, a = opts.rim_color
    if points is None:  # a backlight: a glow from the whole outline inwards
        centre = QPointF(placement.x + placement.width / 2, placement.y + placement.height / 2)
        grad = QRadialGradient(centre, max(placement.width, placement.height) / 2)
        grad.setColorAt(0.0, QColor(r, g, b, 0))
        grad.setColorAt(0.6, QColor(r, g, b, 0))
        grad.setColorAt(1.0, QColor(r, g, b, a))
    else:
        (sx, sy), (ex, ey) = points
        grad = QLinearGradient(QPointF(sx, sy), QPointF(ex, ey))
        grad.setColorAt(0.0, QColor(r, g, b, a))
        grad.setColorAt(1.0, QColor(r, g, b, 0))
    p = QPainter(img)
    p.fillRect(QRectF(placement.x, placement.y, placement.width, placement.height), QBrush(grad))
    p.end()
    return img


def compose_object(doc, image, bbox, target_height, feet_x, feet_y, name="Object",
                   options=None, feet_rel_x=0.5, parent=None, above=None):
    """Place an RGBA cutout into the scene as an editable Krita group.

    The object's bbox (x, y, w, h inside `image`) is scaled to target_height and stood on
    (feet_x, feet_y). The group holds, bottom to top: "Cast shadow" (sheared silhouette,
    Multiply, Krita gaussian blur), "Contact shadow" (radial ellipse, Multiply), the object
    layer with "colorbalance"/"hsvadjustment" filter masks, and "Lamp rim light" (Overlay,
    inherit alpha). Returns the group node.
    """
    opts = options or ComposeOptions()
    parent = parent or doc.rootNode()
    src = nodes.load_image(image).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    placement = geometry.place_object(bbox, target_height, feet_x, feet_y, feet_rel_x)
    obj = src.copy(*bbox).scaled(placement.width, placement.height, Qt.IgnoreAspectRatio,
                                 Qt.SmoothTransformation)

    group = nodes.add_group(doc, parent, name, above)

    cast = nodes.add_paint_layer(doc, group, "Cast shadow",
                                 _cast_shadow_image(doc, obj, placement, feet_y, opts))
    nodes.style(cast, "multiply", geometry.opacity_byte(opts.cast_opacity))
    if opts.cast_blur > 0:
        nodes.apply_filter(doc, cast, "gaussian blur",
                           {"horizRadius": opts.cast_blur, "vertRadius": opts.cast_blur})

    contact = nodes.add_paint_layer(doc, group, "Contact shadow",
                                    _contact_shadow_image(doc, feet_x, feet_y, placement.width, opts),
                                    above=cast)
    nodes.style(contact, "multiply", geometry.opacity_byte(opts.contact_opacity))

    obj_node = nodes.add_paint_layer(doc, group, name, obj, placement.x, placement.y, above=contact)
    last_mask = None
    if opts.color_balance:
        last_mask = nodes.add_filter_mask(doc, obj_node, "Match lamp color", "colorbalance",
                                          opts.color_balance)
    hsv = geometry.lit_hsv(opts.hsv, opts.light_from)
    if hsv:
        nodes.add_filter_mask(doc, obj_node, "Match scene exposure", "hsvadjustment", hsv,
                              above=last_mask)

    rim = nodes.add_paint_layer(doc, group, "Lamp rim light", _rim_light_image(doc, placement, opts),
                                above=obj_node)
    nodes.style(rim, "overlay", geometry.opacity_byte(opts.rim_opacity), inherit_alpha=True)
    return group


REFINE_LAYER = "AI refine"


def add_refine_layer(doc, patch, mask, x=0, y=0, mask_x=None, mask_y=None, name=REFINE_LAYER,
                     mask_name="Refine area", parent=None, above=None):
    """Add an AI-refined patch as a paint layer at (x, y), limited by a transparency mask
    painted from a grayscale mask image (placed at mask_x/mask_y, default x/y).
    Defaults to the top of the parent's stack. Returns the layer node."""
    parent = parent or doc.rootNode()
    if above is None:
        existing = parent.childNodes()
        above = existing[-1] if existing else None
    layer = nodes.add_paint_layer(doc, parent, name, patch, x, y, above=above)
    nodes.add_transparency_mask(doc, layer, mask_name, mask,
                                x if mask_x is None else mask_x, y if mask_y is None else mask_y)
    return layer
