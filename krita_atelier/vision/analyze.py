"""Reference analysis through the local vision model (Ollama, stdlib only, no Krita or PyQt5).

The model describes one image as a small JSON object; this adapter normalizes it so the interview
and the operations can trust the shape: text fields are strings, the palette is `#rrggbb`, and
every bounding box is [x, y, width, height] normalized to the image (0..1).
"""
import base64
import re
from dataclasses import dataclass
from pathlib import Path

from ..prompting.llm import LlmError, OllamaClient, parse_json_object

ASPECTS = ("subjects", "faces", "pose", "composition", "palette", "lighting", "clothing",
           "objects", "background", "style")  # what the interview can take from a reference

_HEX = re.compile(r"^#[0-9a-f]{6}$")


class VisionError(RuntimeError):
    pass


@dataclass
class ReferenceAnalysis:
    data: dict
    path: str = ""
    kind: str = "reference"


_SYSTEM = (
    "You analyze reference images for a painting and photo pipeline. Look at the image and "
    "answer only with a JSON object with these keys:\n"
    '{"caption": "one sentence", "subjects": ["cat", "table"], '
    '"faces": [{"description": "front-facing man, beard", "bbox": [x, y, width, height]}], '
    '"pose": "standing, arms crossed", "composition": "centered, low horizon", '
    '"palette": ["#aabbcc"], "lighting": "soft window light from the left", '
    '"style": "photograph", "medium": "digital photo", "clothing": "blue jacket", '
    '"background": "kitchen with shelves", '
    '"objects": [{"name": "coffee cup", "bbox": [x, y, width, height]}]}\n'
    "Rules: describe only what is visible; do not invent people or objects. Every bbox is "
    "normalized to the image (numbers between 0 and 1). Use [] or \"\" when something is absent. "
    "The palette has at most six dominant colours as #rrggbb."
)


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _texts(value):
    if not isinstance(value, list):
        return []
    return [text for text in (_text(item) for item in value) if text]


def _box(value):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        x, y, width, height = (float(number) for number in value)
    except (TypeError, ValueError):
        return None
    return [min(1.0, max(0.0, round(x, 4))), min(1.0, max(0.0, round(y, 4))),
            min(1.0, max(0.0, round(width, 4))), min(1.0, max(0.0, round(height, 4)))]


def _boxed(value, name_key):
    """Entries with a non-empty name/description and an optional, valid box."""
    if not isinstance(value, list):
        return []
    entries = []
    for item in value:
        if not isinstance(item, dict):
            continue
        name = _text(item.get(name_key))
        if not name:
            continue
        entry = {name_key: name}
        box = _box(item.get("bbox"))
        if box is not None and box[2] > 0 and box[3] > 0:
            entry["bbox"] = box
        entries.append(entry)
    return entries


def _palette(value):
    if not isinstance(value, list):
        return []
    colors = [color.lower() for color in (_text(item) for item in value) if _HEX.match(color.lower())]
    return colors[:6]


def normalize(data):
    """A dict with every analysis key, cleaned of anything the model got wrong."""
    return {
        "caption": _text(data.get("caption")),
        "subjects": _texts(data.get("subjects")),
        "faces": _boxed(data.get("faces"), "description"),
        "pose": _text(data.get("pose")),
        "composition": _text(data.get("composition")),
        "palette": _palette(data.get("palette")),
        "lighting": _text(data.get("lighting")),
        "clothing": _text(data.get("clothing")),
        "objects": _boxed(data.get("objects"), "name"),
        "background": _text(data.get("background")),
        "style": _text(data.get("style")),
        "medium": _text(data.get("medium")),
    }


def aspects_present(data):
    """The aspects of `ASPECTS` this analysis actually found (with content), in a fixed order."""
    return [aspect for aspect in ASPECTS if data.get(aspect)]


def _read(source):
    if isinstance(source, (bytes, bytearray)):
        return bytes(source), ""
    path = Path(source)
    return path.read_bytes(), str(path)


