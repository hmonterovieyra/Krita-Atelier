"""Choose a public-domain painting and a paint-only detail for each painter of the catalog.

    python3 scripts/fetch_paintings.py [--deep] [--limit N] [--only artist_id ...]

--deep is the second pass for painters with no clean detail: smaller windows, more of them asked.

For each public-domain painter (catalog.paintings: died before 1956) without an entry in
paintings.json: Wikidata gives their paintings with an image, ranked by how many Wikipedia
articles they have; Wikimedia Commons must state the file is in the public domain; then windows of
the painting are scored by texture (brushwork) and, richest first, the local vision model (Ollama,
gemma3:4b) must see no person, face, animal, letters or signature in the window. The first clean
window becomes the detail. Files in REJECTED_FILES (rejected by eye) are skipped. Everything chosen is written to paintings.json and assets/paintings/;
what could not be chosen is listed in dist/paintings_report.json. Nothing here runs in Krita.

Development tool: needs internet, Pillow and Ollama. Review the details before committing them.
"""
import base64
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "KritaAtelier-dev-script/1.0"}
WIKIDATA = "https://www.wikidata.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
OLLAMA = "http://127.0.0.1:11434/api/generate"
VISION_MODEL = "gemma3:4b"
SOURCE_WIDTH = 1280  # the painting is read at this width: one of the thumbnail sizes Commons
# serves without a 429 (https://w.wiki/GHai); 1600 was refused
DETAIL_SIDE = 768  # the shipped detail's long side at most
MIN_TEXTURE = 6.0  # flatter windows (plain sky, empty background) are never chosen
TOP_WINDOWS = 5  # the vision model is asked about this many windows per painting at most
DEEP_TOP_WINDOWS = 12  # in the second pass (--deep), for painters whose richest windows had figures
MAX_WORKS = 4  # and about this many paintings per painter (each answer takes about 6 s)
# Measured 2026-11-29 on the shipped details and on The Birth of Venus: a bare "any person,
# letters…?" rejected Monet's water; naming what does not count kept it, and every window with a
# figure was still refused. The model errs towards refusing, the safe side.
QUESTION = ("This is a crop from a painting. Is there a recognizable person, face, hand, animal, "
            "or written text or signature in it? Brushstrokes, patterns, ornament, sky, water, "
            "trees, landscape or fabric do not count. Answer with one word: yes or no.")


