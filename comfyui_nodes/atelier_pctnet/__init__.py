"""Krita Atelier's ComfyUI node: harmonize what was pasted or added into a photo with PCT-Net
(Guerreiro et al., CVPR 2023, Rakuten; code and weights MPL-2.0). Krita Atelier's Integrate uses
it for its colour step: the object takes the light and colour of the photo around it.

Install: link or copy this folder into ComfyUI/custom_nodes and put PCTNet_CNN.pth (8.8 MB) from
https://github.com/rakutentech/pct-net-image-harmonization/tree/main/pretrained_models into
ComfyUI/models/harmonization, then restart ComfyUI. Nothing is pip-installed: the model code
(pctnet/, PCT-Net's own files with only their imports changed) needs torch and torchvision,
which come with ComfyUI.

The network reads the composite and the object's mask at 256 px and predicts, per pixel, an
affine colour transform; the transform is scaled up and applied to the full-resolution picture,
so detail is never resampled. It runs on the GPU when there is one and goes back to the CPU after
each run, so it holds no GPU memory the image models need.
"""
import os

WEIGHTS = "PCTNet_CNN.pth"
FOLDER = "harmonization"  # ComfyUI/models/harmonization
LOW = 256  # the size PCT-Net predicts its transform at
MEAN = (0.485, 0.456, 0.406)  # ImageNet, as PCT-Net normalizes its input
STD = (0.229, 0.224, 0.225)
PARAMS = dict(backbone_type="ssam", depth=4, ch=32, image_fusion=True, attention_mid_k=0.5,
              batchnorm_from=2, attend_from=2,
              input_normalization={"mean": list(MEAN), "std": list(STD)}, dim=3,
              transform_type="linear", affine=True, clamp=True, color_space="RGB",
              use_attn=True)  # PCT-Net's "CNN_pct" configuration
_MODEL = {}


def weights_path():
    import folder_paths
    return os.path.join(folder_paths.models_dir, FOLDER, WEIGHTS)


def _load(path):
    """PCTNet with the CNN weights in `path`; cached."""
    if path in _MODEL:
        return _MODEL[path]
    import torch
    from .pctnet import PCTNet
    if not os.path.isfile(path):
        raise FileNotFoundError(f"PCT-Net weights not found: put {WEIGHTS} in {os.path.dirname(path)}")
    model = PCTNet(**PARAMS)
    state = model.state_dict()
    state.update(torch.load(path, map_location="cpu"))  # as PCT-Net's own load_weights
    model.load_state_dict(state)
    _MODEL[path] = model.eval()
    return _MODEL[path]


def harmonize(image, mask, path=None):
    """ComfyUI IMAGE (batch, height, width, channels, 0..1) with the MASK area (batch or not,
    height, width, 0..1, 1 = the pasted object) harmonized to the rest; same size, 0..1."""
    import torch
    import torch.nn.functional as F
    model = _load(path or weights_path())
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if mask.dim() == 2:
        mask = mask.unsqueeze(0)
    height, width = image.shape[1], image.shape[2]
    mean = torch.tensor(MEAN).view(1, 3, 1, 1).to(device)
    std = torch.tensor(STD).view(1, 3, 1, 1).to(device)
    model.to(device)
    out = []
    try:
        with torch.no_grad():
            for index in range(image.shape[0]):
                full = image[index:index + 1, ..., :3].permute(0, 3, 1, 2).float().to(device)
                full_mask = mask[min(index, mask.shape[0] - 1)].float().to(device)[None, None]
                if full_mask.shape[2:] != (height, width):
                    full_mask = F.interpolate(full_mask, size=(height, width), mode="bilinear",
                                              align_corners=False)
                low = F.interpolate(full, size=(LOW, LOW), mode="bilinear", align_corners=False)
                low_mask = F.interpolate(full_mask, size=(LOW, LOW), mode="bilinear",
                                         align_corners=False)
                result = model((low - mean) / std, (full - mean) / std, low_mask, full_mask)
                fullres = result["images_fullres"].view(1, 3, height, width)
                out.append((fullres * std + mean).clamp(0, 1).permute(0, 2, 3, 1).cpu())
    finally:
        model.to("cpu")
        if device == "cuda":
            torch.cuda.empty_cache()
    return torch.cat(out, dim=0)


class AtelierPCTNet:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "mask": ("MASK",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "Krita Atelier"

    def run(self, image, mask):
        return (harmonize(image, mask),)


NODE_CLASS_MAPPINGS = {"AtelierPCTNet": AtelierPCTNet}
NODE_DISPLAY_NAME_MAPPINGS = {"AtelierPCTNet": "Harmonize (PCT-Net)"}
