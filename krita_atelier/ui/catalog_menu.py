"""Pure model behind the painter/style picker: browse trees, search results and the selection.

No Qt here, so it is unit-tested with the system Python; `catalog_picker.py` renders it.
"""
from dataclasses import dataclass, field

from .. import catalog
from ..catalog import paintings
from ..catalog import search as catalog_search

MODES = ("style", "painter")
DEFAULT_WEIGHT = 1.0


@dataclass
class MenuNode:
    id: str
    name: str
    kind: str  # "style" | "artist" | "facet"
    detail: str = ""
    children: list = field(default_factory=list)
    painting: str = ""  # "Title (year)" when FLUX.2 Klein paints it from a reference painting


def painting_of(item_id):
    """"Title (year)" of the reference painting of a painter or of a facet's painter; "" for a
    style or a painter without one."""
    work = paintings.for_technique(item_id)
    if work is None:
        return ""
    return f"{work.title} ({work.year})" if work.year else work.title


def _local(entry, lang, attr="name"):
    spanish = getattr(entry, attr + "_es", "") if lang == "es" else ""
    return spanish or getattr(entry, attr)


def _artist_node(artist, lang, with_facets):
    painting = painting_of(artist.id)
    facets = ([MenuNode(f.id, _local(f, lang), "facet", f.years, painting=painting)
               for f in artist.facets] if with_facets else [])
    return MenuNode(artist.id, artist.name, "artist", artist.years, facets, painting)


def tree(mode, lang="en"):
    """Browse tree: by painter (artists with their facets) or by style (styles with their artists)."""
    if mode == "painter":
        return [_artist_node(a, lang, True) for a in catalog_search.artists()]
    if mode == "style":
        return [MenuNode(s.id, _local(s, lang), "style", s.period,
                         [_artist_node(a, lang, False) for a in catalog_search.artists_by_style(s.id)])
                for s in catalog_search.styles(lang=lang)]
    raise ValueError(f"unknown menu mode {mode!r}; expected one of {MODES}")


def search(query, lang="en", limit=40):
    if not query.strip():
        return []
    return [MenuNode(r.id, r.name, r.kind, painting="" if r.kind == "style" else painting_of(r.id))
            for r in catalog_search.search(query, limit=limit, lang=lang)]


def display_name(item_id, lang="en"):
    return catalog.load().get(item_id).display_name(lang)


class Selection:
    """Ordered (id, weight) choices; ids must exist in the catalog."""

    def __init__(self):
        self._weights = {}

    def add(self, item_id, weight=DEFAULT_WEIGHT):
        catalog.load().get(item_id)  # KeyError for unknown ids
        self._weights.setdefault(item_id, weight)

    def set_weight(self, item_id, weight):
        self._weights[item_id] = weight

    def remove(self, item_id):
        self._weights.pop(item_id, None)

    def items(self):
        return list(self._weights.items())
