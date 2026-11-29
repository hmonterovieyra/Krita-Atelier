"""Choose the checkpoint from what is asked (no Krita or PyQt5).

Every request belongs to one family: "photo" (no technique, or only photorealistic ones), "anime"
(superflat, or anime/manga words in the text) or "art" (any other painter or style, or painting
words in the text). Each family prefers SDXL checkpoints whose file names match its patterns,
in order, among the files the ComfyUI server lists; when none is installed the configured
checkpoint is used. Only SDXL eps-prediction files are matched: the operations use SDXL
IP-Adapter and Fooocus inpaint models, so SD 1.5 files (DreamShaper 8) and v-prediction files
(NoobAI-XL Vpred, which needs another sampling node) are never chosen.
"""
import re

from ..catalog.search import normalize

FAMILIES = ("photo", "art", "anime")
PREFERRED = {
    "photo": ("realvisxl", "juggernautxl", "zavychromaxl"),
    # ZavyChroma beat DreamShaper XL Turbo on the user's canvas (Warhol, Van Gogh, 2026-11-14)
    "art": ("zavychromaxl", "dreamshaperxl", "juggernautxl", "realvisxl"),
    "anime": ("novaanimexl", "illustrious", "animagine", "zavychromaxl"),
}
UNSUPPORTED = ("vpred", "v_pred")
# Models distilled for few steps sample with their own settings: the Settings tab's 30 steps at
# CFG 5 burn a turbo model. Patterns match the file name as in PREFERRED.
PROFILES = (
    ("turbo", {"steps": 8, "cfg": 2.0, "sampler_name": "dpmpp_sde", "scheduler": "karras"}),
    ("lightning", {"steps": 8, "cfg": 2.0, "sampler_name": "dpmpp_sde", "scheduler": "karras"}),
)
PHOTO_STYLES = frozenset({"photorealism", "hyperrealism"})
ANIME_STYLES = frozenset({"superflat"})
ANIME_WORDS = ("anime", "manga", "chibi", "cel shading", "cel shaded", "cartoon", "caricatura",
               "dibujo animado", "dibujos animados")
ART_WORDS = ("painting", "painted", "oil", "watercolor", "watercolour", "gouache", "pastel",
             "illustration", "sketch", "drawing", "ink", "charcoal", "pintura", "pintado", "oleo",
             "acuarela", "ilustracion", "boceto", "dibujo", "tinta", "carboncillo", "cuadro")


def _has_word(text, words):
    padded = f" {normalize(text or '')} "
    return any(f" {normalize(word)} " in padded for word in words)


def _catalog_movements(entry_id):
    """Movements of a painter (or of a painter's facet); None for a style or an unknown id."""
    from ..catalog import search
    try:
        entry = search.get(entry_id)
    except KeyError:
        return None
    artist_id = getattr(entry, "artist_id", None)
    if artist_id:
        entry = search.get(artist_id)
    return tuple(getattr(entry, "movements", ())) or None


def _technique_family(entry_id, movements_of):
    if entry_id in PHOTO_STYLES:
        return "photo"
    if entry_id in ANIME_STYLES:
        return "anime"
    movements = movements_of(entry_id.split(":")[0] if ":" in entry_id else entry_id)
    if movements:
        if any(m in ANIME_STYLES for m in movements):
            return "anime"
        if all(m in PHOTO_STYLES for m in movements):
            return "photo"
    return "art"


def family_for(techniques=(), text="", movements_of=None):
    """The family of a request: its techniques (catalog ids, or (id, weight) pairs) and its text.

    Anime words in the text always choose "anime"; otherwise the techniques decide (all of one
    family: that family; mixed: "art"); without techniques painting words choose "art"."""
    movements_of = movements_of or _catalog_movements
    if _has_word(text, ANIME_WORDS):
        return "anime"
    ids = [t[0] if isinstance(t, (tuple, list)) else t for t in techniques or ()]
    if ids:
        families = {_technique_family(entry_id, movements_of) for entry_id in ids}
        return families.pop() if len(families) == 1 else "art"
    return "art" if _has_word(text, ART_WORDS) else "photo"


def choose_checkpoint(family, available, fallback):
    """The installed checkpoint for `family`, or `fallback` when none of its patterns is listed."""
    if family not in FAMILIES:
        raise ValueError(f"unknown model family {family!r}; expected one of {FAMILIES}")
    files = [name for name in available or ()
             if not any(mark in name.lower() for mark in UNSUPPORTED)]
    for pattern in PREFERRED[family]:
        for name in files:
            if pattern in re.sub(r"[^a-z0-9]", "", name.lower()):
                return name
    return fallback


# Paints people (faces too) as a painting while keeping them recognisable; the art model keeps
# each painter's look in the rest (real engine, the couple at a bar, 2026-11-15)
PEOPLE_PAINTERS = ("painterscheckpoint",)


def people_checkpoint(available):
    """The installed checkpoint that paints the people of a photo, or None."""
    for pattern in PEOPLE_PAINTERS:
        for name in available or ():
            if pattern in re.sub(r"[^a-z0-9]", "", name.lower()):
                return name
    return None


def sampler_profile(checkpoint):
    """The sampler settings a checkpoint needs instead of the Settings tab's (empty: none)."""
    key = re.sub(r"[^a-z0-9]", "", (checkpoint or "").lower())
    return next((dict(profile) for pattern, profile in PROFILES if pattern in key), {})
