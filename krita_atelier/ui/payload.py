"""Pure helpers for the docker panel: read widget values into operation arguments and turn
results and errors into readable, localized messages (no Krita or PyQt5)."""
import os

from ..comfyui.client import ComfyError
from ..operations.jobs import (ADAPTER_ROLES, DEFAULT_REFERENCE_WEIGHT, NO_FILE_WARNING, ROLES,
                               ReferenceSpec)
from ..prompting.enhancer import TECHNIQUES
from .i18n import tr

__all__ = ["DEFAULT_REFERENCE_WEIGHT", "parse_seed", "technique_rows", "selected_techniques",
           "reference_payload", "result_lines", "error_message", "estimate_seconds",
           "estimate_text", "summary", "area_source"]

MAX_SEED = 2 ** 31 - 1
TECHNIQUE_WEIGHT_RANGE = (0.1, 2.0)
REFERENCE_WEIGHT_RANGE = (0.0, 2.0)
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
IMAGE_FILTER = "Images (" + " ".join("*" + ext for ext in IMAGE_EXTENSIONS) + ")"
REFERENCE_ROLES = ROLES  # offered in each reference row, the first one by default
REGION_ROLES = ADAPTER_ROLES  # the roles a row can limit to the selection
NOT_ENGLISH_WARNING = "prompt_not_english"
SECONDS_PER_STEP = 1.3  # measured on the RTX 3060 at 1216x832 (about 40 s for 30 steps)


def parse_seed(text):
    """None (random) for empty text, otherwise an int in 0..MAX_SEED; ValueError if invalid."""
    text = (text or "").strip()
    if not text:
        return None
    if not text.isdigit() or int(text) > MAX_SEED:
        raise ValueError(f"invalid seed {text!r}")
    return int(text)


def technique_rows(language):
    """(key, "Name (Painter)") for every enhancer technique, in the enhancer's order."""
    return [(key, f"{tr('tech.' + key, language)} ({t.painter})") for key, t in TECHNIQUES.items()]


def _weight(value, bounds, what):
    value = round(float(value), 2)
    if not bounds[0] <= value <= bounds[1]:
        raise ValueError(f"{what} weight {value} outside {bounds[0]}-{bounds[1]}")
    return value


def selected_techniques(rows):
    """rows: (key, checked, weight) -> [(key, weight)] for the checked ones, as `enhance` takes."""
    return [(key, _weight(w, TECHNIQUE_WEIGHT_RANGE, key)) for key, checked, w in rows if checked]


def dropped_images(paths):
    """The dropped local paths that are image files the plugin reads (IMAGE_EXTENSIONS, any
    case), in order and without repeats; folders, missing files and other types are skipped."""
    out = []
    for path in paths:
        path = str(path)
        if path in out or not path.lower().endswith(IMAGE_EXTENSIONS):
            continue
        if os.path.isfile(path):
            out.append(path)
    return out


def reference_payload(rows):
    """rows: (path, weight) or (path, weight, role, region) -> the references `generate` and
    `mix` take: a plain (path, weight) pair for a general row without region, as before, and a
    ReferenceSpec for any other role or a region."""
    out = []
    for row in rows:
        path, weight = str(row[0]), _weight(row[1], REFERENCE_WEIGHT_RANGE, "reference")
        role, region = (row[2], row[3]) if len(row) > 2 else ("general", None)
        if role == "general" and region is None:
            out.append((path, weight))
        else:
            out.append(ReferenceSpec(path, weight, role, region))
    return out


def estimate_seconds(steps, images=1):
    """Rough time on this GPU for `images` generations of `steps` sampler steps each."""
    steps, images = int(steps), int(images)
    if steps <= 0 or images <= 0:
        raise ValueError(f"steps and images must be positive, got {steps} and {images}")
    return max(1, round(SECONDS_PER_STEP * steps)) * images


def estimate_text(steps, images, language):
    return tr("estimate", language, seconds=estimate_seconds(steps, images), images=images, steps=steps)


def result_lines(layer_name, recipe_path, warnings, language):
    lines = [tr("result_layer", language, layer=layer_name)]
    if recipe_path:
        lines.append(tr("result_recipe", language, path=str(recipe_path)))
    if NO_FILE_WARNING in warnings:
        lines.append(tr("warning_document_not_saved", language))
    if NOT_ENGLISH_WARNING in warnings:
        lines.append(tr("notice_not_english", language))
    return lines


# ComfyError text -> the message that says what to do; the first match wins
COMFY_FAILURES = (
    (("out of memory", "would exceed allowed memory"), "error_gpu_memory"),
    (("not reachable",), "error_comfy_unreachable"),
    (("was interrupted",), "error_comfy_interrupted"),
    (("value not in list",), "error_comfy_missing_model"),
    (("did not finish within",), "error_comfy_timeout"),
)


def error_message(exc, language):
    """One readable line for a failed job; never a traceback. Common engine failures say what to
    do; the technical text is kept for the error's tooltip (`str(exc)`)."""
    if isinstance(exc, ComfyError):
        text = str(exc).lower()
        for markers, key in COMFY_FAILURES:
            if any(marker in text for marker in markers):
                return tr(key, language)
        return tr("error_comfy", language, detail=str(exc))
    if isinstance(exc, ValueError):
        return tr("error_value", language, detail=str(exc))
    return tr("error_other", language, kind=type(exc).__name__, detail=str(exc))


def summary(style, techniques, reference_count, colour, finishing, language, steps=30):
    """One line with what the next job will do: the recipe summary S11 asks for."""
    parts = [tr("summary_style", language, style=tr(style, language))]
    if techniques:
        chosen = ", ".join(f"{key} {weight:g}" for key, weight in techniques)
        parts.append(tr("summary_techniques", language, techniques=chosen))
    parts.append(tr("summary_references", language, count=reference_count))
    parts.append(tr("summary_colour", language, colour=tr("colour_" + colour, language)))
    if finishing:
        parts.append(tr("summary_finishing", language, finishing=", ".join(
            tr("finish_" + key, language) for key in finishing)))
    images = max(1, len(techniques))
    return " · ".join(parts) + " · " + estimate_text(steps, images, language)


def area_source(has_mark, has_selection, canvas_fallback=False):
    """The i18n key of the line saying which area a marked tab's operation will use: its painted
    mark wins over the active selection (operations.mark.mask_selection); with neither, nothing,
    or the whole canvas where the operation falls back to it (Modify with Klein)."""
    if has_mark:
        return "area.mark_over_selection" if has_selection else "area.mark"
    if has_selection:
        return "area.selection"
    return "area.canvas" if canvas_fallback else "area.none"


def names_phrase(names):
    """The names Detect picked as one phrase for Remove's "What to remove" ("the glass and the
    straw"), in order and without repeats; "" when nothing is picked."""
    named = [f"the {name}" for name in dict.fromkeys(names)]
    if len(named) <= 1:
        return "".join(named)
    return ", ".join(named[:-1]) + " and " + named[-1]
