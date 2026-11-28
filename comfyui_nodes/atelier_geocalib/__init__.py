"""Krita Atelier's ComfyUI node: the camera's roll, pitch and focal length from one photo, with
GeoCalib (cvg/GeoCalib; code Apache-2.0, weights CC BY 4.0, ETH Zurich). Krita Atelier's
Straighten levels the horizon and the verticals from them.

Install: link or copy this folder into ComfyUI/custom_nodes and `pip install --no-deps
git+https://github.com/cvg/GeoCalib` in ComfyUI's Python (torch, kornia and opencv come with
ComfyUI's usual nodes). The weights (116 MB) download on first use from GeoCalib's release.
"""
import json
import math

_MODEL = {}


def _model(device):
    from geocalib import GeoCalib
    if device not in _MODEL:
        _MODEL[device] = GeoCalib().to(device)
    return _MODEL[device]


def calibrate(image):
    """{"roll", "pitch" (degrees), "vfov" (degrees), "focal" (pixels of the image), "width",
    "height"} for a ComfyUI IMAGE (batch, height, width, channels, 0..1)."""
    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"
    picture = image[0].permute(2, 0, 1).to(device)  # channels first, as GeoCalib reads it
    with torch.no_grad():
        result = _model(device).calibrate(picture)
    camera, gravity = result["camera"], result["gravity"]
    roll, pitch = (math.degrees(v) for v in gravity.rp.squeeze().tolist())
    focal = camera.f.squeeze().tolist()
    return {"roll": roll, "pitch": pitch, "vfov": math.degrees(camera.vfov.item()),
            "focal": float(focal[1] if isinstance(focal, list) else focal),
            "width": int(image.shape[2]), "height": int(image.shape[1])}


class AtelierGeoCalib:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",)}}

    RETURN_TYPES = ()
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = "Krita Atelier"

    def run(self, image):
        return {"ui": {"calibration": [json.dumps(calibrate(image))]}}


NODE_CLASS_MAPPINGS = {"AtelierGeoCalib": AtelierGeoCalib}
NODE_DISPLAY_NAME_MAPPINGS = {"AtelierGeoCalib": "Camera calibration (GeoCalib)"}
