"""Which areas a landscape shows (sky, vegetation, water), asked to the local vision model before
SAM 3.1 looks for them: SAM found "water" on a street (the road). Stdlib only."""
from .clutter import ask_present

SEEN_AS = {"sky": "open sky",
           "vegetation": "trees, bushes, grass or other plants",
           "water": "a sea, a river, a lake or another water surface (not a wet road)"}


def present(png, client=None):
    """The areas (workbench.landscape.AREAS order) the model answers true for; VisionError
    when it fails."""
    return ask_present(png, list(SEEN_AS.items()), client)
