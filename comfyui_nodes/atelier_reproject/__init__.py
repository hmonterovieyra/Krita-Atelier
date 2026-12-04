"""Krita Atelier's ComfyUI node: a photo seen from a moved camera, from the photo and its depth
(Depth Anything 3's relative depth, near is bright). Krita Atelier's Move the camera fills what
the move uncovers with FLUX.2 Klein.

Every pixel is lifted to 3D with a pinhole camera of the given horizontal field of view, the
camera orbits around the subject (the depth at the middle of the picture), moves in or out and
sideways, and the points are drawn again where the new camera sees them: the nearest wins,
hair-thin cracks from stretching are closed from their neighbours, and what no point reaches is
a hole (black in the image, white in the mask).

Install: link or copy this folder into ComfyUI/custom_nodes and restart ComfyUI (torch only).
"""
import math

NEAR = 0.15  # depth 1.0 (nearest) is 1 / (NEAR + 1) away, depth 0 (farthest) 1 / NEAR
LIMITS = {"yaw": 45.0, "pitch": 45.0, "dolly": 0.6, "truck": 0.6}
EDGE = 0.05  # a pixel whose distance jumps more than this share to a neighbour sits on a depth
# edge: its colour mixes the near and the far thing, so a move would stretch it into a streak


def _distance(depth):
    """Distance per pixel from DA3's 0..1 relative depth (near is bright)."""
    return 1.0 / (NEAR + depth.clamp(0.0, 1.0))


def _steady(z):
    """True where the distance does not jump to a neighbour (no depth edge)."""
    import torch
    jump = torch.zeros_like(z)
    dx = (z[:, 1:] - z[:, :-1]).abs()
    dy = (z[1:, :] - z[:-1, :]).abs()
    jump[:, 1:] = torch.maximum(jump[:, 1:], dx)
    jump[:, :-1] = torch.maximum(jump[:, :-1], dx)
    jump[1:, :] = torch.maximum(jump[1:, :], dy)
    jump[:-1, :] = torch.maximum(jump[:-1, :], dy)
    return jump / z <= EDGE


