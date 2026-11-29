"""What the Detect tab looks for, and the tree of what it found (pure Python: no Krita or PyQt5).

A listing is a list of (object, [parts]) in English, the words SAM 3.1 understands. It comes from
the local vision model (`list_objects`, which also reads what the user asked for), from the user's
own text (`parse_request`: "clock: dial, hands; person: face") or, without either, from
DEFAULT_LISTING. SAM 3.1 then finds every instance of each concept; `build_tree` hangs each part
from the smallest object of a kind that lists it and contains it.
"""
import base64
import re
from dataclasses import dataclass

from ..prompting.llm import LlmError, parse_json_object

MAX_OBJECTS = 8
MAX_PARTS = 8
CONTAINED = 0.6  # a part belongs to an object when this share of its box is inside the object's
DEFAULT_LISTING = [
    ("person", ["face", "hair", "eye", "hand", "foot", "clothing"]),
    ("animal", ["head", "eye", "paw", "tail"]),
]
_SYSTEM = (
    "You list what can be selected in an image for photo editing. Answer only with a JSON object: "
    '{"objects": [{"name": "woman", "label": "mujer", "parts": [{"name": "face", "label": "cara"}, '
    '{"name": "dress", "label": "vestido"}]}, {"name": "clock", "label": "reloj", '
    '"parts": [{"name": "dial", "label": "esfera"}]}]}\n'
    "Rules: only what is visible; \"name\" is a short English noun; \"label\" is the same noun in "
    "the user's language; people and animals first, with their body parts and clothing; for "
    "objects, their visible pieces; at most 8 objects and 8 parts each. When the user asks for "
    "something, include it, with its English name."
)
LANGUAGE_NAMES = {"es": "Spanish", "en": "English"}
# Common concepts in the user's language when the model gives no label (the default listing).
LABELS = {"es": {
    "person": "persona", "animal": "animal", "face": "cara", "hair": "pelo", "eye": "ojo",
    "eyes": "ojos", "hand": "mano", "hands": "manos", "foot": "pie", "feet": "pies",
    "clothing": "ropa", "head": "cabeza", "paw": "pata", "tail": "cola", "dress": "vestido",
    "woman": "mujer", "man": "hombre", "child": "niño", "dog": "perro", "cat": "gato",
    "bird": "pájaro", "clock": "reloj", "dial": "esfera", "arm": "brazo", "arms": "brazos",
    "leg": "pierna", "legs": "piernas", "mouth": "boca", "nose": "nariz", "ear": "oreja",
    "jacket": "chaqueta", "shirt": "camisa", "hat": "sombrero", "shoe": "zapato",
    "shoes": "zapatos", "tree": "árbol", "flower": "flor", "plant": "planta", "car": "auto",
    "wheel": "rueda", "window": "ventana", "door": "puerta", "table": "mesa", "chair": "silla",
    "lamp": "lámpara", "umbrella": "paraguas", "sky": "cielo", "wings": "alas", "body": "cuerpo",
}}


class InventoryError(RuntimeError):
    """The vision model gave no usable listing."""


@dataclass(frozen=True)
class Item:
    key: str  # unique: "<name>-<n>"
    name: str
    bbox: tuple  # x, y, width, height in document pixels
    parent: str = None  # key of the containing object, or None
    index: int = 0  # which instance of `name` SAM 3.1 returned (to find its mask)


def _word(text):
    return " ".join(str(text or "").lower().split())


class Listing(list):
    """A listing ([(object, [parts])], English names for SAM 3.1) with `labels`: name -> the same
    noun in the user's language, as the vision model gave it."""

    def __init__(self, pairs=(), labels=None):
        super().__init__(pairs)
        self.labels = dict(labels or {})


def label(name, labels, language):
    """What the list shows for `name`: the model's label, a known translation, or the name."""
    if language == "en":
        return name
    return labels.get(name) or LABELS.get(language, {}).get(name) or name


def _entry(raw):
    """(name, label) of an object or part given as a string or as {"name", "label"}."""
    if isinstance(raw, dict):
        return _word(raw.get("name")), str(raw.get("label") or "").strip()
    return _word(raw), ""


