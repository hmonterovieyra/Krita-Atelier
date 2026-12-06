"""Render the Popular tab's examples (krita_atelier/assets/styles/<style id>.jpg) with SDXL.

A development tool, run once when a popular style is added, with ComfyUI running:
    python3 scripts/render_styles.py [--only id,id] [--seed N] [--checkpoint NAME]
Each example is the plugin's own render of one shared scene in that style, never a copy of a
work. The picker shows it; FLUX.2 Klein paints from the words only. It needs Pillow to shrink the
renders; the plugin only reads the JPEGs.
"""
import argparse
import io
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from PIL import Image  # noqa: E402

from krita_atelier import catalog  # noqa: E402
from krita_atelier.comfyui import workflows as wf  # noqa: E402
from krita_atelier.comfyui.client import ComfyClient  # noqa: E402
from krita_atelier.operations import jobs  # noqa: E402

OUT = REPO / "krita_atelier" / "assets" / "styles"
CHECKPOINT = "zavychromaxl_v80.safetensors"
SCENE = "a girl with a red scarf walking her dog in a park, trees and a bench behind"
NEGATIVE = "photo, photograph, text, letters, watermark, signature, logo, frame, border"
SIZE = (768, 768)  # rendered
THUMB = (256, 256)  # kept


def grouped():
    """Every style the Popular tab lists, by id."""
    return sorted(s.id for s in catalog.load().styles.values() if s.group)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="", help="comma-separated style ids")
    parser.add_argument("--seed", type=int, default=11, help="another try for a weak example")
    parser.add_argument("--checkpoint", default=CHECKPOINT)
    args = parser.parse_args()
    only = {key for key in args.only.split(",") if key}
    engine = ComfyClient()
    settings = jobs.OperationSettings()
    OUT.mkdir(parents=True, exist_ok=True)
    styles = catalog.load().styles
    for style_id in grouped():
        if only and style_id not in only:
            continue
        sampler = wf.Sampler(args.checkpoint, seed=args.seed, steps=25, cfg=5.0,
                             sampler_name="dpmpp_2m", scheduler="karras")
        graph = wf.text_to_image(sampler, f"{styles[style_id].phrase}, {SCENE}", NEGATIVE, *SIZE,
                                 prefix="atelier_style")
        data = jobs.run_single(engine, graph, settings.timeout)
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail(THUMB)
        image.save(OUT / f"{style_id}.jpg", "JPEG", quality=85)
        print(style_id, flush=True)


if __name__ == "__main__":
    main()
