"""Object Transfer's pure part: where an object cut from a reference image goes in the picture."""

HEIGHT_SHARE = 0.4  # without a box the object is at most this share of the picture's height
WIDTH_SHARE = 0.8  # and of its width
GROUND = 0.9  # it stands at this share of the picture's height


def placement(object_width, object_height, width, height, box=None):
    """(x, y, w, h) of the object in a `width` x `height` picture, kept in proportion: inside
    `box` (x, y, w, h: the picture's selection or mark) as large as fits, centred and standing on
    the box's bottom; without one, low in the middle, at most HEIGHT_SHARE of the picture's height
    and WIDTH_SHARE of its width, never larger than it was."""
    if object_width <= 0 or object_height <= 0:
        raise ValueError("the object is empty")
    if width <= 0 or height <= 0:
        raise ValueError("the picture is empty")
    if box is not None:
        bx, by, bw, bh = box
        if bw <= 0 or bh <= 0:
            raise ValueError("the box is empty")
        scale = min(bw / object_width, bh / object_height)
        w, h = max(1, round(object_width * scale)), max(1, round(object_height * scale))
        return bx + (bw - w) // 2, by + bh - h, w, h
    scale = min(HEIGHT_SHARE * height / object_height, WIDTH_SHARE * width / object_width, 1.0)
    w, h = max(1, round(object_width * scale)), max(1, round(object_height * scale))
    return (width - w) // 2, max(0, round(GROUND * height) - h), w, h