def analyze_image(source, client=None, kind="reference"):
    """Analyze one image (a path or its bytes); VisionError when the model is unusable."""
    client = client or OllamaClient()
    raw, path = _read(source)
    message = {"role": "user", "content": "Analyze this image.",
               "images": [base64.b64encode(raw).decode()]}
    try:
        content = client.chat([{"role": "system", "content": _SYSTEM}, message], json_mode=True)
        data = parse_json_object(content)
    except LlmError as exc:
        raise VisionError(f"vision model failed: {exc}") from exc
    return ReferenceAnalysis(data=normalize(data), path=path, kind=kind)


_PHOTO_SYSTEM = (
    "You describe a picture so it can be turned into a real photograph that keeps it. In one "
    "or two plain English sentences (at most 60 words) say: the subjects and what they do or "
    "wear, their colours, the setting and the light (time of day, where it comes from). Name "
    "colours with words. Describe only what is visible; do not invent anything. Do not name a "
    "medium or a style (painting, drawing, sketch, cartoon, render, illustration). Answer with "
    "the sentences only."
)


_LEAD_IN = re.compile(r"^(?:the|this)\s+(?:image|picture|painting|drawing|photo|scene)\s+"
                      r"(?:shows|depicts|features)\s+", re.IGNORECASE)


def describe_for_photo(source, client=None):
    """Back to photo with nothing written: what the picture shows (subjects, colours, setting,
    light) in plain words, with no medium or style; VisionError when the model gives none."""
    client = client or OllamaClient()
    raw, _path = _read(source)
    message = {"role": "user", "content": "Describe this picture.",
               "images": [base64.b64encode(raw).decode()]}
    try:
        content = client.chat([{"role": "system", "content": _PHOTO_SYSTEM}, message])
    except LlmError as exc:
        raise VisionError(f"vision model failed: {exc}") from exc
    text = " ".join(str(content or "").split()).strip("\"' ")
    # Back to photo says "It shows …": a lead-in like "The image shows" would be said twice
    text = _LEAD_IN.sub("", text)
    text = text[:1].upper() + text[1:]
    if not text:
        raise VisionError("the vision model gave no description")
    return text


def analyze_references(sources, client=None):
    """One analysis per reference image, in the order the user added them."""
    client = client or OllamaClient()
    return [analyze_image(source, client=client) for source in sources]


_MOOD_SYSTEM = (
    "These images are a mood board for a new picture. Describe the look they share as short "
    "English visual phrases for an image prompt, comma-separated, at most 25 words: light, "
    "colour, atmosphere, texture and finish. Never name people, subjects or objects. Answer only "
    'with a JSON object: {"mood": "..."}'
)


def describe_mood(sources, client=None):
    """The look the reference images share, as English prompt phrases, from one request with
    every image; VisionError when the model fails or answers nothing."""
    client = client or OllamaClient()
    images = [base64.b64encode(_read(source)[0]).decode() for source in sources]
    message = {"role": "user", "content": "Describe the shared look of these images.",
               "images": images}
    try:
        content = client.chat([{"role": "system", "content": _MOOD_SYSTEM}, message], json_mode=True)
        mood = _text(parse_json_object(content).get("mood"))
    except LlmError as exc:
        raise VisionError(f"vision model failed: {exc}") from exc
    mood = ", ".join(part.strip() for part in mood.split(",") if part.strip())
    if not mood:
        raise VisionError("the vision model described no mood")
    return mood


_MARKED_SYSTEM = (
    "The image is a crop of a picture. A bright green outline surrounds the area the user marked; "
    "the outline is not part of the picture. Name everything inside the green outline as one "
    "short, specific English noun phrase (at most 15 words: kind, colour, material, what it is "
    "doing). When the outline holds several things or an object with its parts, name them all "
    "together, never only the smallest or most striking part: e.g. 'the glass of juice with a "
    "pink straw', 'the red metal lamp post' or 'the man in a blue jacket sitting on the bench'. "
    "Ignore everything outside the outline, even if it is larger or more striking, and do not "
    "describe the background. Answer only with a JSON object: "
    '{"object": "..."}'
)


