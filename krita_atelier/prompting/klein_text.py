"""The instructions FLUX.2 Klein receives for each operation (pure Python, stdlib only).

Klein edits "image 1" (the canvas or a crop of it); for marked operations "image 2" is the same
picture with the mark painted red, so the model knows where to act. Reference images follow.
The user's own words are kept as written: Klein's text encoder reads any language.
"""

KEEP = "Keep everything outside it unchanged, with the same lighting, perspective and style."
_MARKED = {
    "remove": "Remove what is inside the red area of image 2 from image 1{hint} and fill that area "
              "with a seamless continuation of the surrounding background. ",
    "replace": "In image 1, replace what is inside the red area of image 2 with: {text}. ",
    "modify": "In image 1, change what is inside the red area of image 2: {text}. ",
    "add": "In image 1, add {text} inside the red area of image 2, standing naturally in the "
           "scene with matching light and shadows. ",
}


def _clean(text):
    return " ".join(str(text or "").split())


def marked_instruction(kind, text):
    """The instruction of a marked operation (remove, replace, modify, add); `text` is the user's
    description (optional for remove, where it names what to take away)."""
    if kind not in _MARKED:
        raise ValueError(f"unknown marked operation {kind!r}; expected one of {tuple(_MARKED)}")
    text = _clean(text)
    if kind != "remove" and not text:
        raise ValueError(f"{kind} needs a description")
    hint = f" ({text})" if text else ""
    return _MARKED[kind].format(text=text, hint=hint) + KEEP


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
