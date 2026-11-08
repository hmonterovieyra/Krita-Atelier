"""Pure placement and shadow math for the Krita workbench (no Krita or PyQt5 imports)."""
from dataclasses import dataclass

LIGHT_SIDES = ("left", "right")


@dataclass(frozen=True)
class Placement:
    """Where a scaled object lands on the canvas (top-left x/y, size, scale factor)."""

    x: int
    y: int
    width: int
    height: int
    scale: float

    @property
    def bottom(self):
        return self.y + self.height


def check_light_side(light_from):
    if light_from not in LIGHT_SIDES:
        raise ValueError(f"light_from must be one of {LIGHT_SIDES}, got {light_from!r}")


def place_object(bbox, target_height, feet_x, feet_y, feet_rel_x=0.5):
    """Scale the object's bbox (x, y, w, h) to target_height and stand it on (feet_x, feet_y).

    feet_rel_x is the horizontal position of the feet inside the object (0 = left, 1 = right).
    """
    _, _, bw, bh = bbox
    if bw <= 0 or bh <= 0:
        raise ValueError(f"bbox must have a positive size, got {bbox!r}")
    if target_height <= 0:
        raise ValueError(f"target_height must be positive, got {target_height!r}")
    if not 0.0 <= feet_rel_x <= 1.0:
        raise ValueError(f"feet_rel_x must be within [0, 1], got {feet_rel_x!r}")
    scale = target_height / bh
    width = max(1, int(bw * scale))
    height = max(1, int(bh * scale))
    return Placement(x=int(feet_x - width * feet_rel_x), y=int(feet_y - height),
                     width=width, height=height, scale=scale)


def cast_shadow_matrix(x, feet_y, height, shear, squash, light_from="left"):
    """Affine (m11, m12, m21, m22, dx, dy) in QTransform order that maps the object's silhouette
    (local coords, feet at v = height) onto the ground: squashed vertically, sheared away from
    the light, with the feet line kept on feet_y."""
    check_light_side(light_from)
    s = -shear if light_from == "left" else shear
    return (1.0, 0.0, s * squash, squash, x - s * squash * height, feet_y - squash * height)


def contact_ellipse(feet_x, feet_y, object_width, height):
    """Center x/y, width and height of the soft contact shadow under the feet."""
    return (feet_x, feet_y - height * 0.25, object_width * 0.75, height)


def rim_gradient(placement, light_from="left", reach=0.6):
    """Start and end x of the rim-light gradient: opaque at the lit edge, fading inwards."""
    check_light_side(light_from)
    if light_from == "left":
        return (placement.x, placement.x + placement.width * reach)
    right = placement.x + placement.width
    return (right, right - placement.width * reach)


def opacity_byte(fraction):
    """Krita node opacity (0-255) from a 0-1 fraction, clamped."""
    return max(0, min(255, round(255 * fraction)))
