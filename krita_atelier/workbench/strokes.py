"""The "who" mark's strokes grouped into one box per thing they point at (pure Python, stdlib
only): Humanize asks the local vision model to name each one when its word is left empty."""

GRID = 200  # cells along the long side: a stroke is found at this resolution
GAP = 0.04  # strokes closer than this share of the long side point at the same thing


def stroke_boxes(mask, width, height):
    """[(x, y, w, h)] of the painted strokes in `mask` (document-sized bytes, non-zero where
    painted), strokes close together merged, left to right."""
    if len(mask) != width * height:
        raise ValueError(f"the mask has {len(mask)} bytes, not {width} x {height}")
    cell = max(1, -(-max(width, height) // GRID))
    columns, rows = -(-width // cell), -(-height // cell)
    painted = set()
    for y in range(height):
        line = mask[y * width:(y + 1) * width]
        if not line.strip(b"\0"):
            continue
        for column in range(columns):
            if line[column * cell:(column + 1) * cell].strip(b"\0"):
                painted.add((column, y // cell))
    reach = max(1, round(GAP * max(columns, rows)))
    boxes, seen = [], set()
    for start in sorted(painted):
        if start in seen:
            continue
        seen.add(start)
        group, todo = [start], [start]
        while todo:
            cx, cy = todo.pop()
            for nx in range(cx - reach, cx + reach + 1):
                for ny in range(cy - reach, cy + reach + 1):
                    if (nx, ny) in painted and (nx, ny) not in seen:
                        seen.add((nx, ny))
                        group.append((nx, ny))
                        todo.append((nx, ny))
        x0 = min(c for c, _ in group) * cell
        y0 = min(r for _, r in group) * cell
        x1 = min(width, (max(c for c, _ in group) + 1) * cell)
        y1 = min(height, (max(r for _, r in group) + 1) * cell)
        boxes.append((x0, y0, x1 - x0, y1 - y0))
    return sorted(boxes)
