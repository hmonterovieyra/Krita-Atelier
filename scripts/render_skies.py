"""Render the sky and water catalogs' thumbnails (krita_atelier/assets/<skies|waters>/<key>.jpg)
with SDXL.

A development tool, run once when a catalog changes, with ComfyUI running:
    python3 scripts/render_skies.py [--area sky|water] [--only key,key]
It needs Pillow to shrink the renders; the plugin only reads the JPEGs.
"""
import argparse
import io
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from PIL import Image  # noqa: E402

from krita_atelier.comfyui import workflows as wf  # noqa: E402
from krita_atelier.comfyui.client import ComfyClient  # noqa: E402
from krita_atelier.operations import jobs  # noqa: E402
from krita_atelier.workbench import landscape  # noqa: E402

ASSETS = REPO / "krita_atelier" / "assets"
FOLDERS = {"sky": "skies", "water": "waters"}
PROMPTS = {"sky": "photo of {words}, only the sky filling the frame, landscape photography",
           "water": "photo of {words}, the water surface filling the frame, seascape photography"}
SIZE = (768, 512)  # rendered
THUMB = (144, 96)  # kept
NEGATIVES = {"sky": "buildings, trees, people, ground, text, watermark, frame, blurry",
             "water": "buildings, people, boats, land, text, watermark, frame, blurry"}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--area", default="sky", choices=sorted(FOLDERS))
    parser.add_argument("--only", default="", help="comma-separated keys")
    args = parser.parse_args()
    only = {key for key in args.only.split(",") if key}
    settings = jobs.OperationSettings()
    engine = ComfyClient()
    out = ASSETS / FOLDERS[args.area]
    out.mkdir(parents=True, exist_ok=True)
    for sky in landscape.catalog(args.area):
        if only and sky.key not in only:
            continue
        sampler = wf.Sampler(settings.checkpoint, seed=11, steps=20, cfg=settings.cfg,
                             sampler_name=settings.sampler_name, scheduler=settings.scheduler)
        positive = PROMPTS[args.area].format(words=sky.words)
        graph = wf.text_to_image(sampler, positive, NEGATIVES[args.area], *SIZE,
                                 prefix="atelier_sky")
        data = jobs.run_single(engine, graph, settings.timeout)
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail(THUMB)
        image.save(out / f"{sky.key}.jpg", "JPEG", quality=85)
        print(sky.key)


if __name__ == "__main__":
    main()
