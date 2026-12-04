"""What dirties a photo, for Landscape > Clean up the scene > Remove clutter (pure Python, stdlib only).

Each category is looked for with SAM 3.1 through its concepts (English nouns SAM knows); the
found masks become the cleanup mark, which the user retouches before the fill.
"""
import base64
from dataclasses import dataclass

from ..prompting.llm import LlmError, OllamaClient, parse_json_object
from .analyze import VisionError


@dataclass(frozen=True)
class Category:
    key: str
    concepts: tuple
    ticked: bool = True  # ticked when the tab opens
    seen_as: str = ""  # what the vision model is asked to look for


CATEGORIES = (
    Category("cables", ("power line", "cable"), seen_as="electric cables or power lines hanging outdoors between poles or buildings"),
    Category("poles", ("utility pole",), seen_as="utility or electricity poles"),
    Category("lamps", ("street lamp",), seen_as="street lamps"),
    Category("signs", ("traffic sign", "signboard"), seen_as="traffic signs or street signboards outdoors"),
    Category("trash", ("trash", "trash bag", "plastic bottle"),
             seen_as="litter, garbage bags or thrown away bottles"),
    Category("cones", ("traffic cone", "barrier"), seen_as="traffic cones or road barriers"),
    Category("antennas", ("antenna", "air conditioner"),
             seen_as="roof antennas or outdoor air conditioner units"),
    Category("people", ("person",), ticked=False, seen_as="people"),  # often the subject
    Category("cars", ("car",), ticked=False, seen_as="cars"),
)
_BY_KEY = {category.key: category for category in CATEGORIES}
_BY_CONCEPT = {}
for _category in CATEGORIES:
    for _concept in _category.concepts:
        _BY_CONCEPT.setdefault(_concept, _category.key)


def category_of(concept):
    """The key of the category that looks for `concept` (the concept itself when none does)."""
    return _BY_CONCEPT.get(concept, concept)


def concepts(keys):
    """The SAM concepts of the chosen categories, in catalog order, without repeats."""
    keys = list(keys)
    unknown = [key for key in keys if key not in _BY_KEY]
    if unknown:
        raise ValueError(f"unknown clutter categories {unknown}; expected some of {tuple(_BY_KEY)}")
    if not keys:
        raise ValueError("clean up needs at least one category to look for")
    chosen = set(keys)
    found = [concept for category in CATEGORIES if category.key in chosen
             for concept in category.concepts]
    return list(dict.fromkeys(found))


_PRESENT_PROMPT = (
    "Look at the photo. For each question answer true or false; answer true only when you clearly "
    "see it. Answer only JSON: {{{questions}}}"
)


def present(png, keys, client=None):
    """The ticked kinds (`keys`) the local vision model sees in the photo, in catalog order:
    SAM 3.1 finds something for every prompt (a wall scored over 0.7 as a signboard), so only
    these are looked for. One true/false question per kind at temperature 0: a list of kinds to
    pick from made gemma3:4b say yes to cables in a photo of two people. VisionError when the
    model fails."""
    keys = list(keys)
    concepts(keys)  # validates the keys
    asked = [category for category in CATEGORIES if category.key in keys]
    return ask_present(png, [(c.key, c.seen_as) for c in asked], client)


def ask_present(png, questions, client=None):
    """The keys of `questions` ([(key, what it is)]) the local vision model answers true for,
    in their order; one true/false question each, at temperature 0. VisionError when the model
    fails."""
    asked = ", ".join(f'"{key}": bool' for key, _ in questions)
    kinds = "; ".join(f"{key} = {seen}" for key, seen in questions)
    message = {"role": "user",
               "content": _PRESENT_PROMPT.format(questions=asked) + " Where: " + kinds + ".",
               "images": [base64.b64encode(png).decode()]}
    client = client or OllamaClient()
    try:
        answer = parse_json_object(client.chat([message], json_mode=True, temperature=0))
    except LlmError as exc:
        raise VisionError(f"vision model failed: {exc}") from exc
    return [key for key, _ in questions if answer.get(key) is True]