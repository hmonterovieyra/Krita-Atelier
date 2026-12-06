"""Krita Atelier's ComfyUI node: the quality judge's measures of each variant against the
original, for the plugin to rank them (krita_atelier/workbench/judge.py scores them).

- identity: cosine similarity of the largest face's ArcFace embedding, with InsightFace's
  buffalo_l (already installed with ReActor in ComfyUI/models/insightface/models/buffalo_l),
  on the CPU; None when InsightFace or the model is missing or the original shows no face, 0
  when the variant lost the face;
- seam: the mean extra gradient along the edge of the region, the variant composited into the
  original by the mask, over the original's own gradient there;
- drift: the mean change outside the region (grown 3 px).

Install: link or copy this folder into ComfyUI/custom_nodes and restart ComfyUI.
"""
import json

_FACES = {}


def _band(mask, grow):
    import torch.nn.functional as F
    return F.max_pool2d(mask[None], 2 * grow + 1, stride=1, padding=grow)[0]


def measures(original, candidates, mask, faces=None):
    """[{"identity", "seam", "drift"}] per candidate (n, h, w, 3) against `original` (1, h, w,
    3), the region `mask` (1, h, w) or (h, w), 0..1."""
    import torch
    import torch.nn.functional as F
    height, width = original.shape[1:3]
    if mask.dim() == 2:
        mask = mask[None]
    if tuple(mask.shape[1:]) != (height, width):
        mask = F.interpolate(mask[None].float(), size=(height, width), mode="bilinear",
                             align_corners=False)[0]
    if tuple(candidates.shape[1:3]) != (height, width):
        candidates = F.interpolate(candidates.permute(0, 3, 1, 2), size=(height, width),
                                   mode="bilinear", align_corners=False).permute(0, 2, 3, 1)
    original, mask = original[:1, ..., :3].float(), mask[:1].float().clamp(0, 1)
    hard = (mask > 0.5).float()
    edge = (_band(hard, 2) - (1 - _band(1 - hard, 2))).clamp(0, 1) > 0
    outside = _band((mask > 0.05).float(), 3) == 0

    def gradient(image):
        g = torch.zeros(image.shape[:3])
        g[:, :, 1:] += (image[:, :, 1:] - image[:, :, :-1]).abs().mean(-1)
        g[:, 1:, :] += (image[:, 1:, :] - image[:, :-1, :]).abs().mean(-1)
        return g

    base = gradient(original)[0][edge[0]].mean() if edge.any() else torch.tensor(0.0)
    reference = faces.embedding(original) if faces is not None else None
    out = []
    for candidate in candidates[..., :3].float().split(1):
        blended = candidate * mask[..., None] + original * (1 - mask[..., None])
        seam = (gradient(blended)[0][edge[0]].mean() - base) if edge.any() else torch.tensor(0.0)
        drift = ((candidate - original).abs().mean(-1)[0][outside[0]].mean()
                 if outside.any() else torch.tensor(0.0))
        identity = None
        if reference is not None:
            found = faces.embedding(candidate)
            identity = 0.0 if found is None else float(
                torch.dot(reference, found) / (reference.norm() * found.norm()).clamp(min=1e-8))
        out.append({"identity": identity, "seam": max(0.0, float(seam)),
                    "drift": max(0.0, float(drift))})
    return out


class _InsightFaces:
    """The largest face's ArcFace embedding with InsightFace's buffalo_l, on the CPU."""

    def __init__(self, root):
        from insightface.app import FaceAnalysis
        self.app = FaceAnalysis(name="buffalo_l", root=root,
                                allowed_modules=["detection", "recognition"],
                                providers=["CPUExecutionProvider"])
        self.app.prepare(ctx_id=-1, det_size=(640, 640))

    def embedding(self, image):
        import torch
        pixels = (image[0, ..., :3].clamp(0, 1) * 255).byte().cpu().numpy()[..., ::-1].copy()
        found = self.app.get(pixels)
        if not found:
            return None
        face = max(found, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        return torch.tensor(face.normed_embedding, dtype=torch.float32)


def _faces():
    """The face embedder, or None when InsightFace or buffalo_l is missing (identity is then
    not measured)."""
    if "faces" not in _FACES:
        try:
            import os
            import folder_paths
            root = os.path.join(folder_paths.models_dir, "insightface")
            _FACES["faces"] = _InsightFaces(root)
        except Exception:  # noqa: BLE001 - no InsightFace: the judge measures seam and drift only
            _FACES["faces"] = None
    return _FACES["faces"]


class AtelierJudge:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"original": ("IMAGE",), "candidates": ("IMAGE",), "mask": ("MASK",)}}

    RETURN_TYPES = ()
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = "Krita Atelier"

    def run(self, original, candidates, mask):
        return {"ui": {"measures": [json.dumps(measures(original, candidates, mask, _faces()))]}}


NODE_CLASS_MAPPINGS = {"AtelierJudge": AtelierJudge}
NODE_DISPLAY_NAME_MAPPINGS = {"AtelierJudge": "Quality judge (identity, seam, drift)"}
