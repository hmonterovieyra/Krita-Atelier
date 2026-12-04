"""Rule-based prompt enhancement.

Turns a short user prompt into a detailed positive prompt plus a negative prompt for SDXL.
It works without any language model: it cannot translate, so non-English prompts are kept
and flagged with the `prompt_not_english` warning (an LLM-backed enhancer can replace this
later behind the same function signature).
"""
import re
from dataclasses import dataclass, field

from .. import catalog

STYLES = ("photo", "painting")


@dataclass(frozen=True)
class Technique:
    phrase: str
    painter: str


# Legacy painting techniques with a public-domain master as reference; their output never changes.
# `enhance(techniques=...)` also accepts any catalog id: a style, an artist or an "artist:facet".
TECHNIQUES = {
    "oil_impasto": Technique("thick oil paint impasto, visible expressive brush strokes", "Vincent van Gogh"),
    "chiaroscuro": Technique("dramatic chiaroscuro, deep shadows, single strong light source", "Caravaggio"),
    "sfumato": Technique("soft sfumato blending, hazy transitions, no hard outlines", "Leonardo da Vinci"),
    "watercolor": Technique("loose watercolor washes, soft bleeding edges, paper texture", "J. M. W. Turner"),
    "pointillism": Technique("pointillism, small distinct dots of pure color", "Georges Seurat"),
    "ukiyo_e": Technique("ukiyo-e woodblock print, flat colors, bold outlines", "Katsushika Hokusai"),
    "alla_prima": Technique("alla prima oil sketch, confident loose strokes", "John Singer Sargent"),
    "glazing": Technique("old master oil glazing, warm luminous layers, rich shadows", "Rembrandt"),
}

_PHOTO_TERMS = ["photorealistic", "highly detailed", "sharp focus", "natural lighting", "high quality photo"]
_PAINTING_TERMS = ["fine art painting", "masterpiece", "rich color harmony"]
_NEGATIVE_BASE = ["blurry", "deformed", "bad anatomy", "extra limbs", "low quality", "text", "watermark", "signature"]
_NEGATIVE_PAINTING = ["photo", "photorealistic", "3d render"]

# Words that say a text is Spanish or English; words both languages share ("a", "no", "color",
# "animal", "real") are in neither. Short fields such as "camisa azul" have no function word, so
# common nouns, colours and adjectives of the panel's fields count too.
_SPANISH_HINTS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "con", "de", "del", "y", "en", "por",
    "para", "que", "sobre", "entre", "al", "es", "muy", "su", "sus", "mi", "mis", "este", "esta",
    "estos", "estas", "ese", "esa", "como", "pero", "sin", "hacia", "desde", "hasta", "lo", "le",
    "se", "está", "están", "hay", "o", "más", "menos", "tiene", "lleva", "otro", "otra", "todo",
    "gato", "gata", "perro", "perra", "mujer", "hombre", "niño", "niña", "chico", "chica",
    "caballo", "pájaro", "árbol", "cielo", "mar", "playa", "montaña", "flor", "flores", "casa",
    "calle", "ciudad", "bosque", "pelo", "cara", "ojos", "boca", "sonrisa", "mirada", "luz",
    "noche", "día", "sol", "luna", "lluvia", "nieve", "agua", "fondo", "camisa", "vestido",
    "chaqueta", "pantalón", "pantalones", "sombrero", "falda", "zapatos", "abrigo", "gorro",
    "lentes", "gafas", "cuero", "lana", "seda", "rojo", "roja", "azul", "verde", "amarillo",
    "amarilla", "negro", "negra", "blanco", "blanca", "gris", "morado", "morada", "naranja",
    "marrón", "rosado", "rosada", "dorado", "dorada", "plateado", "corto", "corta", "largo",
    "larga", "rizado", "rizada", "liso", "lisa", "rubio", "rubia", "castaño", "castaña", "triste",
    "feliz", "enojado", "enojada", "grande", "pequeño", "pequeña", "viejo", "vieja", "joven",
    "hermoso", "hermosa", "abajo", "arriba", "izquierda", "derecha", "lado", "costado", "suave",
}
_ENGLISH_HINTS = {
    "the", "of", "with", "and", "in", "on", "at", "is", "are", "an", "to", "from", "by", "her",
    "his", "its", "their", "this", "that", "these", "under", "over", "for", "into", "behind",
    "wearing", "holding", "sitting", "standing", "looking", "smiling", "cat", "dog", "woman", "man",
    "girl", "boy", "shirt", "dress", "hat", "jacket", "hair", "face", "eyes", "smile", "light",
    "sky", "street", "red", "blue", "green", "yellow", "black", "white", "grey", "gray", "brown",
    "pink", "purple", "orange", "short", "long", "curly", "old", "young", "big", "small", "soft",
    "down", "up", "left", "right", "golden", "hour", "portrait", "photo",
}
_SPANISH_ENDINGS = re.compile(r"(ción|ciones|mente|ando|iendo|ado|ada|ados|adas|ido|ida|idos|idas)$")
_ENGLISH_ENDINGS = re.compile(r"(ing|ly|ed)$")


@dataclass
class EnhancedPrompt:
    positive: str
    negative: str
    language: str
    warnings: list = field(default_factory=list)
    source: str = "rules"  # "rules", "llm" or "user" (the user's words: edited or kept)