# Files whose detail was rejected by eye (a photograph, a figure the vision check missed, a frame);
# the run skips them and looks at the painter's next work.
REJECTED_FILES = {
    "Urizen by William Blake.jpg",  # william_blake: part of a figure
    "Utagawa Hiroshige - Evening Shower at Atake and the Great Bridge.jpg",  # utagawa_hiroshige: the paper margin
    "Pieter Bruegel the Elder - Hunters in the Snow (Winter) - Google Art Project.jpg",  # pieter_bruegel_the_elder: skaters
    "Europe a Prophecy copy K plate 01.jpg",  # william_blake: a figure's hair and leg
    "John Henry Fuseli - The Nightmare.JPG",  # henry_fuseli: the sleeper's body
    "Camille Pissarro - Les Ponts Boieldieu à Rouen, matin, temps mouillé 1140.jpg",  # camille_pissarro: people walking
    "Toulouse-Lautrec - La Blanchisseuse.jpg",  # henri_de_toulouse_lautrec: a figure
    "A Sunday on La Grande Jatte, Georges Seurat, 1884.jpg",  # georges_seurat: people
    "Hilma af Klint - Primordial Chaos 01.jpg",  # hilma_af_klint: a photograph of a gallery
    "Ramon Casas Charge.jpg",  # ramon_casas: a crowd
    "Kirchner Berlin Street Scene 1913.jpg",  # ernst_ludwig_kirchner: figures
    "Tokaido53 Hara.jpg",  # utagawa_hiroshige: writing
    "Reza Abbasi - Two Lovers (1630).jpg",  # reza_abbasi: mostly the page margin
    "Amrita Sher-Gil Group of Three Girls.jpg",  # amrita_sher_gil: figures
    "Hanover Merzbau.jpg",  # kurt_schwitters: a photograph of an installation
    "Marianne Dulac 1 F.jpg",  # edmund_dulac: a postage stamp
    "Honcho Suikoden Goketsu (BM 1973,0723,0.29 76).jpg",  # utagawa_kuniyoshi: a colour scale and the book edge
    "Riza-i Abbasi Young Man with a Sword - Detroit Institute of Arts.jpg",  # reza_abbasi: mostly the page margin
    "The eight horses (Xu Beihong).jpg",  # xu_beihong: part of a bird
    "Duccio Di Buoninsegna - Madonna col Bambino.jpg",  # duccio: gilded frame
    "Assisis Basilica superiore.jpg",  # giotto: a photograph of the basilica
    "Villa Barbaro panoramica fronte Marcok.jpg",  # paolo_veronese: a photograph of the villa
    "Johannes Vermeer - Het melkmeisje - Google Art Project.jpg",  # johannes_vermeer: hands
    "Slave-ship.jpg",  # j_m_w_turner: a leg in the water
    "Velasco Valle de Mexico 1877.gif",  # jose_maria_velasco: a blocky small scan
    "Pissarro - Pont Boieldieu in Rouen, Rainy Weather.jpg",  # camille_pissarro: people and horses
    "Edvard Munch, 1893, The Scream, oil, tempera and pastel on cardboard, 91 x 73 cm, National Gallery of Norway.jpg",  # edvard_munch: figures
    "Hilma af Klint - The Dove.jpg",  # hilma_af_klint: a photograph of a gallery
    "Zittend naakt, Amedeo Modigliani, (1917), Koninklijk Museum voor Schone Kunsten Antwerpen, 2060.jpg",  # amedeo_modigliani: skin
    "Circle of Diego Quispe Tito - The Legend of Santa Sophronia - Google Art Project.jpg",  # diego_quispe_tito: flying figures
    "Katsushika Hokusai - The Great Wave off the Coast of Kanagawa LCCN2008660568.jpg",  # katsushika_hokusai: rowers
    "15-10-27-Els Quatre Gats-RalfR-WMA 2740a.jpg",  # ramon_casas: legs
}


# -- pure --------------------------------------------------------------------------------------

def windows(deep=False):
    """Candidate boxes (fractions of the painting): a 3x3 grid of 40 % windows and a 3x3 grid of
    30 % windows, from the corners to the middle; `deep` adds a 4x4 grid of 22 % windows, small
    enough to fit between the figures of a crowded painting."""
    grids = [(0.4, (0.0, 0.3, 0.6)), (0.3, (0.0, 0.35, 0.7))]
    if deep:
        grids.append((0.22, (0.0, 0.26, 0.52, 0.78)))
    out = []
    for size, steps in grids:
        for y in steps:
            for x in steps:
                out.append((round(x, 2), round(y, 2), round(x + size, 2), round(y + size, 2)))
    return out


def texture(gray, width, height):
    """How much brushwork a window holds: the mean absolute difference between neighbouring
    pixels (gray bytes, width x height); 0 for a flat area."""
    total, count = 0, 0
    for y in range(height):
        row = y * width
        for x in range(width):
            value = gray[row + x]
            if x + 1 < width:
                total += abs(value - gray[row + x + 1])
                count += 1
            if y + 1 < height:
                total += abs(value - gray[row + width + x])
                count += 1
    return total / count if count else 0.0


def choose(scored, is_clean, top=TOP_WINDOWS):
    """The richest window (scored: [(box, texture)]) that `is_clean(box)` accepts, asked richest
    first, at most `top` of them, stopping at the first clean one; windows under
    MIN_TEXTURE are never asked."""
    for box, score in sorted(scored, key=lambda item: -item[1])[:top]:
        if score < MIN_TEXTURE:
            return None
        if is_clean(box):
            return box
    return None


def died_in(year, years):
    """Wikidata's death `year` matches the catalog's span: exactly, or within 3 years when the
    span is approximate ("c. 1360–1430")."""
    found = [int(y) for y in __import__("re").findall(r"\d{4}", years or "")]
    if year is None or len(found) < 2:
        return False
    slack = 3 if "c." in years else 0
    return abs(year - found[1]) <= slack


