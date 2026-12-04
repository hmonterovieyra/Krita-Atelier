"""Humanize: the FLUX.2 Klein instruction that gives an animal or an object human traits (pure
Python, stdlib only).

Klein's distilled model cannot regenerate a picture part way, and words such as "half human" changed
nothing on a real cat; direct replacements did, one step at a time (checked on real images,
2026-12-04). So the percentage is a ladder of concrete changes, each from its threshold on:
human eyes, a smile, a human face, arms and hands, standing upright, human proportions, human skin,
clothes. Any aspect can be switched off. Animals and objects have their own words: the animal words
(fur, ears, tail) turned a teapot into a cat. Saying what an animal keeps stopped the small changes,
so its traits are named only once it stands upright. From the arms on, separate sentences
hardly changed a real cat at 50 and 75 %; one sentence naming the result (a half-human, then an
anthropomorphic character standing upright) followed by the traits did, on two seeds.
"""

KINDS = ("animal", "object")
ASPECTS = ("eyes", "expression", "face", "limbs", "posture", "proportions", "skin", "clothing")
THRESHOLDS = {"eyes": 10, "expression": 20, "face": 40, "limbs": 50, "posture": 70,
              "proportions": 80, "skin": 90, "clothing": 100}  # in %, from where each applies
TRAITS = ("fur", "ears", "tail")  # what an animal may keep

_ANIMAL = {
    "eyes": "Change the {s}'s eyes into human eyes with eyebrows.",
    "expression": "Give the {s} a human smile.",
    "face": "Give the {s} a human-like face with a human nose and mouth.",
    "limbs": "Replace the {s}'s front legs with human arms and hands with five fingers.",
    "posture": "Make the {s} stand upright on its hind legs like a person.",
    "proportions": "Give the {s} a human torso and human body proportions.",
    "skin": "Give the {s} human skin on its face and hands.",
    "clothing": "Dress the {s} in simple everyday clothes.",
}
_ANIMAL_TRAITS = {  # the traits listed after the named character, from the arms on
    "eyes": "human eyes with eyebrows",
    "expression": "a human smile",
    "face": "a human-like face with a human nose and mouth",
    "limbs": ("human arms with hands with five fingers in place of its front legs, the hands "
              "raised and clearly visible"),
    "proportions": "a human torso and human body proportions",
    "skin": "human skin on its face and hands",
    "clothing": "simple everyday clothes",
}
_HALF = "Turn the {s} into a half-human {s} character"
_UPRIGHT = ("Turn the {s} into an anthropomorphic {s} character standing upright on its hind legs "
            "like a person, its body vertical")
_OBJECT = {
    "eyes": "Give the {s} two eyes.",
    "expression": "Give the {s} a smiling mouth and a friendly expression.",
    "face": "Give the {s} a face with eyebrows, a nose and a mouth.",
    "limbs": "Give the {s} two arms with hands coming out of its sides.",
    "posture": "Give the {s} two short legs and make it stand on them.",
    "proportions": "Give the {s} a human-like body with human proportions, standing upright.",
    "clothing": "Dress the {s} in simple clothes.",
}
_TRAIT_WORDS = {"fur": "its fur and colours", "ears": "its ears", "tail": "its tail"}
_KEPT_FROM = ("posture", "proportions", "skin", "clothing")  # an animal's traits are named then
END = "Keep the background and the light unchanged."


def included(percent, kind, enabled=ASPECTS):
    """The aspects that change at `percent` (an int, 0 to 100), in order, among `enabled`."""
    if type(percent) is not int or not 0 <= percent <= 100:
        raise ValueError(f"the humanize percentage must be a whole number 0 to 100, got {percent!r}")
    if kind not in KINDS:
        raise ValueError(f"humanize works on {KINDS}, not {kind!r}")
    unknown = sorted(set(enabled) - set(ASPECTS))
    if unknown:
        raise ValueError(f"unknown humanize aspects {unknown}; expected some of {ASPECTS}")
    words = _ANIMAL if kind == "animal" else _OBJECT
    return [aspect for aspect in ASPECTS
            if aspect in enabled and aspect in words and THRESHOLDS[aspect] <= percent]


def _listed(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def instruction(subject, kind, percent, enabled=ASPECTS, keep=TRAITS):
    """Klein's instruction to humanize `subject` (the user's word, e.g. "cat") of `kind`; `keep`
    are the animal traits to keep (ignored for an object)."""
    subject = " ".join(str(subject or "").split()).strip(" .")
    if not subject:
        raise ValueError("humanize needs the animal or object to change")
    unknown = sorted(set(keep) - set(TRAITS))
    if unknown:
        raise ValueError(f"unknown traits to keep {unknown}; expected some of {TRAITS}")
    aspects = included(percent, kind, enabled)
    if not aspects:
        raise ValueError(f"nothing changes at {percent} % with these aspects")
    words = _ANIMAL if kind == "animal" else _OBJECT
    if kind == "animal" and {"limbs", "posture"} & set(aspects):
        lead = (_UPRIGHT if "posture" in aspects else _HALF).format(s=subject)
        traits = [_ANIMAL_TRAITS[aspect] for aspect in aspects if aspect != "posture"]
        parts = [f"{lead}: {_listed(traits)}." if traits else f"{lead}."]
    else:
        parts = [words[aspect].format(s=subject) for aspect in aspects]
    if kind == "object":
        parts.append(f"It stays the same {subject}, made of the same material and colours.")
    elif keep and any(aspect in _KEPT_FROM for aspect in aspects):
        parts.append(f"It keeps {_listed([_TRAIT_WORDS[t] for t in TRAITS if t in keep])}.")
    return " ".join(parts + [END])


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
