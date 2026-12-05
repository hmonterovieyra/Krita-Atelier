"""Humanize: the FLUX.2 Klein instruction that gives an animal or an object human traits (pure
Python, stdlib only).

The user ticks which traits change (eyes, smile, face, arms and hands, standing upright, body
proportions, skin, clothes) and sets how strongly. Klein's distilled model cannot regenerate a
picture part way, and degree words alone ("half human", "strongly human") gave the same cat at 50,
75 and 100 %; naming a different trait per level did grow the change step by step (paws with
longer toes, then hands, then human arms; a faint smile, then a grin showing teeth), on a real
photo and a pencil drawing (2026-12-04). So each trait has its own words at four levels.

From the arms on, one sentence naming the result (a half-human, then an anthropomorphic character
standing upright) followed by the traits changed a real cat where separate sentences hardly did.
Animals and objects have their own words: the animal words (fur, ears, tail) turned a teapot into
a cat. Saying what an animal keeps stopped the small changes, so its traits are named only once its
body changes. The picture's style is named when known (Medium): without it a pencil drawing became
a coloured cartoon at full strength, and "keep the style" alone turned a real photo into a drawing.
"""
from dataclasses import dataclass

KINDS = ("animal", "object")
ASPECTS = ("eyes", "expression", "face", "limbs", "legs", "posture", "proportions", "skin", "clothing")
DEFAULT_ASPECTS = ("eyes", "expression", "face", "limbs")
LEVELS = ("subtle", "moderate", "strong", "full")  # strength 1-25, 26-50, 51-75, 76-100
TRAITS = ("fur", "ears", "tail")  # what an animal may keep

_ANIMAL = {  # each trait at the four levels
    "eyes": ("slightly rounder, more expressive eyes", "human-like eyes with eyebrows",
             "human eyes with eyebrows and eyelashes",
             "fully human eyes with white sclera, eyebrows and eyelashes"),
    "expression": ("a faint smile", "a clear smile", "a wide human smile",
                   "a broad human smile showing teeth"),
    "face": ("a slightly flatter muzzle", "a small human-like nose",
             "a human-like face with a human nose and lips",
             "a human face shape with cheeks, a human nose and lips, only its fur and ears left "
             "of the animal"),
    # open hands held in front of the chest: "lifted off the ground" kept a lying cat's paws and
    # added a third leg, "raised" kept a lying dog's front legs beside the new arms (2026-12-05)
    "limbs": ("front paws with longer, finger-like toes",
              "human arms with open human hands with five long fingers and a thumb in place of its "
              "front legs, the hands held up in front of its chest",
              "human arms with open human hands with five fingers and a thumb in place of its front "
              "legs, the hands held up in front of its chest",
              "long human arms and shoulders with big open human hands with five fingers and a "
              "thumb in place of its front legs, the hands held up in front of its chest"),
    "legs": ("hind paws with longer toes",
             "short human legs with feet in place of its hind legs",
             "human legs with human feet in place of its hind legs",
             "long human legs with knees and human feet in place of its hind legs"),
    "posture": ("sitting up a little straighter", "sitting upright like a person",
                "standing on its hind legs like a person",
                "standing fully upright on its hind legs like a person, its body vertical"),
    "proportions": ("a slightly longer body", "a longer, more upright torso", "a human-like torso",
                    "a human torso and human body proportions"),
    "skin": ("a little less fur around its eyes", "bare skin around its eyes and mouth",
             "human skin on its face and hands", "human skin on its face, hands and arms"),
    # above the waist: trousers and shoes on an animal that keeps its hind legs drew a second,
    # standing body in front of the lying one (2026-12-05); _CLOTHES_ON_LEGS once it has human legs
    "clothing": ("a small accessory such as a scarf or a bow", "a simple shirt",
                 "a shirt and a jacket", "a shirt, a jacket and a tie"),
}
_CLOTHES_ON_LEGS = ("a small accessory such as a scarf or a bow", "a simple shirt",
                    "a shirt and trousers", "a full outfit with a shirt, trousers and shoes")
