"""The colour each operation's mark is painted in (r, g, b), and its name for the panel's text
(pure Python). operations.mark paints with these; the mask panel's chips show the same."""

MARK_COLORS = {
    "remove": (230, 30, 30),   # red
    "replace": (40, 110, 230),  # blue
    "modify": (40, 170, 90),   # green
    "add": (235, 190, 30),     # yellow
    "details": (240, 140, 20),  # orange: what Enhance details repaints
    "integrate": (150, 70, 210),  # purple: the object Integrate blends into the scene
    "cleanup": (0, 200, 220),  # cyan: what Remove clutter fills
    "smooth": (255, 90, 170),  # pink: what Smooth artifacts fills from around
    # lime: which person Wardrobe, Hair and Expression change, which ones Humanize changes
    "who": (150, 230, 40),
    "limbs": (150, 90, 40),  # brown: the arm, leg or hand Fix limbs redraws
}
MARK_COLOUR_NAMES = {"remove": "red", "replace": "blue", "modify": "green", "add": "yellow",
                     "details": "orange", "integrate": "purple", "cleanup": "cyan",
                     "smooth": "pink", "who": "lime", "limbs": "brown"}
