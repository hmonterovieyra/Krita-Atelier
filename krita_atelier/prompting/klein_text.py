"""The instructions FLUX.2 Klein receives for each operation (pure Python, stdlib only).

Klein edits "image 1" (the canvas or a crop of it) and follows plain instructions that name the
thing to change; it ignores a mark painted on a second image (checked on real images), so marked
operations send a crop centred on the mark and keep only the masked area of the result. Reference
images follow image 1. The user's own words are kept as written: Klein reads any language.
"""

KEEP = "Keep everything else unchanged, with the same lighting, perspective and style."
_MARKED = {
    "remove": "Remove {text} from the image and fill its place with a seamless continuation of the "
              "surrounding background. ",
    "replace": "Replace the main object in the center of the image with {text}. ",
    "modify": "{text}. ",
    "add": "Add {text} in the center of the image, standing naturally in the scene with matching "
           "light and shadows. ",
}


def _clean(text):
    return " ".join(str(text or "").split())


def marked_instruction(kind, text):
    """The instruction of a marked operation (remove, replace, modify, add); `text` is the user's
    words: what to remove, what to put instead, the change, or what to add."""
    if kind not in _MARKED:
        raise ValueError(f"unknown marked operation {kind!r}; expected one of {tuple(_MARKED)}")
    text = _clean(text).rstrip(".")
    if not text:
        raise ValueError(f"{kind} with FLUX.2 Klein needs a description")
    return _MARKED[kind].format(text=text) + KEEP


def style_instruction(phrase, description=""):
    """Repaint image 1 with a technique (its catalog phrase), keeping what it shows."""
    described = _clean(description)
    about = f" Description of the picture: {described}." if described else ""
    return (f"Repaint image 1 as {_clean(phrase)}.{about} Keep the composition, the subjects, "
            "their poses and the faces of the people; change only the painting technique.")


def face_instruction():
    """Put the face of image 2 on the person of image 1."""
    return ("Replace the face of the person in image 1 with the face of the person in image 2. "
            "Keep the pose, hair, expression direction, lighting, skin tone of the scene and "
            "everything else of image 1 unchanged.")


def create_prompt(prompt, phrases=()):
    """The text to image prompt: the user's words, then the technique phrases."""
    prompt = _clean(prompt)
    if not prompt:
        raise ValueError("creating needs a prompt")
    return ", ".join([prompt] + [_clean(p) for p in phrases if _clean(p)])
