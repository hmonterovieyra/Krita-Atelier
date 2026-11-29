"""Points for SAM 3.1 painted on a layer: a green dot takes in what is under it, a red dot leaves
it out (pure Python). A dot is found as the centre of its paint; a large layer is read on a grid
so a 4000 px photo costs about as much as a small one.
"""
import json
from collections import deque

POSITIVE = (40, 200, 40)  # the brush colour of a point to take in (r, g, b)
NEGATIVE = (230, 40, 40)  # and of a point to leave out
GRID = 512  # the layer is read on at most this many cells along its long side
SOLID = 128  # paint at least this opaque is part of a dot


def _kind(b, g, r):
    if g > r and g > b:
        return 1
    if r > g and r > b:
        return 2
    return 0


def dots(bgra, width, height):
    """([(x, y)] to take in, [(x, y)] to leave out): the centre of each dot painted on a layer
    (BGRA bytes, `width` x `height`), in its pixels."""
    step = max(1, -(-max(width, height) // GRID))
    cols, rows = -(-width // step), -(-height // step)
    kinds = bytearray(cols * rows)
    for row in range(rows):
        base = row * step * width
        for col in range(cols):
            i = (base + col * step) * 4
            if bgra[i + 3] >= SOLID:
                kinds[row * cols + col] = _kind(bgra[i], bgra[i + 1], bgra[i + 2])
    found = ([], [])
    for start, kind in enumerate(kinds):
        if not kind:
            continue
        kinds[start] = 0
        queue, sx, sy, count = deque([start]), 0, 0, 0
        while queue:
            cell = queue.popleft()
            row, col = divmod(cell, cols)
            sx, sy, count = sx + col, sy + row, count + 1
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    r, c = row + dr, col + dc
                    if 0 <= r < rows and 0 <= c < cols and kinds[r * cols + c] == kind:
                        kinds[r * cols + c] = 0
                        queue.append(r * cols + c)
        found[kind - 1].append((round(sx / count * step), round(sy / count * step)))
    return found


def coords(points, scale):
    """`points` (document pixels) as SAM3_Detect's JSON coordinates in the image it sees, which
    is the document scaled by `scale` (x, y)."""
    sx, sy = scale
    return json.dumps([{"x": round(x * sx), "y": round(y * sy)} for x, y in points])