def public_domain(licence):
    return bool(licence) and licence.strip().lower().startswith("public domain")


def clean_answer(text):
    """The vision model said the window shows nothing but paint: exactly "no"."""
    return (text or "").strip().lower().rstrip(".!") == "no"


# -- network -----------------------------------------------------------------------------------

PACE_S = 1.5  # seconds between two requests: Wikidata answered 429 to a faster script
_LAST = [0.0]


def _get(url, params, retries=6):
    """One API request, paced, waiting as long as the server asks (Retry-After) on a 429."""
    query = urllib.parse.urlencode({**params, "format": "json"})
    return json.loads(_fetch(f"{url}?{query}", retries))


def _fetch(url, retries=6):
    """The bytes at `url`, paced, waiting as long as the server asks (Retry-After) on a 429."""
    for attempt in range(retries):
        wait = PACE_S - (time.monotonic() - _LAST[0])
        if wait > 0:
            time.sleep(wait)
        _LAST[0] = time.monotonic()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                        timeout=120) as reply:
                return reply.read()
        except urllib.error.HTTPError as exc:
            if attempt == retries - 1 or exc.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(float(exc.headers.get("Retry-After") or 30 * (attempt + 1)))
        except OSError:
            if attempt == retries - 1:
                raise
            time.sleep(10 * (attempt + 1))


def _year(claims, prop):
    for claim in claims.get(prop, []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        time_ = value.get("time") if isinstance(value, dict) else None
        if time_:
            return int(time_[1:5])
    return None


def find_artist(name, years):
    """The Wikidata id of the person called `name` whose death matches the catalog span `years`
    (died_in), or None."""
    found = _get(WIKIDATA, {"action": "wbsearchentities", "search": name, "language": "en",
                            "type": "item", "limit": 7}).get("search", [])
    ids = [item["id"] for item in found]
    if not ids:
        return None
    entities = _get(WIKIDATA, {"action": "wbgetentities", "ids": "|".join(ids),
                               "props": "claims"})["entities"]
    for qid in ids:
        if died_in(_year(entities[qid].get("claims", {}), "P570"), years):
            return qid
    return None


def paintings_of(qid, limit=12):
    """[(work label, year, Commons file name, Wikipedia articles)] of works created by `qid` that
    have an image, the most written-about first."""
    hits = _get(WIKIDATA, {"action": "query", "list": "search", "srlimit": 30,
                           "srsearch": f"haswbstatement:P170={qid} haswbstatement:P18"})
    ids = [hit["title"] for hit in hits["query"]["search"]]
    if not ids:
        return []
    entities = _get(WIKIDATA, {"action": "wbgetentities", "ids": "|".join(ids),
                               "props": "claims|sitelinks|labels", "languages": "en"})["entities"]
    out = []
    for qid_, entity in entities.items():
        claims = entity.get("claims", {})
        image = claims.get("P18", [{}])[0].get("mainsnak", {}).get("datavalue", {}).get("value")
        if not image:
            continue
        label = entity.get("labels", {}).get("en", {}).get("value", qid_)
        out.append((label, _year(claims, "P571"), image, len(entity.get("sitelinks", {}))))
    return sorted(out, key=lambda work: -work[3])[:limit]


def commons_file(name):
    """(thumbnail URL at SOURCE_WIDTH, file page URL, licence) of a Commons file."""
    pages = _get(COMMONS_API, {"action": "query", "titles": f"File:{name}", "prop": "imageinfo",
                               "iiprop": "url|extmetadata", "iiurlwidth": SOURCE_WIDTH})
    page = next(iter(pages["query"]["pages"].values()))
    info = page.get("imageinfo", [{}])[0]
    licence = info.get("extmetadata", {}).get("LicenseShortName", {}).get("value")
    return info.get("thumburl"), info.get("descriptionurl"), licence


def download(url):
    from PIL import Image
    return Image.open(io.BytesIO(_fetch(url))).convert("RGB")


def vision_clean(image):
    """The local vision model sees nothing but paint in `image` (a PIL image)."""
    buffer = io.BytesIO()
    small = image.copy()
    small.thumbnail((512, 512))
    small.save(buffer, "JPEG", quality=90)
    body = json.dumps({"model": VISION_MODEL, "prompt": QUESTION, "stream": False,
                       "images": [base64.b64encode(buffer.getvalue()).decode("ascii")],
                       "options": {"temperature": 0}}).encode("utf-8")
    request = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as reply:
        return clean_answer(json.load(reply).get("response"))


# -- the whole run -----------------------------------------------------------------------------

def crop(image, box):
    w, h = image.size
    return image.crop((round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)))


