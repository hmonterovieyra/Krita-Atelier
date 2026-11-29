"""Krita Atelier's ComfyUI node: face parsing with BiSeNet (yakhyo/face-parsing, code MIT). It
labels each pixel of a face crop with one of CelebAMask-HQ's 19 classes (skin, eyebrows, eyes,
nose, mouth, lips, hair...); Krita Atelier's Portrait takes the eyes, eyebrows, nose, lips and
skin from it when the node is installed, SAM 3.1 finding what it misses.

Install: link or copy this folder into ComfyUI/custom_nodes and put resnet18.pt (55 MB) from
https://github.com/yakhyo/face-parsing/releases/tag/weights into ComfyUI/models/face_parsing,
then restart ComfyUI. Nothing is pip-installed and nothing is downloaded at run time. The weights
were trained on CelebAMask-HQ, whose licence allows non-commercial research use only: they are
never shipped with Krita Atelier.

Output: an IMAGE whose every channel holds the class index / 255 at the input's size (saved as a
PNG, each pixel's grey value is its class index). The model reads the crop at 512 px; its scores
are scaled back to the crop before the class is chosen.
"""
import os

WEIGHTS = "resnet18.pt"
FOLDER = "face_parsing"  # ComfyUI/models/face_parsing
SIDE = 512
CLASSES = 19
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
_MODEL = {}


def weights_path():
    import folder_paths
    return os.path.join(folder_paths.models_dir, FOLDER, WEIGHTS)


def _load(path):
    if path in _MODEL:
        return _MODEL[path]
    import torch
    from .bisenet import BiSeNet
    if not os.path.isfile(path):
        raise FileNotFoundError(f"face parsing weights not found: put {WEIGHTS} in "
                                f"{os.path.dirname(path)}")
    model = BiSeNet(CLASSES, backbone_name="resnet18")
    model.load_state_dict(torch.load(path, map_location="cpu"))
    _MODEL[path] = model.eval()
    return _MODEL[path]


def parse(image, path=None):
    """Class index maps (batch, height, width) of a ComfyUI IMAGE (batch, height, width, 3)."""
    import torch
    import torch.nn.functional as F
    model = _load(path or weights_path())
    device = "cuda" if torch.cuda.is_available() else "cpu"
    height, width = image.shape[1], image.shape[2]
    mean = torch.tensor(MEAN).view(1, 3, 1, 1).to(device)
    std = torch.tensor(STD).view(1, 3, 1, 1).to(device)
    model.to(device)
    out = []
    try:
        with torch.no_grad():
            for index in range(image.shape[0]):
                picture = image[index:index + 1, ..., :3].permute(0, 3, 1, 2).float().to(device)
                small = F.interpolate(picture, size=(SIDE, SIDE), mode="bilinear",
                                      align_corners=False)
                scores = model((small - mean) / std)[0]
                scores = F.interpolate(scores, size=(height, width), mode="bilinear",
                                       align_corners=False)
                out.append(scores.argmax(1).cpu())
    finally:
        model.to("cpu")
        if device == "cuda":
            torch.cuda.empty_cache()
    return torch.cat(out, dim=0)


class AtelierFaceParse:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "Krita Atelier"

    def run(self, image):
        labels = parse(image).float() / 255.0
        return (labels.unsqueeze(-1).repeat(1, 1, 1, 3),)


NODE_CLASS_MAPPINGS = {"AtelierFaceParse": AtelierFaceParse}
NODE_DISPLAY_NAME_MAPPINGS = {"AtelierFaceParse": "Face parsing (BiSeNet)"}
