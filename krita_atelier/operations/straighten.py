"""Photo -> Straighten: level the horizon and make the verticals parallel.

1. `measure`: GeoCalib (Krita Atelier's ComfyUI node, comfyui_nodes/atelier_geocalib) estimates
   the camera's roll, pitch and focal length from the picture as it shows (a few seconds).
2. `apply`: a "Straightened" layer on top: the picture turned back to level (workbench.upright),
   zoomed the least that leaves no empty corner; or, with `fill`, kept at its size and the empty
   corners painted by SDXL (Fooocus inpaint, masked.inpaint_selection) on a layer of their own.

Checked on a real photo rotated 5 degrees: straightened, GeoCalib measured roll -0.01, pitch
0.13. Requires Krita and PyQt5; import only from code running inside Krita.
"""
import json
from dataclasses import dataclass

from PyQt5.QtGui import QColor, QImage, QPainter, QTransform

from ..comfyui import workflows as wf
from ..comfyui.client import ComfyError
from ..prompting.enhancer import EnhancedPrompt
from ..vision import detect
from ..workbench import nodes, upright
from . import _krita, jobs, masked, plan, preview, progress

OPERATION = "straighten"
LAYER = "Straightened"
CORNERS = ("Straightened corners", "Corners area")
CORNERS_GROW = 100  # the empty corners grown by the long side / this, so the soft edge of the
# fill covers them whole (the tilted photo under them must not show through)
CORNERS_PAD = 50  # past the border by the long side / this: more than the fill's feather
CORNERS_PROMPT = EnhancedPrompt(
    positive="the same photograph continued seamlessly to its edges, same scene, same light",
    negative="frame, border, text, watermark, blurry, distorted", language="en")
STAGES = ("upload", "measure")
MEASURE_SIDE = 1024  # GeoCalib reads a picture this large at most (the focal length is scaled)


class GeoCalibMissing(RuntimeError):
    ui_key = "error_geocalib_missing"


@dataclass(frozen=True)
class Camera:
    roll: float  # degrees: the horizon's tilt
    pitch: float  # degrees: the camera looking up or down (converging verticals)
    focal: float  # pixels of the document
    vfov: float  # degrees


def measure(doc, engine=None, settings=None, on_progress=None):
    """The camera of the picture as it shows (without the plugin's marks and preview)."""
    engine, settings = _krita.defaults(engine, settings)
    stages = progress.Stages(on_progress, STAGES)
    stages.start("upload")
    with preview.hidden(doc):
        canvas = detect._canvas(doc)
    width, height = canvas.width(), canvas.height()
    w, h = (width, height) if max(width, height) <= MEASURE_SIDE else \
        plan.fit_long_side(width, height, MEASURE_SIDE, multiple=1)
    small = canvas if (w, h) == (width, height) else _krita.scaled(canvas, w, h)
    with _krita.scratch() as folder:
        image = _krita.upload(engine, small, folder, OPERATION, "image")
    stages.start("measure")
    try:
        texts = engine.run_text(wf.geocalib(image), "calibration", timeout=settings.timeout)
    except ComfyError as exc:
        if wf.GEOCALIB_NODE in str(exc):
            raise GeoCalibMissing("ComfyUI has no AtelierGeoCalib node") from exc
        raise
    if not texts:
        raise ComfyError("the camera calibration returned nothing")
    found = json.loads(texts[0])
    return Camera(roll=float(found["roll"]), pitch=float(found["pitch"]),
                  focal=float(found["focal"]) * width / w, vfov=float(found["vfov"]))


def apply(doc, camera, level=True, verticals=True, fill=False, seed=None, engine=None,
          settings=None, on_progress=None):
    """A "Straightened" layer on top: the picture as it shows with `camera`'s roll (`level`) and
    pitch (`verticals`) undone, zoomed the least that leaves no empty corner; with `fill` kept at
    its size and the empty corners painted by SDXL on "Straightened corners" (the result's
    layer)."""
    if not (level or verticals):
        raise ValueError("straighten needs the horizon, the verticals or both")
    if fill:
        engine, settings = _krita.defaults(engine, settings)
    settings = settings or jobs.OperationSettings()
    width, height = doc.width(), doc.height()
    m, scale = upright.straightened(camera.roll, camera.pitch, camera.focal, width, height,
                                    level, verticals, zoom_to_fill=not fill)
    with preview.hidden(doc):
        canvas = detect._canvas(doc)
    out = QImage(width, height, QImage.Format_ARGB32)
    out.fill(QColor(0, 0, 0, 0))
    painter = QPainter(out)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.setTransform(QTransform(m[0][0], m[1][0], m[2][0], m[0][1], m[1][1], m[2][1],
                                    m[0][2], m[1][2], m[2][2]))  # Qt's rows are our columns
    painter.drawImage(0, 0, canvas)
    painter.end()
    layer = _krita.add_top_layer(doc, LAYER, out)
    params = {"roll": round(camera.roll, 2), "pitch": round(camera.pitch, 2),
              "focal": round(camera.focal, 1), "level": level, "verticals": verticals,
              "zoom": round(scale, 3)}
    if fill:
        holes = _empty_corners(out)
        if holes is not None:
            seed = jobs.resolve_seed(seed)
            layer, fill_params = masked.inpaint_selection(
                doc, holes, CORNERS_PROMPT, seed, 1.0, engine, settings, OPERATION, *CORNERS,
                on_progress, mark_operation=None)
            params.update(fill=True, seed=seed, corners=fill_params["selection"])
    recipe = jobs.build_recipe(OPERATION, "", None, settings, params.get("seed", 0), params,
                               model="GeoCalib (cvg/GeoCalib, CC BY 4.0)")
    return _krita.finish(doc, layer, recipe, [], settings)


def _empty_corners(image):
    """A selection of what the straightened `image` leaves empty, grown a little and carried
    past the document's border (each border pixel repeated outward): Krita's feather counts what
    lies outside as unselected, and the corners' own pixels at the border came out a third
    covered, letting the tilted photo show through."""
    w, h = image.width(), image.height()
    empty = bytes(255 - a for a in nodes.bgra_bytes(image)[3::4])
    if max(empty) < 128:
        return None
    grown = nodes.gray_bytes(nodes.blurred(nodes.gray_image(empty, w, h),
                                           max(2, max(w, h) // CORNERS_GROW)))
    grown = grown.translate(bytes([0] + [255] * 255))
    pad = max(4, max(w, h) // CORNERS_PAD)
    rows = [grown[y * w:(y + 1) * w] for y in range(h)]
    rows = [r[:1] * pad + r + r[-1:] * pad for r in rows]
    rows = [rows[0]] * pad + rows + [rows[-1]] * pad
    pw, ph = w + 2 * pad, h + 2 * pad
    mask = QImage(pw, ph, QImage.Format_ARGB32)
    mask.fill(QColor(255, 255, 255))
    mask.setAlphaChannel(nodes.gray_image(b"".join(rows), pw, ph))
    return _krita.selection_from_alpha(mask, -pad, -pad)
