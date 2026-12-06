"""The instructions FLUX.2 Klein receives for each operation (pure Python, stdlib only).

Klein edits "image 1" (the canvas or a crop of it) and follows plain instructions that name the
thing to change; it ignores a mark painted on a second image (checked on real images), so marked
operations send a crop centred on the mark and keep only the masked area of the result. Reference
images follow image 1. The user's own words are kept as written: Klein reads any language.
"""
import re

KEEP = "Keep everything else unchanged, with the same lighting, perspective and style."
_MARKED = {
    "remove": "Remove {text} from the image and fill its place with a seamless continuation of the "
              "surrounding background. ",
    "replace": "Replace the main object in the center of the image with {text}. ",
    "modify": "{text}. ",
    "add": "Add {text} in the center of the image, standing naturally in the scene with matching "
           "light and shadows. ",
}


# Where the light comes from, as the photo is seen (workbench.geometry.LIGHT_SIDES).
_ADD_LIGHT = {"left": "the left of the image", "right": "the right of the image",
              "top": "above, high overhead", "bottom": "below, from underneath",
              "behind": "behind it, backlit, with a bright rim around its outline"}


def _clean(text):
    return " ".join(str(text or "").split())


def marked_instruction(kind, text, light_from=None, height_share=None):
    """The instruction of a marked operation (remove, replace, modify, add); `text` is the user's
    words: what to remove, what to put instead, the change, or what to add. Add takes where the
    light comes from (`light_from`, as the photo is seen; without it the light is the scene's)
    and how tall the object is (`height_share` of the image height: Klein ignores a mark, the
    crop is centred on it)."""
    if kind not in _MARKED:
        raise ValueError(f"unknown marked operation {kind!r}; expected one of {tuple(_MARKED)}")
    if light_from is not None and (kind != "add" or light_from not in _ADD_LIGHT):
        raise ValueError(f"only add takes a light, one of {tuple(_ADD_LIGHT)}; got {light_from!r}")
    if height_share is not None and (kind != "add" or not 0 < height_share <= 1):
        raise ValueError(f"only add takes a height share in (0, 1]; got {height_share!r}")
    text = _clean(text).rstrip(".")
    if not text:
        raise ValueError(f"{kind} with FLUX.2 Klein needs a description")
    if light_from is None and height_share is None:
        return _MARKED[kind].format(text=text) + KEEP
    size = (f", about {round(100 * height_share)}% of the image height tall with its feet near the "
            "bottom of the middle" if height_share is not None else "")
    light = (f", lit from {_ADD_LIGHT[light_from]}, with its shadow falling away from that light"
             if light_from is not None else " with matching light and shadows")
    return f"Add {text} in the center of the image{size}, standing naturally in the scene{light}. " \
        + KEEP


# fal's object-remove LoRA for Klein 4B (workflows.REMOVE_LORA) was trained on this one prompt,
# with the object framed by a red box.
REMOVE_HIGHLIGHTED = "Remove the highlighted object from the scene"
ERASE_MASKED = ("Remove the object under the white area of the mask (second image), including its "
                "shadow and reflection, and fill that area naturally with the surrounding "
                "background.")  # erase-v1's (workflows.ERASE_LORA): checked on real photos


def fill_instruction(fill_with=""):
    """Remove without naming: the mark is covered by a flat grey patch before Klein sees it, and
    Klein fills the patch (for what is hard to name, e.g. an arm cut by the frame). `fill_with`
    names what goes there instead (e.g. "the beige wall"): without it Klein continues whatever
    surrounds the patch, a person included (checked on a real photo)."""
    fill_with = _clean(fill_with).rstrip(".")
    if fill_with:
        return (f"Fill the flat grey patch in image 1 with {fill_with}; do not extend people, hair "
                "or clothes into the patch. " + KEEP)
    return ("Fill the flat grey patch in image 1 with a seamless continuation of the surrounding "
            "background, matching its texture, lighting and perspective; nothing remains where the "
            "patch was. " + KEEP)


