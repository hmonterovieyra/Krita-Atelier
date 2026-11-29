"""Colour palette of a reference photo as prompt words (pure Python, stdlib only).

SDXL does not read hex codes, so the dominant colours are named with the nearest of a small set
of common colour names and added to the prompt as "color palette of …".
"""

# Plain names SDXL knows, with a representative sRGB value.
NAMED_COLORS = (
    ("black", (20, 20, 20)), ("charcoal gray", (64, 64, 70)), ("gray", (128, 128, 128)),
    ("silver", (192, 192, 196)), ("white", (245, 245, 242)), ("cream", (240, 228, 196)),
    ("beige", (214, 196, 160)), ("tan", (190, 150, 105)), ("brown", (110, 70, 40)),
    ("dark brown", (65, 40, 25)), ("maroon", (110, 25, 35)), ("red", (200, 30, 35)),
    ("crimson", (175, 20, 60)), ("coral", (245, 120, 95)), ("salmon pink", (240, 150, 140)),
    ("pink", (240, 170, 195)), ("magenta", (200, 40, 160)), ("purple", (120, 50, 150)),
    ("lavender", (180, 160, 220)), ("navy blue", (25, 35, 90)), ("blue", (30, 70, 200)),
    ("sky blue", (130, 190, 235)), ("teal", (20, 120, 125)), ("turquoise", (60, 200, 195)),
    ("dark green", (25, 75, 40)), ("green", (40, 150, 60)), ("olive green", (110, 120, 50)),
    ("lime green", (160, 210, 70)), ("mustard yellow", (205, 165, 40)), ("yellow", (245, 220, 50)),
    ("gold", (215, 175, 60)), ("orange", (235, 125, 30)), ("burnt orange", (190, 85, 30)),
    ("rust", (160, 65, 35)),
)
_STEP = 32  # pixels are counted in 8x8x8 buckets, so near shades count as one colour


def color_name(rgb):
    """The nearest named colour of an (r, g, b) triple."""
    r, g, b = rgb[:3]
    return min(NAMED_COLORS, key=lambda item: (item[1][0] - r) ** 2 + (item[1][1] - g) ** 2
               + (item[1][2] - b) ** 2)[0]


def dominant_colors(pixels, count=5):
    """The `count` most common colours (average of each bucket), most common first. Pixels are
    (r, g, b) or (r, g, b, a); mostly transparent ones are ignored."""
    buckets = {}
    for pixel in pixels:
        if len(pixel) > 3 and pixel[3] < 128:
            continue
        r, g, b = pixel[:3]
        key = (r // _STEP, g // _STEP, b // _STEP)
        total = buckets.setdefault(key, [0, 0, 0, 0])
        total[0] += r
        total[1] += g
        total[2] += b
        total[3] += 1
    ranked = sorted(buckets.values(), key=lambda t: -t[3])
    colors, names = [], []
    for r, g, b, n in ranked:
        rgb = (round(r / n), round(g / n), round(b / n))
        name = color_name(rgb)
        if name in names:  # neighbouring buckets of one colour
            continue
        names.append(name)
        colors.append(rgb)
        if len(colors) == count:
            break
    return colors


def palette_phrase(colors, weight=1.0):
    """'color palette of red, blue' (weighted as '(…:1.2)' when the weight is not 1); empty for
    no colours or a zero weight."""
    names = []
    for rgb in colors:
        name = color_name(rgb)
        if name not in names:
            names.append(name)
    if not names or weight <= 0:
        return ""
    phrase = "color palette of " + ", ".join(names)
    return phrase if round(weight, 2) == 1 else f"({phrase}:{round(weight, 2):g})"


def with_phrases(prompt, phrases):
    """`prompt` followed by each non-empty phrase, comma-separated."""
    return ", ".join([prompt] + [p.strip() for p in phrases if p and p.strip()])
