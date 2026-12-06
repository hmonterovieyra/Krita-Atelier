"""Krita Atelier's ComfyUI node: the light of a relit picture over a photo's own detail. Krita
Atelier's Light Lab relights a photo with FLUX.2 Klein or IC-Light, which paint at about one
megapixel or less: scaled up, their picture is soft and carries details of its own (other
freckles, a shifted contour). Only their light is wanted.

The relit picture and the photo are smoothed with a guided filter (He et al., 2010) whose guide is
the photo itself: the smoothing stops at the photo's edges, so a new shadow keeps the shape of the
nose that casts it and a dark background does not bleed over a bright face (no halo). The node
returns the smoothed relit picture ("light") and the photo minus its own smoothed version, around
mid grey ("detail"); Krita shows the detail in Grain merge over the light, which gives the photo
back when the light did not change.

Install: link or copy this folder into ComfyUI/custom_nodes and restart ComfyUI (torch only).
"""
EPS = 0.004  # the guided filter's smoothing: an edge in the photo smaller than about
# sqrt(EPS) = 0.06 (on 0..1) is smoothed over, a stronger one is kept


def _box(x, radius):
    """Mean of each (2 radius + 1) square window, for any radius at the same cost (a summed-area
    table); `x` is (batch, channels, height, width), the edges are reflected."""
    import torch.nn.functional as F
    r = min(radius, x.shape[2] - 1, x.shape[3] - 1)
    padded = F.pad(x, (r + 1, r, r + 1, r), mode="reflect" if r > 0 else "replicate")
    table = padded.double().cumsum(2).cumsum(3)  # float32 sums lose digits over 8 MP
    k = 2 * r + 1
    total = (table[:, :, k:, k:] - table[:, :, :-k, k:] - table[:, :, k:, :-k]
             + table[:, :, :-k, :-k])
    return (total / (k * k)).to(x.dtype)


def _guided(guide, picture, radius, eps):
    """`picture` smoothed over `radius`, stopping at the edges of the grey `guide`."""
    mean_g, mean_p = _box(guide, radius), _box(picture, radius)
    a = (_box(guide * picture, radius) - mean_g * mean_p) / (_box(guide * guide, radius)
                                                              - mean_g * mean_g + eps)
    b = mean_p - a * mean_g
    return _box(a, radius) * guide + _box(b, radius)


def transfer(photo, relit, radius, eps=EPS):
    """(light, detail) for ComfyUI images (batch, height, width, 3) on 0..1: `relit` scaled to the
    photo and smoothed along the photo's edges, and the photo's detail finer than `radius`
    around 0.5. light + detail - 0.5 is the photo with the relit picture's light."""
    import torch
    import torch.nn.functional as F
    if radius < 1:
        raise ValueError(f"the radius must be at least 1 px, not {radius}")
    if photo.shape[-1] != 3 or relit.shape[-1] != 3:
        raise ValueError("the photo and the relit picture must be RGB images")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    o = photo[:1].permute(0, 3, 1, 2).to(device, torch.float32)
    r = relit[:1].permute(0, 3, 1, 2).to(device, torch.float32)
    if r.shape[2:] != o.shape[2:]:
        r = F.interpolate(r, size=tuple(o.shape[2:]), mode="bicubic", align_corners=False)
    r = r.clamp(0.0, 1.0)
    guide = o.mean(1, keepdim=True)
    light = _guided(guide, r, int(radius), eps).clamp(0.0, 1.0)
    detail = (o - _guided(guide, o, int(radius), eps) + 0.5).clamp(0.0, 1.0)
    return (light.permute(0, 2, 3, 1).cpu().to(photo.dtype),
            detail.permute(0, 2, 3, 1).cpu().to(photo.dtype))


class AtelierLightTransfer:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"photo": ("IMAGE",), "relit": ("IMAGE",),
                             "radius": ("INT", {"default": 16, "min": 1, "max": 512}),
                             "eps": ("FLOAT", {"default": EPS, "min": 0.0001, "max": 1.0,
                                               "step": 0.0001})}}

    RETURN_TYPES = ("IMAGE", "IMAGE")
    RETURN_NAMES = ("light", "detail")
    FUNCTION = "run"
    CATEGORY = "Krita Atelier"

    def run(self, photo, relit, radius, eps):
        return transfer(photo, relit, radius, eps)


NODE_CLASS_MAPPINGS = {"AtelierLightTransfer": AtelierLightTransfer}
NODE_DISPLAY_NAME_MAPPINGS = {"AtelierLightTransfer": "Light transfer (relit light, photo detail)"}