def detail_for(image, deep=False):
    """The chosen box of `image`, or None."""
    scored = []
    for box in windows(deep):
        gray = crop(image, box).convert("L").resize((64, 64))
        scored.append((box, texture(gray.tobytes(), 64, 64)))
    return choose(scored, lambda box: vision_clean(crop(image, box)),
                  top=DEEP_TOP_WINDOWS if deep else TOP_WINDOWS)


def run(only=(), limit=None, deep=False):
    sys.path.insert(0, str(REPO))
    from krita_atelier.catalog import load as load_catalog
    from krita_atelier.catalog import paintings
    manifest_path = Path(paintings.MANIFEST_PATH)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    have = {entry["artist"] for entry in data["paintings"]}
    report = {"no_wikidata": [], "no_public_domain_work": [], "no_clean_detail": [], "added": [],
              "errors": []}
    artists = [a for a in load_catalog().artists.values()
               if (paintings.death_year(a.years) or 9999) < paintings.PUBLIC_DOMAIN_BEFORE
               and a.id not in have and (not only or a.id in only)]
    for artist in artists[:limit]:
        try:
            _one(artist, data, manifest_path, report, paintings, deep)
        except Exception as exc:  # noqa: BLE001 - one painter's failure never stops the run
            report["errors"].append(f"{artist.id}: {exc}")
            print(f"{artist.id}: error {exc}", flush=True)
    out = REPO / "dist"
    out.mkdir(exist_ok=True)
    (out / "paintings_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def _one(artist, data, manifest_path, report, paintings, deep=False):
    """Choose and write the work and detail of one painter, or say in `report` why not."""
    qid = find_artist(artist.name, artist.years)
    if qid is None:
        report["no_wikidata"].append(artist.id)
        print(f"{artist.id}: not found on Wikidata", flush=True)
        return
    chosen, any_public_domain = None, False
    for label, year, name, _links in paintings_of(qid)[:MAX_WORKS]:
        if name in REJECTED_FILES:
            continue
        thumb, page, licence = commons_file(name)
        if not thumb or not public_domain(licence):
            continue
        any_public_domain = True
        image = download(thumb)
        box = detail_for(image, deep)
        if box is not None:
            chosen = (label, year, name, page, licence, image, box)
            break
    if chosen is None:
        reason = "no_clean_detail" if any_public_domain else "no_public_domain_work"
        report[reason].append(artist.id)
        print(f"{artist.id}: {reason}", flush=True)
        return
    label, year, name, page, licence, image, box = chosen
    detail = crop(image, box)
    detail.thumbnail((DETAIL_SIDE, DETAIL_SIDE))
    patch = f"{artist.id}.jpg"
    detail.save(Path(paintings.PATCH_DIR) / patch, quality=88, optimize=True)
    data["paintings"].append({"artist": artist.id, "title": label,
                              "year": str(year) if year else "", "file": f"File:{name}",
                              "source": page, "licence": licence, "box": list(box),
                              "patch": patch})
    manifest_path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
    report["added"].append(artist.id)
    print(f"{artist.id}: {label} ({year}) {box}", flush=True)

if __name__ == "__main__":
    args = sys.argv[1:]
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    only = [a for a in args[args.index("--only") + 1:] if not a.startswith("--")] if "--only" in args else ()
    result = run(only=only, limit=limit, deep="--deep" in args)
    print({key: len(value) for key, value in result.items()})
