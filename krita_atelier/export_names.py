"""Automatic file names for "Save everything" (pure Python: no Krita or PyQt5).

Every layer the plugin paints is saved as its own PNG, numbered in stack order and named after
its painter or style ("perro_02_vincent-van-gogh-saint-remy-period.png"), and the final image
names the visible techniques ("perro_final_andy-warhol+vincent-van-gogh.png"). Existing files are
never overwritten: a free "-2", "-3"... suffix is chosen instead.
"""
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path

from .catalog.search import normalize

MAX_SLUG = 60
FINAL_TECHNIQUES = 3  # techniques named in the final file; the rest become "+N-more"
DEFAULT_BASE = "atelier"
TECHNIQUE_PREFIX = "Technique: "  # operations.technique_mix.LAYER_PREFIX
# The image layers the operations add (their LAYER_NAME / GROUP_NAME); checked against every
# operation module by the Krita integration test (Clean up, Smooth, Integrate and Klein's Edited
# were once missing, and Save left them out).
GENERATED_LAYERS = ("Generated", "Removed object", "Replaced object", "Modified area",
                    "Expanded area", "Added object", "AI refine", "AI upscale", "Enhanced face",
                    "Enhanced hand", "Enhanced foot", "Swapped face", "Original tone",
                    "Original texture", "Cleaned", "Smoothed", "Integrated colour",
                    "Integrated object", "Edited", "Retouched face", "Retouched landscape")


TAG = " · "  # "Removed object · foto bar": the image a layer was made from
SOURCES_JOIN = "+"


def tag(layer_name, sources):
    """The layer name with the images it came from (any previous tag replaced)."""
    base, _ = untag(layer_name)
    sources = [s for s in sources if s]
    return f"{base}{TAG}{SOURCES_JOIN.join(sources)}" if sources else base


def untag(layer_name):
    """(name without the tag, the source images in it)."""
    base, sep, sources = (layer_name or "").rpartition(TAG)
    if not sep:
        return layer_name, []
    return base, [s for s in sources.split(SOURCES_JOIN) if s]


def slug(text, fallback=DEFAULT_BASE):
    """Lowercase ASCII words joined by hyphens, cut at a word to MAX_SLUG characters."""
    words = normalize(text or "").replace("_", " ").split()
    out = ""
    for word in words:
        candidate = f"{out}-{word}" if out else word
        if len(candidate) > MAX_SLUG:
            break
        out = candidate
    return out or (words[0][:MAX_SLUG] if words else fallback)


def is_generated(layer_name):
    """True for the layers the plugin paints (never the user's own layers, marks or finishing)."""
    base, _ = untag(layer_name)
    return base in GENERATED_LAYERS or base.startswith(TECHNIQUE_PREFIX)


def layer_slug(layer_name):
    """A technique layer is named after its painter or style, any other after the operation."""
    layer_name, _ = untag(layer_name)
    if layer_name.startswith(TECHNIQUE_PREFIX):
        layer_name = layer_name[len(TECHNIQUE_PREFIX):]
    return slug(layer_name, fallback="layer")


@dataclass
class ExportPlan:
    layers: list = field(default_factory=list)  # (layer name, file name), bottom to top
    final: str = ""


def plan_export(document_name, layer_names, visible=()):
    """File names for `layer_names` (bottom to top) and for the final image, whose name lists the
    visible technique layers."""
    base = slug(Path(document_name or "").stem, fallback=DEFAULT_BASE)
    plan = ExportPlan()
    for index, name in enumerate(layer_names, start=1):
        _, sources = untag(name)
        source = f"{slug(' '.join(sources))}_" if sources else ""
        plan.layers.append((name, f"{base}_{index:02d}_{source}{layer_slug(name)}.png"))
    techniques = []
    for name in visible:
        if untag(name)[0].startswith(TECHNIQUE_PREFIX) and layer_slug(name) not in techniques:
            techniques.append(layer_slug(name))
    shown = techniques[:FINAL_TECHNIQUES]
    if len(techniques) > FINAL_TECHNIQUES:
        shown.append(f"{len(techniques) - FINAL_TECHNIQUES}-more")
    plan.final = f"{base}_final_{'+'.join(shown)}.png" if shown else f"{base}_final.png"
    return plan


def unique_path(folder, file_name):
    """`folder/file_name`, or the first free "-2", "-3"... variant: nothing is overwritten."""
    folder, name = Path(folder), Path(file_name)
    path, number = folder / name, 2
    while path.exists():
        path = folder / f"{name.stem}-{number}{name.suffix}"
        number += 1
    return path


SAVE_ROOT = "Krita Atelier"  # inside the user's Pictures folder
SAVE_STAMP = "%Y-%m-%d %H-%M"  # sorts by date in any file manager


def save_folder(pictures, document_name, when):
    """Where Save puts a document's images when no folder is chosen: one folder per save,
    "<Pictures>/Krita Atelier/<date time> · <document>", "-2", "-3"... when it already exists."""
    base = Path(pictures) / SAVE_ROOT
    name = f"{when.strftime(SAVE_STAMP)}{TAG}{slug(Path(document_name or '').stem, DEFAULT_BASE)}"
    folder, number = base / name, 2
    while folder.exists():
        folder = base / f"{name}-{number}"
        number += 1
    return folder


RECIPES = "Recipes"  # "<Pictures>/Krita Atelier/Recipes/<document> · <tag>"


def pictures_dir(home=None, environ=None):
    """The user's Pictures folder: $ATELIER_PICTURES when set (the tests), else the desktop's
    XDG_PICTURES_DIR (~/.config/user-dirs.dirs: "Imágenes" on a Spanish desktop), else
    ~/Pictures."""
    environ = os.environ if environ is None else environ
    if environ.get("ATELIER_PICTURES"):
        return Path(environ["ATELIER_PICTURES"])
    home = Path(home) if home is not None else Path.home()
    try:
        for line in (home / ".config" / "user-dirs.dirs").read_text(encoding="utf-8").splitlines():
            if line.startswith("XDG_PICTURES_DIR="):
                value = line.split("=", 1)[1].strip().strip('"')
                return Path(value.replace("$HOME", str(home)))
    except OSError:
        pass
    return home / "Pictures"


def recipe_folder(document_name, pictures):
    """Where a document's recipes go: "<Pictures>/Krita Atelier/Recipes/<document> · <tag>",
    the tag a short hash of the document's folder (two photos named alike stay apart); None for
    an unsaved document. They used to go next to the photo, one "<photo>.atelier" folder each,
    and cluttered the user's Pictures folder."""
    if not document_name:
        return None
    path = Path(document_name)
    tag = hashlib.sha1(str(path.parent).encode("utf-8")).hexdigest()[:6]
    return Path(pictures) / SAVE_ROOT / RECIPES / f"{path.stem}{TAG}{tag}"


def legacy_recipe_folder(document_name):
    """The "<document>.atelier" folder next to the document, where older versions wrote."""
    if not document_name:
        return None
    path = Path(document_name)
    return path.with_name(path.stem + ".atelier")
