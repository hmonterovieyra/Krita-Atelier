"""Size from the scene: how tall an added object should be where it stands (pure Python).

On a flat ground seen by a level camera, a thing standing at a spot of the picture measures
(feet_y - horizon_y) / camera_height pixels per metre: the pixels per metre grow linearly with
how low its feet are in the picture. Things of known height found in the photo (people, cars,
doors, buses, bicycles) give that line; the added object's real height times the line at its
feet is its height in pixels.

Checked on a real street (cars from 30 to 210 px tall): the line put the horizon at y 648 of 832
and the camera 1.2 m high, both plausible. A steep street bends the line: references near where
the object stands matter most, and the result is shown so it can be corrected.
"""
import re
from dataclasses import dataclass

# What is looked for in the photo, with its real height in metres.
REFERENCES = {"person": 1.7, "car": 1.5, "door": 2.05, "bus": 3.0, "bicycle": 1.05}

# Real heights of what is commonly added, from words in English or Spanish (whole words, the
# first one found wins: "a girl with a dog" is a girl).
KNOWN_HEIGHTS = (
    (("child", "children", "kid", "kids", "boy", "boys", "girl", "girls", "niño", "niños", "niña",
      "niñas", "nene", "nena"), 1.2),
    (("person", "people", "man", "men", "woman", "women", "pedestrian", "pedestrians", "tourist",
      "tourists", "persona", "personas", "gente", "hombre", "hombres", "mujer", "mujeres",
      "peatón", "peatones", "turista", "turistas"), 1.7),
    (("car", "cars", "auto", "autos", "coche", "coches"), 1.5),
    (("bus", "buses", "autobús", "colectivo", "micro"), 3.0),
    (("truck", "camión"), 3.0),
    (("bicycle", "bike", "bicicleta"), 1.05),
    (("motorcycle", "motorbike", "moto", "motocicleta"), 1.1),
    (("dog", "dogs", "perro", "perros"), 0.6),
    (("cat", "cats", "gato", "gatos"), 0.3),
    (("horse", "horses", "caballo", "caballos"), 1.6),
    (("bench", "banco", "banca"), 0.85),
    (("chair", "silla"), 0.9),
    (("table", "mesa"), 0.75),
    (("door", "puerta"), 2.05),
    (("street lamp", "lamp post", "farol", "poste de luz"), 4.0),
)

MIN_BOX = 12  # px: a smaller box measures badly
EDGE = 2  # px from the frame: a box this close may be cut by it, its height is not real
OUTLIER = 0.35  # relative error past which a reference leaves the fit
EYE_LEVEL = 1.5  # m: camera height assumed with a single reference
MIN_PER_METRE = 1.0


@dataclass(frozen=True)
class Reference:
    concept: str  # one of REFERENCES
    box: tuple  # x, y, width, height in document pixels

    @property
    def feet(self):
        return self.box[1] + self.box[3]

    @property
    def per_metre(self):
        return self.box[3] / REFERENCES[self.concept]


@dataclass(frozen=True)
class SceneScale:
    slope: float  # px per metre gained per pixel lower in the picture
    offset: float
    count: int  # references the line rests on

    def per_metre(self, feet_y):
        return max(MIN_PER_METRE, self.slope * feet_y + self.offset)

    def height_px(self, feet_y, metres):
        return int(round(self.per_metre(feet_y) * metres))


def real_height(text):
    """Real height in metres of what `text` describes when it names a common thing, else None."""
    words = " ".join(re.findall(r"[\wáéíóúñü]+", str(text or "").lower()))
    best = None
    for names, metres in KNOWN_HEIGHTS:
        for name in names:
            found = re.search(r"\b%s\b" % re.escape(name), words)
            if found and (best is None or found.start() < best[0]):
                best = (found.start(), metres)
    return best[1] if best else None


def _inside(inner, outer):
    ix, iy, iw, ih = inner
    ox, oy, ow, oh = outer
    return ox <= ix + iw / 2 <= ox + ow and oy <= iy + ih / 2 <= oy + oh


def usable(refs, width, height):
    """The references whose height can be trusted: not cut by the frame (left, right, bottom),
    not tiny, and no door of a car (SAM's "door" finds those too)."""
    cars = [r.box for r in refs if r.concept == "car"]
    kept = []
    for r in refs:
        x, y, w, h = r.box
        if h < MIN_BOX or x <= EDGE or x + w >= width - EDGE or y + h >= height - EDGE:
            continue
        if r.concept == "door" and any(_inside(r.box, car) for car in cars):
            continue
        kept.append(r)
    return kept


def _line(points):
    n = len(points)
    mx = sum(y for y, _ in points) / n
    mm = sum(m for _, m in points) / n
    var = sum((y - mx) ** 2 for y, _ in points)
    if var == 0:
        return None
    slope = sum((y - mx) * (m - mm) for y, m in points) / var
    return slope, mm - slope * mx


def _spread(points):
    """How badly a line fits these points: its worst relative error (inf when it is flat)."""
    line = _line(points)
    if line is None or line[0] <= 0:
        return float("inf")
    slope, offset = line
    return max(abs(m - (slope * y + offset)) / m for y, m in points)


def _eye_level(points):
    """A line through the median reference, its horizon EYE_LEVEL metres above its feet."""
    y, m = sorted(points, key=lambda p: p[1])[len(points) // 2]
    horizon = y - m * EYE_LEVEL
    slope = m / (y - horizon)
    return slope, -slope * horizon


def fit(refs):
    """The scale on the ground from the references, or None without any. Least squares of px per
    metre against the feet's height, dropping the worst reference while it is off by more than
    OUTLIER; with one reference (or a line that does not grow downwards) the camera is assumed
    at eye level."""
    points = [(r.feet, r.per_metre) for r in refs]
    if not points:
        return None
    while True:
        line = _line(points) if len(points) >= 2 else None
        if (line is None or line[0] <= 0) and len(points) > 2:
            # one reference may pull the line flat: leave out the one whose absence fits best;
            # when no line fits without any one of them (all feet on one line), keep them all
            spreads = [_spread(points[:i] + points[i + 1:]) for i in range(len(points))]
            if min(spreads) != float("inf"):
                points.pop(spreads.index(min(spreads)))
                continue
        if line is None or line[0] <= 0:
            slope, offset = _eye_level(points)
            return SceneScale(slope, offset, len(points))
        slope, offset = line
        errors = [abs(m - (slope * y + offset)) / m for y, m in points]
        worst = max(range(len(points)), key=errors.__getitem__)
        if errors[worst] <= OUTLIER or len(points) <= 2:
            return SceneScale(slope, offset, len(points))
        points.pop(worst)
