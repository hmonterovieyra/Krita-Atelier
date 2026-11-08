"""Search and browse the catalog (pure Python, stdlib only).

`search()` is accent-, case- and typo-tolerant and ranks matches as
exact > prefix > word > fuzzy, with primary names above keywords, and keywords above secondary
fields (nationality, movements, the parent artist of a facet). The browse helpers feed the
docker's "by style" and "by painter" menus.
"""
import difflib
import re
import unicodedata
from dataclasses import dataclass

from . import LANGUAGES, load

KINDS = ("artist", "facet", "style")
_KIND_ORDER = {kind: index for index, kind in enumerate(KINDS)}

_PRIMARY, _KEYWORD, _SECONDARY = 1.0, 0.9, 0.5
_EXACT, _PREFIX, _WORD_START = 100, 85, 75
_TOKEN_EXACT, _TOKEN_PREFIX, _TOKEN_FUZZY = 70, 60, 50
_FUZZY_MIN_RATIO = 0.78
_FUZZY_MIN_LENGTH = 4
_PREFIX_MIN_LENGTH = 3


def normalize(text):
    """Lowercase, accents removed, punctuation folded to single spaces."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^\w]+", " ", stripped.casefold()).split())


def sort_key(text):
    return normalize(text)


@dataclass(frozen=True)
class SearchResult:
    kind: str           # "artist" | "facet" | "style"
    id: str             # facets are "artist_id:facet_id"
    name: str           # display name in the requested language
    matched_field: str  # e.g. "name", "name_es", "aliases", "keywords", "nationality", "movement", "artist"
    score: float
    artist_id: str = ""  # set for facets


@dataclass(frozen=True)
class _Field:
    name: str
    text: str
    tokens: tuple
    weight: float


def _fields(pairs):
    fields = []
    for name, values, weight in pairs:
        for value in values:
            text = normalize(value)
            if text:
                fields.append(_Field(name, text, tuple(text.split()), weight))
    return fields


def _index(cat):
    entries = []
    for style in cat.styles.values():
        entries.append(("style", style, _fields([
            ("name", [style.name], _PRIMARY), ("name_es", [style.name_es], _PRIMARY),
            ("keywords", style.keywords, _KEYWORD)])))
    for artist in cat.artists.values():
        movement_names = [n for s in artist.movements for n in (cat.styles[s].name, cat.styles[s].name_es)]
        entries.append(("artist", artist, _fields([
            ("name", [artist.name], _PRIMARY), ("aliases", artist.aliases, _PRIMARY),
            ("nationality", [artist.nationality, artist.nationality_es], _SECONDARY),
            ("movement", movement_names, _SECONDARY)])))
        for facet in artist.facets:
            entries.append(("facet", facet, _fields([
                ("name", [facet.name], _PRIMARY), ("name_es", [facet.name_es], _PRIMARY),
                ("aliases", facet.aliases, _PRIMARY), ("keywords", facet.keywords, _KEYWORD),
                ("artist", (artist.name,) + artist.aliases, _SECONDARY)])))
    return entries


_INDEX_CACHE = {}


def _entries():
    cat = load()
    key = id(cat)
    if key not in _INDEX_CACHE:
        _INDEX_CACHE.clear()
        _INDEX_CACHE[key] = _index(cat)
    return _INDEX_CACHE[key]


def _phrase_score(query, field):
    if field.text == query:
        return _EXACT
    if field.text.startswith(query):
        return _PREFIX
    if f" {query}" in f" {field.text}":
        return _WORD_START
    return 0


def _token_score(token, field_token):
    if token == field_token:
        return _TOKEN_EXACT
    if len(token) >= _PREFIX_MIN_LENGTH and field_token.startswith(token):
        return _TOKEN_PREFIX
    if len(token) >= _FUZZY_MIN_LENGTH and len(field_token) >= _FUZZY_MIN_LENGTH:
        matcher = difflib.SequenceMatcher(None, token, field_token)
        if matcher.real_quick_ratio() >= _FUZZY_MIN_RATIO and matcher.quick_ratio() >= _FUZZY_MIN_RATIO:
            ratio = matcher.ratio()
            if ratio >= _FUZZY_MIN_RATIO:
                return _TOKEN_FUZZY * ratio
    return 0


def _score(query, tokens, fields):
    """(score, matched field name) of the best way the query matches these fields."""
    best = (0, "")
    for field in fields:
        score = _phrase_score(query, field) * field.weight
        if score > best[0]:
            best = (score, field.name)
    token_total, token_field = 0, ""
    for token in tokens:
        token_best = (0, "")
        for field in fields:
            for field_token in field.tokens:
                score = _token_score(token, field_token) * field.weight
                if score > token_best[0]:
                    token_best = (score, field.name)
        if not token_best[0]:
            token_total = 0
            break
        token_total += token_best[0]
        token_field = token_field or token_best[1]
    token_score = token_total / len(tokens) if tokens else 0
    if token_score > best[0]:
        best = (token_score, token_field)
    return best


def search(query, kind=None, limit=20, lang="en"):
    """Ranked SearchResults for artists, facets and styles matching `query`."""
    if kind is not None and kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}; expected one of {KINDS}")
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}; expected one of {LANGUAGES}")
    normalized = normalize(query or "")
    if not normalized:
        return []
    tokens = normalized.split()
    results = []
    for entry_kind, entry, fields in _entries():
        if kind is not None and entry_kind != kind:
            continue
        score, field_name = _score(normalized, tokens, fields)
        if score > 0:
            results.append(SearchResult(
                kind=entry_kind, id=entry.id, name=entry.display_name(lang), matched_field=field_name,
                score=round(score, 2), artist_id=getattr(entry, "artist_id", "")))
    results.sort(key=lambda r: (-r.score, _KIND_ORDER[r.kind], sort_key(r.name)))
    return results[:limit]


def get(entry_id):
    """Style, Artist or Facet ("artist_id:facet_id") by id; KeyError when unknown."""
    return load().get(entry_id)


def styles(lang="en", category=None):
    """All styles sorted by their name in `lang`; optionally only "movement" or "technique"."""
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}; expected one of {LANGUAGES}")
    listed = [s for s in load().styles.values() if category is None or s.category == category]
    return sorted(listed, key=lambda s: sort_key(s.display_name(lang)))


def artists():
    """All artists (each with its facets) sorted by name."""
    return sorted(load().artists.values(), key=lambda a: sort_key(a.name))


def artists_by_style(style_id):
    """Artists linked to a style, sorted by name; KeyError for an unknown style."""
    cat = load()
    style = cat.styles[style_id]
    return sorted((cat.artists[a] for a in style.artists), key=lambda a: sort_key(a.name))
