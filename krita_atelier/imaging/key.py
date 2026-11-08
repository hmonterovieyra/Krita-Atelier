"""Green-screen key on raw RGBA bytes, in pure Python (Krita's Python has no numpy).

Masks are kept as one Python int per row (bit set = foreground, most significant bit = x 0),
so morphology runs as C-level shifts and ANDs, and connected components are found over row
runs instead of single pixels.
"""
import re
from dataclasses import dataclass

_RUNS = re.compile(r"1+")
_TO_BITS = bytes.maketrans(b"\x00\x01", b"01")


@dataclass
class KeyResult:
    rgba: bytes  # same size as the input, alpha set, green spill removed
    bbox: tuple  # (x, y, w, h) of the kept object, or None when nothing is left


def _is_background(r, g, b):
    """Proven rule: green hue band (degrees), dark greenish, or near black."""
    mx = max(r, g, b)
    mn = min(r, g, b)
    val = mx / 255.0
    if val < 0.06:
        return True
    if g - max(r, b) > 2 and val < 0.4:
        return True
    d = mx - mn
    if d == 0:
        return False
    if mx == r:
        hue = 60.0 * (((g - b) / d) % 6)
    elif mx == g:
        hue = 60.0 * ((b - r) / d + 2)
    else:
        hue = 60.0 * ((r - g) / d + 4)
    return 48 < hue < 175 and (d / mx > 0.12 or val < 0.5)


def _foreground_rows(rgba, width, height):
    cache = {}
    fg = bytearray(width * height)
    i = 0
    for r, g, b in zip(rgba[0::4], rgba[1::4], rgba[2::4]):
        key = (r << 16) | (g << 8) | b
        hit = cache.get(key)
        if hit is None:
            hit = cache[key] = 0 if _is_background(r, g, b) else 1
        fg[i] = hit
        i += 1
    raw = bytes(fg).translate(_TO_BITS)
    return [int(raw[y * width:(y + 1) * width] or b"0", 2) for y in range(height)]


def _erode(rows, width):
    full = (1 << width) - 1
    h = [r & (r << 1) & (r >> 1) & full for r in rows]
    last = len(h) - 1
    return [(h[y - 1] if y else 0) & h[y] & (h[y + 1] if y < last else 0) for y in range(len(h))]


def _dilate(rows, width):
    full = (1 << width) - 1
    h = [(r | (r << 1) | (r >> 1)) & full for r in rows]
    last = len(h) - 1
    return [(h[y - 1] if y else 0) | h[y] | (h[y + 1] if y < last else 0) for y in range(len(h))]


def _runs(row, width):
    return [(m.start(), m.end()) for m in _RUNS.finditer(format(row, f"0{width}b"))]


def _components(rows, width, diagonal):
    """Union-find over row runs. Returns runs per row and the root of every run."""
    parent = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    all_runs, ids, prev = [], [], []
    reach = 1 if diagonal else 0
    for row in rows:
        runs = _runs(row, width) if row else []
        row_ids = []
        for start, end in runs:
            idx = len(parent)
            parent.append(idx)
            for (ps, pe), pid in prev:
                if ps < end + reach and start < pe + reach:
                    a, b = find(idx), find(pid)
                    if a != b:
                        parent[a] = b
            row_ids.append(idx)
        all_runs.append(runs)
        ids.append(row_ids)
        prev = list(zip(runs, row_ids))
    roots = [[find(i) for i in row_ids] for row_ids in ids]
    return all_runs, roots


def _rows_from_runs(all_runs, roots, width, keep):
    rows = []
    for runs, row_roots in zip(all_runs, roots):
        row = 0
        for (start, end), root in zip(runs, row_roots):
            if keep(root):
                row |= ((1 << (end - start)) - 1) << (width - end)
        rows.append(row)
    return rows


def _largest_component(rows, width):
    all_runs, roots = _components(rows, width, diagonal=True)
    sizes = {}
    for runs, row_roots in zip(all_runs, roots):
        for (start, end), root in zip(runs, row_roots):
            sizes[root] = sizes.get(root, 0) + end - start
    if not sizes:
        return [0] * len(rows)
    best = max(sizes, key=sizes.get)
    return _rows_from_runs(all_runs, roots, width, lambda root: root == best)


def _fill_holes(rows, width):
    full = (1 << width) - 1
    background = [~r & full for r in rows]
    all_runs, roots = _components(background, width, diagonal=False)
    outside = set()
    last = len(rows) - 1
    for y, (runs, row_roots) in enumerate(zip(all_runs, roots)):
        for (start, end), root in zip(runs, row_roots):
            if y in (0, last) or start == 0 or end == width:
                outside.add(root)
    holes = _rows_from_runs(all_runs, roots, width, lambda root: root not in outside)
    return [r | h for r, h in zip(rows, holes)]


def _bbox(rows, width):
    ys = [y for y, r in enumerate(rows) if r]
    if not ys:
        return None
    left = min(width - r.bit_length() for r in rows if r)
    right = max(width - (r & -r).bit_length() for r in rows if r)
    return (left, ys[0], right - left + 1, ys[-1] - ys[0] + 1)


def key_green(rgba, width, height):
    """Key a subject out of a flat green background (RGBA bytes, row-major)."""
    if width <= 0 or height <= 0 or len(rgba) != width * height * 4:
        raise ValueError(f"expected {width}x{height} RGBA bytes, got {len(rgba)} bytes")
    rgba = bytes(rgba)
    rows = _foreground_rows(rgba, width, height)
    rows = _dilate(_erode(rows, width), width)  # open: drop specks
    rows = _erode(_dilate(rows, width), width)  # close: seal pinholes
    rows = _fill_holes(_largest_component(rows, width), width)
    edge = _erode(rows, width)  # erode 1 px: final silhouette
    core = _erode(edge, width)
    core2 = _erode(core, width)

    out = bytearray(rgba)
    alpha = bytearray(width * height)
    for y in range(height):
        base = y * width
        for level, mask in ((110, edge[y]), (200, core[y]), (255, core2[y])):
            for start, end in (_runs(mask, width) if mask else ()):
                alpha[base + start:base + end] = bytes((level,)) * (end - start)
        for start, end in (_runs(edge[y], width) if edge[y] else ()):  # despill visible pixels
            for i in range((base + start) * 4, (base + end) * 4, 4):
                limit = int(1.02 * max(out[i], out[i + 2]))
                if out[i + 1] > limit:
                    out[i + 1] = limit
    out[3::4] = alpha
    return KeyResult(rgba=bytes(out), bbox=_bbox(edge, width))
