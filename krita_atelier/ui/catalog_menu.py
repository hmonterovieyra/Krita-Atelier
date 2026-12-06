"""Pure model behind the painter/style picker: browse trees, search results and the selection.

No Qt here, so it is unit-tested with the system Python; `catalog_picker.py` renders it.
"""
import os
from dataclasses import dataclass, field

from .. import catalog
from ..catalog import paintings
from ..catalog import search as catalog_search
from .i18n import tr

MODES = ("style", "painter", "popular")
# A style's example, rendered by the plugin's own model (scripts/render_styles.py): shown in the
# picker only; FLUX.2 Klein repaints from the words, the whole example leaked into the picture
# (odd/tasks/krita-atelier-popular-styles.md L2).
EXAMPLES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets",
                            "styles")
DEFAULT_WEIGHT = 1.0


@dataclass
class MenuNode:
    id: str
    name: str
    kind: str  # "style" | "artist" | "facet" | "group" (a heading, not chosen; id "")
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


def example_of(item_id):
    """The path of a style's example image; "" for a painter or a style without one."""
    path = os.path.join(EXAMPLES_DIR, f"{item_id}.jpg")
    return path if item_id in catalog.load().styles and os.path.isfile(path) else ""


def _style_node(style, lang):
    return MenuNode(style.id, _local(style, lang), "style", style.period,
                    [_artist_node(a, lang, False) for a in catalog_search.artists_by_style(style.id)])


def tree(mode, lang="en"):
    """Browse tree: by painter (artists with their facets), by style (styles with their artists)
    or popular (its groups, each with its styles)."""
    if mode == "painter":
        return [_artist_node(a, lang, True) for a in catalog_search.artists()]
    if mode == "style":
        return [_style_node(s, lang) for s in catalog_search.styles(lang=lang)
                if s.category != "popular"]
    if mode == "popular":
        listed = catalog_search.styles(lang=lang)
        return [MenuNode("", tr("popular_group." + group, lang), "group",
                         children=[_style_node(s, lang) for s in listed if s.group == group])
                for group in catalog.POPULAR_GROUPS]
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
