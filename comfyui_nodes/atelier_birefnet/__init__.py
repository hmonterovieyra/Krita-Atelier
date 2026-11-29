"""Krita Atelier's ComfyUI node: the salient object's alpha (a matte) of a photo with
BiRefNet_HR-matting (ZhengPeng7/BiRefNet_HR-matting, MIT). Krita Atelier's Follow the photo puts
it on the edge of a mask.

Install: link or copy this folder into ComfyUI/custom_nodes, `pip install --no-deps timm` in
ComfyUI's Python (BiRefNet's code needs it; torch, torchvision, transformers, kornia and einops
come with ComfyUI) and put the model's files (birefnet.py, BiRefNet_config.py, config.json,
model.safetensors) from https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting into
ComfyUI/models/birefnet/BiRefNet_HR-matting, then restart ComfyUI.

The model is BiRefNet's own code, loaded from that folder (no download, no from_pretrained). It
runs in half precision on the GPU and goes back to the CPU after each run, so it does not hold
GPU memory the image models need.
"""
import importlib.util
import os
import sys

MODEL_DIR = "BiRefNet_HR-matting"
MEAN = (0.485, 0.456, 0.406)  # ImageNet, as BiRefNet's README normalises its input
STD = (0.229, 0.224, 0.225)
_MODEL = {}


def model_folder():
    import folder_paths
    return os.path.join(folder_paths.models_dir, "birefnet", MODEL_DIR)


def _load(folder):
    """BiRefNet built from its own birefnet.py in `folder`, with its weights; cached."""
    if folder in _MODEL:
        return _MODEL[folder]
    from safetensors.torch import load_file
    package = "atelier_birefnet_model"
    spec = importlib.util.spec_from_loader(package, loader=None, is_package=True)
    module = importlib.util.module_from_spec(spec)
    module.__path__ = [folder]  # birefnet.py imports its config relatively
    sys.modules[package] = module
    spec = importlib.util.spec_from_file_location(f"{package}.birefnet",
                                                  os.path.join(folder, "birefnet.py"))
    code = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = code
    spec.loader.exec_module(code)
    model = code.BiRefNet(bb_pretrained=False)
    missing, unexpected = model.load_state_dict(
        load_file(os.path.join(folder, "model.safetensors")), strict=False)
    if missing or unexpected:
        raise RuntimeError(f"BiRefNet weights do not fit its code: {len(missing)} missing, "
                           f"{len(unexpected)} unexpected")
    _MODEL[folder] = model.eval()
    return _MODEL[folder]


def matte(image, resolution, folder=None):
    """The alpha (batch, height, width, 0..1) of a ComfyUI IMAGE (batch, height, width,
    channels, 0..1), BiRefNet run at `resolution` square and scaled back."""
    import torch
    import torch.nn.functional as F
    model = _load(folder or model_folder())
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    height, width = image.shape[1], image.shape[2]
    picture = image[..., :3].permute(0, 3, 1, 2).float()
    picture = F.interpolate(picture, size=(resolution, resolution), mode="bilinear",
                            align_corners=False)
    mean = torch.tensor(MEAN).view(1, 3, 1, 1)
    std = torch.tensor(STD).view(1, 3, 1, 1)
    picture = ((picture - mean) / std).to(device, dtype)
    model.to(device, dtype)
    try:
        with torch.no_grad():
            out = model(picture)
        logits = (out[-1] if isinstance(out, (list, tuple)) else out).float()
    finally:
        model.to("cpu", torch.float32)
        if device == "cuda":
            torch.cuda.empty_cache()
    alpha = torch.sigmoid(logits).cpu()
    alpha = F.interpolate(alpha, size=(height, width), mode="bilinear", align_corners=False)
    return alpha[:, 0].clamp(0, 1)


class AtelierBiRefNet:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",),
                             "resolution": ("INT", {"default": 1024, "min": 256, "max": 2048,
                                                    "step": 32})}}

    RETURN_TYPES = ("MASK",)
    FUNCTION = "run"
    CATEGORY = "Krita Atelier"

    def run(self, image, resolution):
        return (matte(image, int(resolution)),)


NODE_CLASS_MAPPINGS = {"AtelierBiRefNet": AtelierBiRefNet}
NODE_DISPLAY_NAME_MAPPINGS = {"AtelierBiRefNet": "Matte (BiRefNet HR-matting)"}