_OBJECT = {
    "eyes": ("two small dot eyes", "two eyes", "two big expressive eyes with eyebrows",
             "two big human eyes with eyebrows and eyelashes"),
    "expression": ("a tiny smile", "a smiling mouth", "a smiling mouth and a friendly expression",
                   "a broad smiling mouth with lips and a lively expression"),
    "face": ("a hint of a face", "a face with a nose and a mouth",
             "a face with eyebrows, a nose and a mouth",
             "an expressive human-like face with eyebrows, a nose, lips and cheeks"),
    "limbs": ("two tiny arms", "two arms with hands coming out of its sides",
              "two arms with hands with five fingers coming out of its sides",
              "two long human arms with hands with five fingers coming out of its sides"),
    "posture": ("two tiny feet", "two short legs it stands on",
                "two legs it stands on like a person", "two long human legs it stands on like a "
                "person"),
    "proportions": ("a slightly taller shape", "a slightly more upright shape",
                    "a human-like body shape", "a human-like body with human proportions"),
    "clothing": ("a small accessory", "a simple piece of clothing", "simple clothes",
                 "a full outfit"),
}
_LEADS = ("Give the {s} a few human touches", "Give the {s} some human traits",
          "Turn the {s} into a half-human {s} character",
          "Turn the {s} into a strongly humanized {s} character")
_OBJECT_LEADS = _LEADS[:2] + ("Turn the {s} into a {s} character",) + _LEADS[3:]
_UPRIGHT = ("Turn the {s} into an anthropomorphic {s} character standing upright on its hind legs "
            "like a person, its body vertical")
_TRAIT_WORDS = {"fur": "its fur and colours", "ears": "its ears", "tail": "its tail"}
_KEPT_FROM = ("posture", "proportions", "skin", "clothing")  # strong, its own traits are named
END = "Keep the background and the light unchanged."


@dataclass(frozen=True)
class Medium:
    """What the picture is, as the vision model saw it: a photo, or its technique in words."""
    photo: bool
    words: str = ""


PHOTO = ("The result is a real photograph: realistic textures, skin, fabric and light, as shot with "
         "a camera; not a cartoon, illustration or 3D render.")


def medium_sentence(medium):
    """The sentence that keeps the picture's style; empty when it is not known."""
    if medium is None:
        return ""
    words = " ".join(str(medium.words or "").split()).strip(" .")
    if medium.photo or not words:
        return PHOTO if medium.photo else ""
    return (f"Draw the change in the same {words} style as the rest of the image, with the same "
            "lines, colours and texture; not a photograph and not a different style.")


def level(strength):
    """The level (1 to 4) of a strength from 1 to 100 %."""
    if type(strength) is not int or not 1 <= strength <= 100:
        raise ValueError(f"the humanize strength must be a whole number 1 to 100, got {strength!r}")
    return (strength + 24) // 25


def chosen(kind, enabled):
    """The ticked traits this kind has, in their order (an object has no skin, and its legs come
    with standing upright)."""
    if kind not in KINDS:
        raise ValueError(f"humanize works on {KINDS}, not {kind!r}")
    unknown = sorted(set(enabled) - set(ASPECTS))
    if unknown:
        raise ValueError(f"unknown humanize aspects {unknown}; expected some of {ASPECTS}")
    words = _ANIMAL if kind == "animal" else _OBJECT
    return [aspect for aspect in ASPECTS if aspect in enabled and aspect in words]