def _merge(pairs):
    """(object, parts) pairs with names lowercased, objects merged, duplicates and blanks dropped."""
    merged = {}
    for name, parts in pairs:
        name = _word(name)
        if not name:
            continue
        known = merged.setdefault(name, [])
        for part in parts:
            part = _word(part)
            if part and part != name and part not in known:
                known.append(part)
    return [(name, parts[:MAX_PARTS]) for name, parts in list(merged.items())[:MAX_OBJECTS]]


def list_objects(png, client, request="", language="en"):
    """The objects and parts of the image (PNG bytes) as the vision model sees them, as a Listing
    whose labels are in `language`."""
    text = f"List the objects and their parts. The user's language is {LANGUAGE_NAMES.get(language, 'English')}."
    if request.strip():
        text += f" The user asks for: {request.strip()}"
    message = {"role": "user", "content": text, "images": [base64.b64encode(png).decode()]}
    try:
        data = parse_json_object(client.chat([{"role": "system", "content": _SYSTEM}, message],
                                             json_mode=True))
    except LlmError as exc:
        raise InventoryError(f"the vision model gave no listing: {exc}") from exc
    objects = data.get("objects") if isinstance(data, dict) else None
    if not isinstance(objects, list):
        raise InventoryError("the vision model gave no listing of objects")
    pairs, labels = [], {}
    for raw in objects:
        if not isinstance(raw, dict):
            continue
        name, name_label = _entry(raw)
        parts = []
        for part in raw.get("parts") if isinstance(raw.get("parts"), list) else []:
            part_name, part_label = _entry(part)
            parts.append(part_name)
            if part_name and part_label:
                labels.setdefault(part_name, part_label)
        if name and name_label:
            labels.setdefault(name, name_label)
        pairs.append((name, parts))
    return Listing(_merge(pairs), labels)


def parse_request(text):
    """The user's own listing: "object: part, part; object" (also split by "." or new lines)."""
    pairs = []
    for chunk in re.split(r"[;.\n]", text or ""):
        name, _, parts = chunk.partition(":")
        if name.strip():
            pairs.append((name, [p for p in parts.split(",")]))
    return _merge(pairs)


def concepts(listing):
    """Every name to segment, once, in listing order."""
    out = []
    for name, parts in listing:
        for concept in (name, *parts):
            if concept not in out:
                out.append(concept)
    return out


def _inside(part, whole):
    px, py, pw, ph = part
    wx, wy, ww, wh = whole
    ix = max(0, min(px + pw, wx + ww) - max(px, wx))
    iy = max(0, min(py + ph, wy + wh) - max(py, wy))
    return pw * ph > 0 and ix * iy / (pw * ph) >= CONTAINED


def build_tree(listing, found):
    """Items for `found` ({concept: [bbox, ...]}): objects, each followed by its parts, then the
    parts no object contains. Keys are numbered per name in this order."""
    parts_of = dict(listing)
    containers = [(name, index, box) for name, _ in listing
                  for index, box in enumerate(found.get(name, ()))]
    parent_of = {}
    for name in concepts(listing):
        for index, box in enumerate(found.get(name, ())):
            holders = [(w * h, (oname, oindex)) for oname, oindex, (x, y, w, h) in containers
                       if oname != name and name in parts_of.get(oname, ())
                       and _inside(box, (x, y, w, h))]
            if holders:
                parent_of[(name, index)] = min(holders)[1]
    order, children = [], {}
    for (name, index), holder in parent_of.items():
        children.setdefault(holder, []).append((name, index))
    for name, parts in listing:
        for index, _ in enumerate(found.get(name, ())):
            if (name, index) in parent_of:
                continue
            order.append(((name, index), None))
            kids = sorted(children.get((name, index), ()),
                          key=lambda kid: (parts.index(kid[0]), kid[1]))
            order.extend((kid, (name, index)) for kid in kids)
    placed = {entry for entry, _ in order}
    order.extend(((name, index), None) for name in concepts(listing)
                 for index, _ in enumerate(found.get(name, ())) if (name, index) not in placed)
    counts, keys, items = {}, {}, []
    for (name, index), holder in order:
        counts[name] = counts.get(name, 0) + 1
        keys[(name, index)] = f"{name}-{counts[name]}"
        items.append(Item(keys[(name, index)], name, tuple(found[name][index]),
                          keys.get(holder) if holder else None, index))
    return items
