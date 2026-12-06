"""Catalog of art styles, techniques, artists and artist facets (periods or series).

Pure Python (stdlib only): loads `catalog.json` next to this module once and exposes it as
immutable records. Ids: styles and artists use snake_case ids; facets use "artist_id:facet_id".
"""
import json
import os
from dataclasses import dataclass

CATALOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalog.json")
LANGUAGES = ("en", "es")
# The Popular tab's groups, in the order it shows them (a style's optional "group").
POPULAR_GROUPS = ("animation", "comics", "games", "drawing")


def _check_lang(lang):
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}; expected one of {LANGUAGES}")


@dataclass(frozen=True)
class Style:
    id: str
    category: str  # "movement", "technique" or "popular" (only in the Popular tab)
    name: str
    name_es: str
    period: str
    description: str
    description_es: str
    phrase: str
    keywords: tuple
    artists: tuple
    reference_artist: str = ""
    group: str = ""  # one of POPULAR_GROUPS when the Popular tab lists it

    def display_name(self, lang="en"):
        _check_lang(lang)
        return self.name_es if lang == "es" else self.name


@dataclass(frozen=True)
class Facet:
    id: str
    facet_id: str
    artist_id: str
    artist_name: str
    name: str
    name_es: str
    years: str
    phrase: str
    keywords: tuple
    aliases: tuple

    def display_name(self, lang="en"):
        _check_lang(lang)
        return f"{self.artist_name} — {self.name_es if lang == 'es' else self.name}"


@dataclass(frozen=True)
class Artist:
    id: str
    name: str
    aliases: tuple
    nationality: str
    nationality_es: str
    years: str
    movements: tuple
    phrase: str
    facets: tuple

    def display_name(self, lang="en"):
        _check_lang(lang)
        return self.name


@dataclass(frozen=True)
class Catalog:
    styles: dict
    artists: dict
    facets: dict

    def get(self, entry_id):
        """Style, Artist or Facet by id; KeyError when unknown."""
        for table in (self.styles, self.artists, self.facets):
            if entry_id in table:
                return table[entry_id]
        raise KeyError(entry_id)


def _facet(artist, raw):
    return Facet(
        id=f"{artist['id']}:{raw['id']}", facet_id=raw["id"], artist_id=artist["id"],
        artist_name=artist["name"], name=raw["name"], name_es=raw["name_es"], years=raw["years"],
        phrase=raw["phrase"], keywords=tuple(raw["keywords"]), aliases=tuple(raw.get("aliases", ())))


def parse(data):
    """Build a Catalog from the decoded JSON document."""
    styles = {}
    for raw in data["styles"]:
        styles[raw["id"]] = Style(
            id=raw["id"], category=raw["category"], name=raw["name"], name_es=raw["name_es"],
            period=raw["period"], description=raw["description"], description_es=raw["description_es"],
            phrase=raw["phrase"], keywords=tuple(raw["keywords"]), artists=tuple(raw["artists"]),
            reference_artist=raw.get("reference_artist", ""), group=raw.get("group", ""))
    artists, facets = {}, {}
    for raw in data["artists"]:
        artist_facets = tuple(_facet(raw, f) for f in raw.get("facets", ()))
        artists[raw["id"]] = Artist(
            id=raw["id"], name=raw["name"], aliases=tuple(raw.get("aliases", ())),
            nationality=raw["nationality"], nationality_es=raw["nationality_es"], years=raw["years"],
            movements=tuple(raw["movements"]), phrase=raw["phrase"], facets=artist_facets)
        facets.update((f.id, f) for f in artist_facets)
    return Catalog(styles=styles, artists=artists, facets=facets)


_CACHE = []


def load():
    """The shared Catalog, read from catalog.json on first use."""
    if not _CACHE:
        with open(CATALOG_PATH, encoding="utf-8") as handle:
            _CACHE.append(parse(json.load(handle)))
    return _CACHE[0]