def reproject(image, depth, yaw=0.0, pitch=0.0, dolly=0.0, truck_x=0.0, truck_y=0.0, fov=50.0):
    """`image` (1, h, w, 3) seen after the camera orbits `yaw` degrees right and `pitch` up
    around the subject, moves `dolly` of the subject's distance closer and `truck_x`, `truck_y`
    of it right and up. `depth`: (1, h, w, c) or (1, h, w). Returns (image, holes (1, h, w))."""
    import torch
    import torch.nn.functional as F
    if depth.dim() == 4:
        depth = depth[..., 0]
    if tuple(depth.shape) != tuple(image.shape[:3]):
        raise ValueError(f"the depth must be {tuple(image.shape[1:3])}, got "
                         f"{tuple(depth.shape[1:])}")
    if not 1.0 <= fov <= 170.0:
        raise ValueError(f"fov must be between 1 and 170 degrees, got {fov}")
    for name, value, limit in (("yaw", yaw, LIMITS["yaw"]), ("pitch", pitch, LIMITS["pitch"]),
                               ("dolly", dolly, LIMITS["dolly"]),
                               ("truck_x", truck_x, LIMITS["truck"]),
                               ("truck_y", truck_y, LIMITS["truck"])):
        if abs(value) > limit:
            raise ValueError(f"{name} must be within ±{limit}, got {value}")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    colour = image[0, :, :, :3].to(device, torch.float32)
    z = _distance(depth[0].to(device, torch.float32))
    height, width = z.shape
    f = (width / 2) / math.tan(math.radians(fov) / 2)
    cx, cy = width / 2, height / 2
    middle = z[height * 2 // 5: height * 3 // 5 + 1, width * 2 // 5: width * 3 // 5 + 1]
    pivot = float(middle.median())

    # four samples per pixel, a quarter pixel off its centre: stretched areas stay closed
    offsets = torch.tensor([[-0.25, -0.25], [0.25, -0.25], [-0.25, 0.25], [0.25, 0.25]],
                           device=device)
    ys, xs = torch.meshgrid(torch.arange(height, device=device, dtype=torch.float32),
                            torch.arange(width, device=device, dtype=torch.float32),
                            indexing="ij")
    u = (xs[None] + offsets[:, 0, None, None]).reshape(-1)
    v = (ys[None] + offsets[:, 1, None, None]).reshape(-1)
    zz = z[None].expand(4, -1, -1).reshape(-1)
    rgb = colour[None].expand(4, -1, -1, -1).reshape(-1, 3)
    moving = any(value != 0 for value in (yaw, pitch, dolly, truck_x, truck_y))
    steady = _steady(z)[None].expand(4, -1, -1).reshape(-1) if moving else None

    points = torch.stack([(u - cx) * zz / f, (v - cy) * zz / f, zz], dim=1)
    points[:, 2] -= pivot
    a, b = math.radians(-yaw), math.radians(pitch)
    turn = torch.tensor([[math.cos(a), 0.0, math.sin(a)], [0.0, 1.0, 0.0],
                         [-math.sin(a), 0.0, math.cos(a)]], device=device)
    tilt = torch.tensor([[1.0, 0.0, 0.0], [0.0, math.cos(b), -math.sin(b)],
                         [0.0, math.sin(b), math.cos(b)]], device=device)
    points = points @ (tilt @ turn).T
    points[:, 2] += pivot
    points -= torch.tensor([truck_x * pivot, -truck_y * pivot, dolly * pivot], device=device)

    ahead = points[:, 2] > 1e-3
    if steady is not None:
        ahead &= steady
    points, rgb = points[ahead], rgb[ahead]
    tu = torch.round(points[:, 0] * f / points[:, 2] + cx).long()
    tv = torch.round(points[:, 1] * f / points[:, 2] + cy).long()
    inside = (tu >= 0) & (tu < width) & (tv >= 0) & (tv < height)
    index, depth_new, rgb = (tv * width + tu)[inside], points[inside, 2], rgb[inside]

    nearest = torch.full((height * width,), float("inf"), device=device)
    nearest.scatter_reduce_(0, index, depth_new, reduce="amin")
    wins = depth_new <= nearest[index] * 1.0001
    index, rgb = index[wins], rgb[wins]
    total = torch.zeros((height * width, 3), device=device).index_add_(0, index, rgb)
    count = torch.zeros(height * width, device=device).index_add_(
        0, index, torch.ones_like(index, dtype=torch.float32))
    seen = (count > 0).float().view(1, 1, height, width)
    picture = (total / count.clamp(min=1)[:, None]).view(height, width, 3).permute(2, 0, 1)[None]

    # close cracks: an unseen pixel with at least five seen neighbours takes their mean
    kernel = torch.ones(1, 1, 3, 3, device=device)
    neighbours = F.conv2d(seen, kernel, padding=1)
    summed = F.conv2d(picture * seen, kernel.expand(3, 1, 3, 3), padding=1, groups=3)
    crack = (seen == 0) & (neighbours >= 5)
    picture = torch.where(crack, summed / neighbours.clamp(min=1), picture)
    seen = torch.where(crack, torch.ones_like(seen), seen)
    picture = picture * seen

    moved = picture[0].permute(1, 2, 0)[None].cpu()
    holes = (1.0 - seen[0]).cpu()
    return moved, holes


class AtelierReproject:
    @classmethod
    def INPUT_TYPES(cls):
        def number(default, low, high, step):
            return ("FLOAT", {"default": default, "min": low, "max": high, "step": step})
        return {"required": {"image": ("IMAGE",), "depth": ("IMAGE",),
                             "yaw": number(0.0, -LIMITS["yaw"], LIMITS["yaw"], 0.5),
                             "pitch": number(0.0, -LIMITS["pitch"], LIMITS["pitch"], 0.5),
                             "dolly": number(0.0, -LIMITS["dolly"], LIMITS["dolly"], 0.01),
                             "truck_x": number(0.0, -LIMITS["truck"], LIMITS["truck"], 0.01),
                             "truck_y": number(0.0, -LIMITS["truck"], LIMITS["truck"], 0.01),
                             "fov": number(50.0, 1.0, 170.0, 0.5)}}

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("image", "holes")
    FUNCTION = "run"
    CATEGORY = "Krita Atelier"

    def run(self, image, depth, yaw, pitch, dolly, truck_x, truck_y, fov):
        if depth.shape[1:3] != image.shape[1:3]:  # DA3 renders at its own resolution
            import torch.nn.functional as F
            depth = F.interpolate(depth[..., :1].permute(0, 3, 1, 2), size=tuple(image.shape[1:3]),
                                  mode="bilinear", align_corners=False).permute(0, 2, 3, 1)
        return reproject(image[:1], depth[:1], yaw, pitch, dolly, truck_x, truck_y, fov)


NODE_CLASS_MAPPINGS = {"AtelierReproject": AtelierReproject}
NODE_DISPLAY_NAME_MAPPINGS = {"AtelierReproject": "Move the camera (depth reprojection)"}