def limbs_instruction(text):
    """Fix limbs: the marked limb was erased before Klein sees the picture (workflows.klein_edit
    `erase`), so the user's words (`text`) say how it should be. Required: with a generic text
    ("correct anatomy, natural for her pose") Klein drew no legs on a real gymnast and an extra
    head on a breakdancer; with the position written ("both legs together raised straight up")
    it drew two clean legs (2026-12-04)."""
    text = _clean(text).rstrip(".")
    if not text:
        raise ValueError("fix limbs needs how the limb should be")
    # the words follow a colon, so an order the local model kept ("correct the legs to be
    # together") reads as well as a description; on real images both drew two clean legs and a
    # breakdancer's "legs spread in a V" stayed a V (2026-12-05)
    return (f"Draw the person's missing limbs exactly as described: {text}. Correct human "
            "anatomy, matching the person's body, skin and clothes. " + KEEP)


def style_instruction(phrase, description=""):
    """Repaint image 1 with a technique (its catalog phrase), keeping what it shows."""
    described = _clean(description)
    about = f" Description of the picture: {described}." if described else ""
    return (f"Repaint image 1 as {_clean(phrase)}.{about} Keep the composition, the subjects, "
            "their poses and the faces of the people; change only the painting technique.")


# A catalog phrase names what the painter painted ("sensual stylized figures", "ballet dancers"):
# with Klimt's, Klein painted his figures into a plain background, with or without the painting
# (seeds 3, 7, 11, 2026-12-04); without that clause and with the painting it did not.
_PEOPLE = re.compile(
    r"\b(?:figures?|people|persons?|nudes?|wom[ae]n|m[ae]n|faces?|heads|bodies|limbs|"
    r"(?:self-)?portraits?|peasants?|dancers?|dances?|eyebrows|bathers?|crowds?|children|kids|beauties|bijin-ga|"
    r"saints?|madonnas?|angels?|workers|somnambulists?)\b", re.IGNORECASE)


def _paint_only(phrase):
    """`phrase` without the clauses that name people; the first one ("painting in the style of
    …") always stays, a painter's name may hold such a word."""
    head, *rest = [part.strip() for part in _clean(phrase).split(",")]
    return ", ".join([head] + [part for part in rest if part and not _PEOPLE.search(part)])


def painting_instruction(phrase, description=""):
    """Repaint image 1 with the paint of image 2, a detail of a real painting (catalog.paintings):
    its brushwork and palette, nothing of what it shows. The whole painting leaked its content and
    the painter's face into the picture; a detail with only paint did not (measured 2026-11-29)."""
    described = _clean(description)
    about = f" Description of the picture: {described}." if described else ""
    return ("Image 2 is a detail of a painting. Repaint image 1 with the brushwork, colour palette, "
            f"texture and paint handling of image 2 ({_paint_only(phrase)}).{about} Keep the "
            "composition, the subjects, their poses and the faces of the people of image 1; take "
            "nothing else from image 2.")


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


def integrate_instruction(text, light_from):
    """Make the marked object (`text`, optional) belong to the scene: its light, colour, shadows,
    sharpness and malformed parts, keeping what it is and where it stands."""
    if light_from not in _ADD_LIGHT:
        raise ValueError(f"light_from must be one of {tuple(_ADD_LIGHT)}, got {light_from!r}")
    thing = _clean(text).rstrip(".") or "the object in the center of the image"
    side = {"left": "the left", "right": "the right"}.get(light_from, _ADD_LIGHT[light_from])
    return (f"Make {thing} belong to the scene: match the scene's lighting coming from "
            f"{side}, its colour grading, sharpness and grain; add natural contact shadows "
            "where it touches other surfaces; fix any malformed or badly drawn parts. Keep its "
            "shape, pose, identity and position. " + KEEP)


def skin_tone_instruction(words):
    """Portrait's realistic skin tone: Klein repaints the person with that tone (only the colours
    of its skin are taken: it also turns the face, checked on a real photo)."""
    words = _clean(words).rstrip(".")
    if not words:
        raise ValueError("a skin tone needs its words")
    return (f"Change the skin tone of the person in image 1 to {words}, with natural, realistic "
            "skin shading, highlights and texture on the face, neck and chest. Keep the face "
            "shape, features, expression, eyes, teeth, hair, jewellery, clothes and everything "
            "else exactly unchanged, with the same lighting and photo style.")


def background_instruction(words):
    """Background Studio's generated background: Klein repaints the photo with a new background
    and the subject as it is (the subject's own layer stays over it)."""
    words = _clean(words).rstrip(".")
    if not words:
        raise ValueError("a new background needs its words")
    return (f"Replace the background behind the main subject of image 1 with {words}. Keep the "
            "subject exactly unchanged: the same pose, face, hair, clothes, size, position and "
            "edges. Light the new background so it matches the subject, with the same "
            "perspective and photo style.")


