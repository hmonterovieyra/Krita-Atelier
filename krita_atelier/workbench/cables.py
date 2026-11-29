"""Cables SAM misses, found without a model (pure Python, one byte per pixel).

No open model segments wires (the research found only Adobe's CVPR 2023 system, unwrapped), and
SAM 3.1 finds part of a street's cables. A cable is a dark thin line over a light background: a
pixel much darker than its blurred surroundings while those are light is a candidate (`ridges`);
thin and long ones are kept (`long_parts`, with the thickness test done by the caller with Qt).
"""
from collections import deque

DARKER = 25  # levels darker than the blurred surroundings
LIGHT = 90  # surroundings at least this light: a sky, even deep blue (about 80-100), not a dark wall


def ridges(gray, local, darker=DARKER, light=LIGHT):
    """255 where `gray` is a dark line over light surroundings (`local`: `gray` blurred)."""
    if len(gray) != len(local):
        raise ValueError("gray and local must have the same size")
    return bytes(255 if around >= light and around - value >= darker else 0
                 for value, around in zip(gray, local))


def long_parts(mask, width, height, min_length):
    """(`mask` with only its long parts, [(x, y, w, h)] of each): a part is the pixels joined by
    sides or corners; long when its box's long side reaches `min_length`."""
    seen = bytearray(len(mask))
    kept = bytearray(len(mask))
    parts = []
    for start, value in enumerate(mask):
        if value < 128 or seen[start]:
            continue
        seen[start] = 1
        queue, members = deque([start]), []
        x0 = y0 = 1 << 30
        x1 = y1 = -1
        while queue:
            cell = queue.popleft()
            members.append(cell)
            y, x = divmod(cell, width)
            x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < height and 0 <= nx < width:
                        near = ny * width + nx
                        if mask[near] >= 128 and not seen[near]:
                            seen[near] = 1
                            queue.append(near)
        if max(x1 - x0, y1 - y0) + 1 >= min_length:
            for cell in members:
                kept[cell] = 255
            parts.append((x0, y0, x1 - x0 + 1, y1 - y0 + 1))
    return bytes(kept), parts