def _listed(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


# from "moderate" on the front paws become hands and arms: Klein must not keep the legs as well
ARMS_REPLACE = ("The arms replace its front legs: it has no front legs or front paws left, "
                "only the two arms and the two back legs.")
LEGS_REPLACE = ("The legs replace its hind legs: it has no hind legs or hind paws left, "
                "only the two human legs and the two front legs.")
BOTH_REPLACE = ("The arms replace its front legs and the legs replace its hind legs: it has no "
                "animal legs or paws left, only two arms and two legs.")


def strengths(strength, kind, enabled=DEFAULT_ASPECTS):
    """{trait: strength} of the traits that change, in their order: `strength` is one strength
    for every `enabled` trait, or a {trait: strength} of its own (then `enabled` is not read)."""
    given = dict(strength) if isinstance(strength, dict) else dict.fromkeys(enabled, strength)
    for value in given.values():
        level(value)
    return {aspect: given[aspect] for aspect in chosen(kind, given)}


def changes_shape(kind, strength, enabled=DEFAULT_ASPECTS):
    """True when standing upright or the body proportions are strong (from 51 %): then only the
    kept traits and colours still tell it is the same animal or object."""
    each = strengths(strength, kind, enabled)
    return any(level(each[a]) >= 3 for a in ("posture", "proportions") if a in each)


def instruction(subject, kind, strength, enabled=DEFAULT_ASPECTS, keep=TRAITS, medium=None):
    """Klein's instruction to give `subject` (the user's word, e.g. "cat") of `kind` human traits:
    the `enabled` ones at `strength` (1 to 100 %), or each trait at its own strength when
    `strength` is a {trait: strength}; `keep` are the animal traits to keep (ignored for an
    object); `medium` (a Medium) names the picture's style."""
    subject = " ".join(str(subject or "").split()).strip(" .")
    if not subject:
        raise ValueError("humanize needs the animal or object to change")
    unknown = sorted(set(keep) - set(TRAITS))
    if unknown:
        raise ValueError(f"unknown traits to keep {unknown}; expected some of {TRAITS}")
    levels = {aspect: level(value) for aspect, value in strengths(strength, kind, enabled).items()}
    aspects = list(levels)
    if not aspects:
        raise ValueError("humanize needs at least one trait to change")
    step = max(levels.values())  # the strongest trait says how far the whole change goes
    words = _ANIMAL if kind == "animal" else _OBJECT
    lead = (_LEADS if kind == "animal" else _OBJECT_LEADS)[step - 1]
    listed = aspects
    if kind == "animal" and levels.get("posture", 0) >= 3:
        lead, listed = _UPRIGHT, [a for a in aspects if a != "posture"]
        if levels.get("legs", 0) >= 2:  # it stands on the human legs, not the hind legs
            lead = lead.replace("on its hind legs", "on its two human legs")
    lead = lead.format(s=subject)
    if kind == "animal" and levels.get("legs", 0) >= 2:
        words = dict(words, clothing=_CLOTHES_ON_LEGS)
    traits = [words[aspect][levels[aspect] - 1] for aspect in listed]
    parts = [f"{lead}: {_listed(traits)}." if traits else f"{lead}."]
    if kind == "animal":
        arms, legs = levels.get("limbs", 0) >= 2, levels.get("legs", 0) >= 2
        if arms or legs:
            parts.append(BOTH_REPLACE if arms and legs else ARMS_REPLACE if arms else LEGS_REPLACE)
    if kind == "object":
        parts.append(f"It stays the same {subject}, made of the same material and colours.")
    elif keep and any(levels.get(aspect, 0) >= 3 for aspect in _KEPT_FROM):
        parts.append(f"It keeps {_listed([_TRAIT_WORDS[t] for t in TRAITS if t in keep])}.")
    sentence = medium_sentence(medium)
    return " ".join(parts + ([sentence] if sentence else []) + [END])


_ARTICLES = ("a ", "an ", "the ")


def shared_subject(names):
    """The one word Humanize looks for from the names the vision model gave each marked thing:
    their common name, else the kind they share ("orange cat" and "grey cat" -> "cat"); None when
    they are different kinds (Klein turns one kind at a time)."""
    cleaned = []
    for name in names:
        name = " ".join(str(name or "").lower().split()).strip(" .")
        for article in _ARTICLES:
            if name.startswith(article):
                name = name[len(article):]
        if name:
            cleaned.append(name)
    if not cleaned:
        return None
    if len(set(cleaned)) == 1:
        return cleaned[0]
    kinds = {name.split()[-1] for name in cleaned}
    return kinds.pop() if len(kinds) == 1 else None