def describe_marked(source, client=None):
    """What the user marked, as a short English noun phrase for FLUX.2 Klein's Remove (it needs
    the thing named); VisionError when the model fails or names nothing."""
    client = client or OllamaClient()
    raw, _ = _read(source)
    message = {"role": "user", "content": "Name everything inside the green outline.",
               "images": [base64.b64encode(raw).decode()]}
    try:
        content = client.chat([{"role": "system", "content": _MARKED_SYSTEM}, message],
                              json_mode=True)
        name = _text(parse_json_object(content).get("object"))
    except LlmError as exc:
        raise VisionError(f"vision model failed: {exc}") from exc
    name = " ".join(name.split()).rstrip(".")
    if not name:
        raise VisionError("the vision model named nothing in the marked area")
    return name


_POINTED_SYSTEM = {
    "stroke": ("A bright green stroke is painted on the picture to point at something; the stroke "
               "is not part of the picture."),
    "outline": ("A bright green outline surrounds the area the user selected; the outline is not "
                "part of the picture."),
}
_POINTED_ASK = (
    " Name the animal or object it points at, as the short English noun an object detector looks "
    "for (one to three words, e.g. 'cat', 'teapot', 'brown dog'). Never name the background, the "
    "floor, a body part or the mark. Answer only with a JSON object: {\"object\": \"...\"}"
)


def name_pointed(source, client=None, pointer="stroke"):
    """The animal or object a green stroke (Humanize's "who" mark) or outline (a selection)
    points at, as a short English noun for SAM 3 and Klein; VisionError when the model fails or
    names nothing. One stroke at a time: with strokes on a cat and a teapot it named one."""
    if pointer not in _POINTED_SYSTEM:
        raise ValueError(f"pointer must be one of {sorted(_POINTED_SYSTEM)}, got {pointer!r}")
    client = client or OllamaClient()
    raw, _ = _read(source)
    message = {"role": "user", "content": f"What does the green {pointer} point at?",
               "images": [base64.b64encode(raw).decode()]}
    try:
        system = {"role": "system", "content": _POINTED_SYSTEM[pointer] + _POINTED_ASK}
        content = client.chat([system, message], json_mode=True)
        name = _text(parse_json_object(content).get("object"))
    except LlmError as exc:
        raise VisionError(f"vision model failed: {exc}") from exc
    name = " ".join(name.split()).strip(" .")
    if not name:
        raise VisionError("the vision model named nothing where the mark points")
    return name


_MEDIUM_SYSTEM = (
    "You tell what kind of picture an image is. Answer only with a JSON object: "
    '{"photo": true or false, "medium": "..."}. "photo" is true only for a real photograph '
    "taken with a camera; false for any drawing, painting, illustration, cartoon or 3D render. "
    '"medium" names the technique in two to four English words, e.g. "digital photo", '
    '"pencil sketch", "watercolor painting", "oil painting", "cartoon illustration", '
    '"ink drawing", "3D render".'
)


def picture_medium(source, client=None):
    """(photo, technique) of a picture: whether it is a real photograph and its technique in a few
    English words, lower case ("pencil sketch"), so Humanize keeps the picture's style; VisionError
    when the model fails, answers no yes/no, or names no technique for a drawing."""
    client = client or OllamaClient()
    raw, _ = _read(source)
    message = {"role": "user", "content": "Is this a real photograph? What is its technique?",
               "images": [base64.b64encode(raw).decode()]}
    try:
        content = client.chat([{"role": "system", "content": _MEDIUM_SYSTEM}, message],
                              json_mode=True)
        data = parse_json_object(content)
    except LlmError as exc:
        raise VisionError(f"vision model failed: {exc}") from exc
    photo = data.get("photo")
    if not isinstance(photo, bool):
        raise VisionError("the vision model did not say whether the picture is a photo")
    words = " ".join(_text(data.get("medium")).lower().split()).strip(" .")
    if not photo and not words:
        raise VisionError("the vision model named no technique for the drawing")
    return photo, words
