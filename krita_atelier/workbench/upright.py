"""Straighten: the homography that levels the horizon (the camera's roll) and makes the
verticals parallel (its pitch), from GeoCalib's estimate (pure Python).

The camera is a pinhole with focal `f` (pixels) and its centre at the image's centre; the
correction turns it back to level, H = K * R * K^-1, mapping a source pixel to where it goes.
A zoom about the centre (`fill_scale`) then leaves no empty corner.
"""
import math

MAX_ROLL = 45.0  # degrees: a larger estimate is not a tilted photo
MAX_PITCH = 35.0


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _camera(f, w, h):
    return [[f, 0.0, w / 2], [0.0, f, h / 2], [0.0, 0.0, 1.0]]


def _camera_inverse(f, w, h):
    return [[1 / f, 0.0, -w / (2 * f)], [0.0, 1 / f, -h / (2 * f)], [0.0, 0.0, 1.0]]


def homography(roll, pitch, f, w, h, level=True, verticals=True):
    """3x3 (rows) mapping a source pixel (x, y, 1) to its straightened place: the `roll` (degrees)
    undone with `level`, the `pitch` with `verticals`."""
    if f <= 0 or w <= 0 or h <= 0:
        raise ValueError("focal length and size must be positive")
    r = math.radians(roll if level else 0.0)
    p = math.radians(pitch if verticals else 0.0)
    spin = [[math.cos(r), -math.sin(r), 0.0], [math.sin(r), math.cos(r), 0.0], [0.0, 0.0, 1.0]]
    tilt = [[1.0, 0.0, 0.0], [0.0, math.cos(p), -math.sin(p)], [0.0, math.sin(p), math.cos(p)]]
    return _mul(_camera(f, w, h), _mul(_mul(tilt, spin), _camera_inverse(f, w, h)))


def apply(m, x, y):
    """Where the 3x3 `m` sends (x, y)."""
    u = m[0][0] * x + m[0][1] * y + m[0][2]
    v = m[1][0] * x + m[1][1] * y + m[1][2]
    s = m[2][0] * x + m[2][1] * y + m[2][2]
    return u / s, v / s


def inverse(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        raise ValueError("the homography cannot be undone")
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def zoom(scale, w, h):
    """3x3 zooming `scale` times about the image's centre."""
    cx, cy = w / 2, h / 2
    return [[scale, 0.0, cx * (1 - scale)], [0.0, scale, cy * (1 - scale)], [0.0, 0.0, 1.0]]


def _covered(m, w, h, samples=8):
    """Whether every point of the w x h result's border comes from inside the source."""
    back = inverse(m)
    for k in range(samples + 1):
        t = k / samples
        for x, y in ((t * w, 0), (t * w, h), (0, t * h), (w, t * h)):
            u, v = apply(back, x, y)
            if not (-0.5 <= u <= w + 0.5 and -0.5 <= v <= h + 0.5):
                return False
    return True


def fill_scale(m, w, h, most=4.0):
    """The least zoom about the centre after `m` that leaves no empty corner (`most` at most)."""
    if _covered(m, w, h):
        return 1.0
    low, high = 1.0, most
    if not _covered(_mul(zoom(high, w, h), m), w, h):
        return most
    for _ in range(40):
        mid = (low + high) / 2
        if _covered(_mul(zoom(mid, w, h), m), w, h):
            high = mid
        else:
            low = mid
    return high


def straightened(roll, pitch, f, w, h, level=True, verticals=True, zoom_to_fill=True):
    """(the full 3x3 to draw the source with, its zoom): the correction then, with
    `zoom_to_fill`, the least zoom that fills the frame (without it the corners are left empty,
    for the AI to fill). A roll or pitch past the limits is refused: not a tilted photo."""
    if abs(roll) > MAX_ROLL or abs(pitch) > MAX_PITCH:
        raise ValueError(f"the camera estimate (roll {roll:.1f}, pitch {pitch:.1f}) is not a "
                         "tilted photo")
    m = homography(roll, pitch, f, w, h, level, verticals)
    scale = fill_scale(m, w, h) if zoom_to_fill else 1.0
    return _mul(zoom(scale, w, h), m), scale