def detect_language(text):
    """"es" when the text has more Spanish evidence than English, else "en". Evidence: the hint
    words, an accent or ñ on a lowercase word (a capitalised one is a name, as in Coyoacán) and
    typical endings (-ción, -ando, -ado; -ing, -ly, -ed)."""
    spanish = english = 0
    for word in re.findall(r"[A-Za-záéíóúñüÁÉÍÓÚÑÜ]+", text or ""):
        lower = word.lower()
        if lower in _SPANISH_HINTS:
            spanish += 1
        elif lower in _ENGLISH_HINTS:
            english += 1
        elif word == lower and re.search(r"[áéíóúñ]", word):
            spanish += 1
        elif len(lower) > 4 and _SPANISH_ENDINGS.search(lower):
            spanish += 1
        elif len(lower) > 4 and _ENGLISH_ENDINGS.search(lower):
            english += 1
    return "es" if spanish > english else "en"


def _append_missing(base, terms):
    parts = [base]
    lowered = base.lower()
    for term in terms:
        if term.lower() not in lowered:
            parts.append(term)
            lowered += ", " + term.lower()
    return ", ".join(parts)


# ComfyUI's emphasis: (phrase:1.4), (phrase) = 1.1, ((phrase)) = 1.21; \( is a literal bracket
_EMPHASIS = re.compile(r"(?<!\\)(\(+)([^()\\]+?)(?::\s*([0-9]*\.?[0-9]+))?(\)+)")


def emphasis(text):
    """The weighted phrases of a prompt: [(phrase, weight)], in order."""
    spans = []
    for opening, phrase, weight, closing in _EMPHASIS.findall(text or ""):
        depth = min(len(opening), len(closing))
        value = float(weight) if weight else 1.1 ** depth
        spans.append((phrase.strip(), round(value, 2)))
    return spans


_BARE_WEIGHT = re.compile(r"^\s*([^():,]*[A-Za-z][^():,]*?)\s*:\s*([0-9]*\.?[0-9]+)\s*$")


def fix_bare_weights(positive):
    """Bracket a comma-separated phrase written "phrase:0.8" (ComfyUI reads it as plain text)."""
    parts = []
    for part in positive.split(","):
        bare = _BARE_WEIGHT.match(part)
        parts.append(f"{part[:len(part) - len(part.lstrip())]}({bare.group(1).strip()}:{bare.group(2)})"
                     if bare else part)
    return ",".join(parts)


def restore_emphasis(positive, spans):
    """Put each (phrase, weight) back on its phrase in `positive` when the weight was lost (a
    translation drops brackets), or in front when the phrase itself is gone."""
    for phrase, weight in spans:
        if not phrase:
            continue
        kept = re.compile(r"\(+\s*" + re.escape(phrase) + r"\s*(?::[0-9.]+)?\s*\)+", re.IGNORECASE)
        if kept.search(positive):
            continue
        found = re.search(re.escape(phrase), positive, re.IGNORECASE)
        if found:
            positive = (f"{positive[:found.start()]}({found.group(0)}:{weight:g})"
                        f"{positive[found.end():]}")
        else:
            positive = f"({phrase}:{weight:g}), {positive}"
    return positive


def _weighted(phrase, weight):
    return phrase if weight == 1.0 else f"({phrase}:{weight:g})"


def _catalog_terms(key):
    """(phrase, style reference or None) for a catalog style, artist or "artist:facet" id."""
    cat = catalog.load()
    if key in cat.styles:
        return cat.styles[key].phrase, None
    if key in cat.artists:
        artist = cat.artists[key]
        return artist.phrase, f"in the style of {artist.name}"
    facet = cat.facets[key]  # KeyError for unknown ids is intended
    return facet.phrase, f"in the style of {facet.artist_name}, {facet.name}"


def _technique_terms(techniques):
    terms = []
    for key, weight in techniques:
        if key in TECHNIQUES:  # legacy keys keep their exact historical output
            technique = TECHNIQUES[key]
            terms.extend([_weighted(technique.phrase, weight), f"in the style of {technique.painter}"])
            continue
        phrase, reference = _catalog_terms(key)
        terms.append(_weighted(phrase, weight))
        if reference:
            terms.append(reference)
    return terms


def describe_style(style, techniques=()):
    """The visual constraints `enhance` adds for a style and technique weights, as phrases."""
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}; expected one of {STYLES}")
    if style == "photo":
        return list(_PHOTO_TERMS)
    return _technique_terms(techniques) + _PAINTING_TERMS


def enhance(user_prompt, style="photo", techniques=()):
    text = " ".join(user_prompt.split())
    if not text:
        raise ValueError("prompt is empty")
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}; expected one of {STYLES}")

    language = detect_language(text)
    warnings = [] if language == "en" else ["prompt_not_english"]

    if style == "photo":
        positive = _append_missing(text, _PHOTO_TERMS)
        negative = ", ".join(_NEGATIVE_BASE)
    else:
        positive = _append_missing(text, _technique_terms(techniques) + _PAINTING_TERMS)
        negative = ", ".join(_NEGATIVE_BASE + _NEGATIVE_PAINTING)

    return EnhancedPrompt(positive=positive, negative=negative, language=language, warnings=warnings)
