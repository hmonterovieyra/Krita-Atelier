"""Render the hairstyles' thumbnails (krita_atelier/assets/hairstyles/<key>.jpg) with FLUX.2 Klein.

A development tool, run once when catalog.looks.HAIRSTYLES changes, with ComfyUI running:
    python3 scripts/render_hairstyles.py [--only key,key]
Every hairstyle is painted on the same neutral head (same seed, same words around it), so the
thumbnails differ by the hair only. It needs Pillow to shrink the renders; the plugin only reads
the JPEGs.
"""
import argparse
import io
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from krita_atelier.catalog import looks  # noqa: E402

OUT = REPO / "krita_atelier" / "assets" / "hairstyles"
SIZE = 768  # rendered, square (a multiple of 16)
THUMB = 128  # kept
SEED = 5
CHILD = ("kids_",)  # the keys of children's hairstyles
# classic short men's cuts: on a woman Klein drew a bob for the crew cut and the side part
MAN = ("crew_cut", "side_part", "quiff", "undercut")
PROMPT = ("Studio photo of {who} with {hair}, seen in three-quarter view so the back of the hair "
          "shows too, head and shoulders, plain grey top, neutral expression, plain light grey "
          "background, soft even light, the whole hairstyle in the frame, sharp focus.")


def prompt(key):
    """The words for one hairstyle; KeyError for an unknown one."""
    hair = looks.HAIRSTYLES[key]
    who = ("a child" if key.startswith(CHILD) else "an adult man" if key in MAN
           else "an adult woman")
    return PROMPT.format(who=who, hair=hair)


def main():
    from PIL import Image

    from krita_atelier.comfyui import workflows as wf
    from krita_atelier.comfyui.client import ComfyClient
    from krita_atelier.operations import jobs

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="", help="comma-separated keys")
    args = parser.parse_args()
    only = {key for key in args.only.split(",") if key}
    settings = jobs.OperationSettings()
    engine = ComfyClient()
    OUT.mkdir(parents=True, exist_ok=True)
    for key in looks.HAIRSTYLES:
        if only and key not in only:
            continue
        graph = wf.klein_edit(wf.Klein(seed=SEED), prompt(key), SIZE, SIZE, [],
                              prefix="atelier_hair")
        data = jobs.run_single(engine, graph, settings.timeout)
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail((THUMB, THUMB))
        image.save(OUT / f"{key}.jpg", "JPEG", quality=88)
        print(key, flush=True)


if __name__ == "__main__":
    main()