def wardrobe_instruction(words, reference=False, garment="clothes"):
    """Wardrobe: new clothes on the person, the rest kept; `reference`: a garment photo is image 2.
    A `garment` other than all the clothes is named: told only "the clothes", Klein repainted the
    whole outfit and the garment's mask kept a cut piece of it (seen on real photos)."""
    words = _clean(words).rstrip(".")
    if not words and not reference:
        raise ValueError("new clothes need their words or a garment photo")
    # a garment photo is the new garment; the words only describe it (never a second outfit)
    new = ", ".join(filter(None, ["the garment shown in image 2" if reference else "", words]))
    if garment and garment != "clothes":
        return (f"Change only the {garment} of the person in image 1 to {new}. Keep the rest of "
                "the clothes, the face, hair, hands, skin, pose, body shape and background "
                "exactly unchanged; the folds and shadows of the new garment follow the body and "
                f"the light of the photo. The new {garment} covers the body at least as much as "
                "the original one.")
    return (f"Change the clothes of the person in image 1 to {new}. Keep the face, hair, "
            "hands, skin, pose, body shape and background exactly unchanged; the folds and "
            "shadows of the new clothes follow the body and the light of the photo. The new "
            "clothes cover the body at least as much as the original clothes.")


def hair_instruction(words):
    """Hair: a new hairstyle or colour, the face and the rest kept."""
    words = _clean(words).rstrip(".")
    if not words:
        raise ValueError("a new hairstyle needs its words")
    return (f"Change only the hair of the person in image 1 to {words}. Keep the face, its "
            "features and expression, the skin, the head position, the clothes, the light and "
            "the background exactly unchanged; the hair is lit like the rest of the photo.")


# How strong the new expression is, 1 to 5 (3 the words as they are): Klein's distilled model
# cannot change a face part way (a partial denoise gives the photo back), so it is said in words.
EXPRESSION_INTENSITIES = (1, 2, 3, 4, 5)
_INTENSITY = {1: "a barely visible hint of {words}, almost the same expression as before",
              2: "a subtle, slight version of {words}",
              3: "{words}",
              4: "a clear, pronounced version of {words}",
              5: "a strong, exaggerated, very intense version of {words}"}


def expression_instruction(words, intensity=3, extra=""):
    """Expression: a new facial expression, the identity and the rest kept; `intensity` 1 (a
    hint) to 5 (exaggerated) applies to the emotion `words`; `extra` (what the eyes or the mouth
    do, the user's words) follows as it is. Either may be empty, not both."""
    if type(intensity) is not int or intensity not in _INTENSITY:
        raise ValueError(f"intensity must be one of {EXPRESSION_INTENSITIES}, got {intensity!r}")
    words, extra = _clean(words).rstrip("."), _clean(extra).rstrip(".")
    if not words and not extra:
        raise ValueError("a new expression needs its words")
    parts = [_INTENSITY[intensity].format(words=words)] if words else []
    parts += [extra] if extra else []
    words = "; ".join(parts)
    return (f"Change only the facial expression of the person in image 1: {words}. Keep the "
            "identity, face shape and features, the hair, the skin, the head position, the "
            "light and the background exactly unchanged.")


def sky_instruction(words):
    """Landscape's new sky: Klein repaints the photo with that sky (only its sky is kept)."""
    words = _clean(words).rstrip(".")
    if not words:
        raise ValueError("a new sky needs its words")
    return (f"Replace the sky in image 1 with {words}. Remove the cables and wires that cross the "
            "sky. Keep the buildings, trees, poles, people, water and everything else exactly "
            "unchanged, with the same perspective and photo style.")


def water_instruction(words):
    """Landscape's new water: Klein repaints the photo with that water (only its water is kept)."""
    words = _clean(words).rstrip(".")
    if not words:
        raise ValueError("a new water needs its words")
    return (f"Replace the water in image 1 with {words}. Keep the coast, rocks, boats, buildings, "
            "the sky and everything else exactly unchanged, with the same perspective and photo "
            "style.")


