"""Move the camera, pure parts: a camera move (orbit, tilt, dolly, step sideways or up) and its
limits, the presets, the size the reprojection works at and FLUX.2 Klein's words for filling what
the move uncovers. The reprojection itself is the plugin's ComfyUI node
(comfyui_nodes/atelier_reproject)."""
from dataclasses import asdict, dataclass

LIMITS = {"yaw": 30.0, "pitch": 25.0, "dolly": 0.4, "truck_x": 0.3, "truck_y": 0.3}
FOV_RANGE = (1.0, 170.0)
DEFAULT_FOV = 50.0  # a normal lens; the move's size is relative to the subject's distance anyway
MAX_SIDE = 2048  # the reprojection's longest side: GPU memory stays small on a 6 GB card


@dataclass(frozen=True)
class Move:
    """yaw: degrees the camera orbits right (negative: left) around the subject; pitch: degrees
    up (negative: down); dolly: share of the subject's distance moved closer (negative: away);
    truck_x, truck_y: share of it moved right and up; fov: the lens' horizontal field of view."""
    yaw: float = 0.0
    pitch: float = 0.0
    dolly: float = 0.0
    truck_x: float = 0.0
    truck_y: float = 0.0
    fov: float = DEFAULT_FOV

    def __post_init__(self):
        for name, limit in LIMITS.items():
            value = getattr(self, name)
            if abs(value) > limit:
                raise ValueError(f"{name} must be within ±{limit}, got {value}")
        if not FOV_RANGE[0] <= self.fov <= FOV_RANGE[1]:
            raise ValueError(f"fov must be between {FOV_RANGE[0]} and {FOV_RANGE[1]} degrees, "
                             f"got {self.fov}")

    def still(self):
        return all(getattr(self, name) == 0 for name in LIMITS)


PRESETS = {"orbit_left": Move(yaw=-15.0), "orbit_right": Move(yaw=15.0),
           "higher": Move(pitch=12.0), "lower": Move(pitch=-12.0),
           "closer": Move(dolly=0.25), "farther": Move(dolly=-0.25),
           "step_left": Move(truck_x=-0.15), "step_right": Move(truck_x=0.15)}


def working_size(width, height, cap=MAX_SIDE):
    """The picture's size for the reprojection: its own, or scaled down to `cap` on its longest
    side."""
    scale = min(1.0, cap / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def fill_instruction():
    """FLUX.2 Klein's instruction: fill only what the moved camera did not see."""
    return ("Image 1 is a photo seen from a slightly moved camera; the pure black areas are what "
            "the camera could not see before. Fill only the black areas with what this scene "
            "shows there, continuing the surfaces, textures, light and perspective around them, "
            "with no new objects or people. Keep everything else exactly unchanged.")


def to_dict(move):
    return asdict(move)


def from_dict(data):
    return Move(**{k: float(v) for k, v in data.items() if k in Move.__dataclass_fields__})
