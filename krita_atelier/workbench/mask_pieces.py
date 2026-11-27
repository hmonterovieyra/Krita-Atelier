"""The pieces a mask was found as: each detection on its own (a tree, a patch of grass), so the
user can leave one out of the mask, put it back, or touch it with the eraser to take it out
whole (pure Python). Masks are one byte per pixel.
"""
TOUCH = 64  # an eraser stroke that took this much alpha off a pixel of a piece touches it
PIECE = 128  # where a piece's own mask is at least this, the pixel is the piece's


def names(labels):
    """Display names: the label alone, numbered when the same label shows up more than once."""
    counts = {label: labels.count(label) for label in labels}
    seen = {}
    out = []
    for label in labels:
        if counts[label] == 1:
            out.append(label)
            continue
        seen[label] = seen.get(label, 0) + 1
        out.append(f"{label} {seen[label]}")
    return out


def toggled(alpha, piece, include):
    """`alpha` (the mask now) with `piece` put back in (`include`) or taken out of it; what was
    painted or erased elsewhere stays."""
    if len(alpha) != len(piece):
        raise ValueError("the mask and the piece must have the same size")
    if include:
        return bytes(map(max, alpha, piece))
    return bytes(min(a, 255 - p) for a, p in zip(alpha, piece))


def touched(before, after, piece):
    """Whether the eraser (`before` -> `after`) took something off a pixel of `piece`."""
    return any(p >= PIECE and b - a >= TOUCH for b, a, p in zip(before, after, piece))
