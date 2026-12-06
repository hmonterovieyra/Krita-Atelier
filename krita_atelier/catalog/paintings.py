"""The paintings that ship with the plugin (pure Python, stdlib only).

For a public-domain painter, `paintings.json` names one of their works on Wikimedia Commons and a
box inside it holding only paint (no figure, face or signature); the box's crop ships in
`krita_atelier/assets/paintings/`. FLUX.2 Klein reads it as image 2 and repaints the canvas with
its brushwork and palette: the whole painting leaked its content and the painter's face into the
picture (measured 2026-11-29, odd/tasks/krita-atelier-painter-references.md), a detail did not.
"""
import json
import os
import re
from typing import NamedTuple

from . import load as load_catalog

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.path.join(HERE, "paintings.json")
PATCH_DIR = os.path.join(os.path.dirname(HERE), "assets", "paintings")
PUBLIC_DOMAIN_BEFORE = 1956  # died before: 70 years after the end of their death year by 2026
COMMONS = "https://commons.wikimedia.org/wiki/File:"

_CACHE = []


class Painting(NamedTuple):
    artist: str  # catalog artist id
    title: str
    year: str
    file: str  # the Commons file title, "File:…"
    source: str  # its Commons page
    licence: str  # as Commons states it
    box: tuple  # (x0, y0, x1, y1), fractions of the painting's width and height
    patch: str  # the detail's file name in PATCH_DIR


def death_year(years):
    """The year a catalog span ends ("1853–1890", "c. 1360–1430"); None for a living painter
    ("b. 1960") or an unknown span."""
    found = re.findall(r"\d{4}", years or "")
    return int(found[1]) if len(found) >= 2 else None


def load():
    """{artist id: Painting} read from paintings.json on first use."""
    if not _CACHE:
        with open(MANIFEST_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
        _CACHE.append({entry["artist"]: Painting(**{**entry, "box": tuple(entry["box"])})
                       for entry in data["paintings"]})
    return _CACHE[0]


def for_technique(technique):
    """The shipped painting of a painter, or of the painter of a facet ("artist:facet"); None for
    a style, an unknown id or a painter without one."""
    artist = (technique or "").split(":", 1)[0]
    return load().get(artist)


def patch_path(painting):
    return os.path.join(PATCH_DIR, painting.patch)


def problems(works):
    """What is wrong with each work, one line per problem; [] when every one may ship."""
    artists = load_catalog().artists
    out = []
    for artist, work in sorted(works.items()):
        entry = artists.get(work.artist)
        if entry is None:
            out.append(f"{artist}: unknown painter {work.artist!r}")
            continue
        died = death_year(entry.years)
        if died is None or died >= PUBLIC_DOMAIN_BEFORE:
            out.append(f"{artist}: {entry.name} ({entry.years}) is not in the public domain")
        if not work.licence.lower().startswith("public domain"):
            out.append(f"{artist}: licence {work.licence!r} is not public domain")
        x0, y0, x1, y1 = work.box
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            out.append(f"{artist}: box {work.box} is not inside the painting")
        if not os.path.isfile(patch_path(work)):
            out.append(f"{artist}: detail {work.patch} is missing")
        if not work.source.startswith(COMMONS):
            out.append(f"{artist}: source {work.source} is not a Wikimedia Commons file page")
    return out

