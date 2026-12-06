"""Painters and styles that are not offered together (pure Python, stdlib only).

FLUX.2 Klein cannot mix two styles that contradict each other: on a real portrait each of these
pairs came out as one of the two only (2026-12-04, seed 7): oil impasto + watercolour, grisaille +
fauvism, pixel art + fresco, charcoal + stained glass, photorealism + cubism. So a style is not
offered next to one on the other side of the same group: a monochrome look and a vivid colour
one, two different physical media, a photographic finish and a fragmented or abstract one.
Painters never clash: they bring their own hand, and mixing a painter with a style is the point.
"""

# Each group: sides that exclude each other (a style may sit on one side of several groups).
GROUPS = {
    "colour": (
        ("grisaille", "charcoal", "ink_drawing", "engraving", "etching", "aquatint", "woodcut",
         "chinese_ink_wash", "analytic_cubism", "manga", "horror_manga", "noir_comics"),
        ("fauvism", "die_brucke", "orphism", "pop_art", "stained_glass", "pointillism",
         "neo_impressionism", "superflat", "color_field"),
    ),
    "medium": (
        ("oil_impasto", "palette_knife", "glazing", "alla_prima"),
        ("watercolor", "gouache"),
        ("fresco",),
        ("encaustic",),
        ("tempera",),
        ("engraving", "etching", "aquatint", "woodcut", "lithography", "silkscreen"),
        ("mosaic", "stained_glass"),
        ("pixel_art", "flat_vector", "cel_shading"),
    ),
    "rendering": (
        ("photorealism", "hyperrealism"),
        ("cubism", "analytic_cubism", "synthetic_cubism", "futurism", "orphism",
         "abstract_expressionism", "action_painting", "color_field", "geometric_abstraction",
         "hard_edge", "minimalism", "suprematism", "de_stijl", "informalism", "op_art"),
    ),
}


def _sides(item_id):
    return {(group, n) for group, sides in GROUPS.items()
            for n, side in enumerate(sides) if item_id in side}


def clash(a, b):
    """True when styles `a` and `b` sit on different sides of one group (Klein keeps only one);
    painters and unlisted styles never clash."""
    if a == b:
        return False
    mine, theirs = _sides(a), _sides(b)
    return any(group == other and n != m for group, n in mine for other, m in theirs)


def first_clash(item_id, chosen):
    """The first of `chosen` that `item_id` clashes with, else None."""
    return next((other for other in chosen if clash(item_id, other)), None)