PHOTO = ("Turn image 1 into a real photograph taken with a camera. Keep the composition, the "
         "people, their faces and poses, the objects and where everything is. Keep exactly what "
         "each person wears, or does not wear, as in image 1: do not add, remove or change "
         "clothing. Remove any "
         "painted, drawn or pasted look: give the whole scene one consistent light, matching "
         "shadows and reflections, true-to-life colours, natural texture and detail, and the "
         "focus and grain of one camera.")


_ORDERS = ("add", "change", "check", "correct", "delete", "erase", "fix", "keep", "make", "put",
           "remove", "replace", "take", "turn")  # first words of an instruction, not a description


def photo_instruction(description=""):
    """Back to photo: the canvas repainted as one real photograph; `description` (optional)
    says what it shows, or, when it starts with an order ("Remove the vehicles"), what else to
    do (seen in real use: "It shows Remove the vehicles")."""
    text = _clean(description).rstrip(".")
    if not text:
        return PHOTO
    if text.split()[0].lower().strip(",:;") in _ORDERS:
        return f"{PHOTO} Also: {text}."
    return f"{PHOTO} It shows {text}."


CLEAN_FILL = ("Fill where they were with what is behind them, continuing the sky, the walls and "
              "the ground.")


def clean_instruction(things, kept=()):
    """Remove clutter: Klein takes `things` (what to remove, e.g. "the utility poles") out of
    the whole photo, with no mask, and keeps `kept` (e.g. "the buildings"), the sky, the colours
    and the light. Checked on a real street: naming nothing to keep made it leave the cables and
    repaint the sky; naming what was to be removed as kept made it keep it."""
    things = [_clean(thing).rstrip(".") for thing in things]
    things = [thing for thing in things if thing]
    if not things:
        raise ValueError("clean up needs at least one thing to remove")
    kept = [_clean(thing).rstrip(".") for thing in kept if _clean(thing)]
    keep = ", ".join(kept + ["the sky", "the colours", "the light and the shadows"])
    return (f"Remove from the photo: {'; '.join(things)}. {CLEAN_FILL} Keep everything else "
            f"exactly as it is: {keep}. Do not add anything.")


DEVELOP_GOALS = {  # what only a model can do (no filter recovers a blown sky), in this order
    "hdr": "a natural HDR look, as if exposed for both the shadows and the highlights: open up "
           "the dark shadows and recover the detail in the bright highlights",
    "sky": "recover the sky: real blue colour and cloud detail where it is washed out or white",
    "haze": "clear the haze: crisp clear air and deeper colours in the distance",
}
_DEVELOP_SLIDERS = (  # (control, said when above zero, said when below); detail is not said:
    # only Klein's light is kept and the photo's own detail comes back
    ("brightness", "make the exposure brighter", "make the exposure darker"),
    ("contrast", "raise the contrast", "lower the contrast"),
    ("shadows", "open up the shadows", None),
    ("highlights", "bring down the highlights", None),
    ("local_contrast", "add local contrast and depth", None),
    ("vibrance", "make the colours more vibrant", "mute the colours"),
)
DEVELOP_KEEP = ("Keep everything in the photo exactly as it is: the people, their faces, the "
                "objects, the composition and the textures. Change only the exposure, the tones "
                "and the colours.")


def _degree(value):
    size = abs(value)
    return " slightly" if size <= 30 else " strongly" if size > 70 else ""


def develop_instruction(goals, develop):
    """Develop with Klein: the ticked `goals` (DEVELOP_GOALS keys) and the moved sliders of
    `develop` (imaging.tone.Develop), each said with its degree, as one instruction.
    ValueError for an unknown goal or when nothing is asked."""
    unknown = [goal for goal in goals if goal not in DEVELOP_GOALS]
    if unknown:
        raise ValueError(f"unknown develop goals {unknown}; expected some of {tuple(DEVELOP_GOALS)}")
    parts = [phrase for goal, phrase in DEVELOP_GOALS.items() if goal in goals]
    for control, up, down in _DEVELOP_SLIDERS:
        value = getattr(develop, control)
        said = up if value > 0 else down if value < 0 else None
        if said:
            parts.append(said + _degree(value))
    if not parts:
        raise ValueError("developing with Klein needs a goal or a moved slider")
    return f"Develop image 1 as a photograph: {'; '.join(parts)}. {DEVELOP_KEEP}"
