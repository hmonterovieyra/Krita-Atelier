"""Catalogues of the people studios (Wardrobe, Hair, Expression): each key is a short English
phrase Klein reads; the panel shows them translated (ui.i18n "look.<key>"). Wardrobe never removes
or reduces clothing: `reduces_clothing` refuses such words in the user's own text."""
import re

GARMENTS = ("clothes", "shirt", "jacket", "coat", "dress", "trousers", "skirt", "shoes", "hat")

OUTFITS = {
    "casual_jeans": "a casual outfit: a plain t-shirt and blue jeans",
    "casual_summer": "a light summer outfit: a linen shirt and chino trousers",
    "business_suit": "a tailored dark business suit with a white shirt",
    "business_dress": "an elegant knee-length business dress with a blazer",
    "formal_tuxedo": "a black tuxedo with a bow tie",
    "evening_gown": "a long elegant evening gown",
    "sports_tracksuit": "a sports tracksuit",
    "sports_running": "running clothes: a long-sleeved sports top and leggings",
    "winter_coat": "a warm winter coat with a scarf",
    "raincoat": "a yellow raincoat",
    "leather_jacket": "a black leather jacket over a t-shirt",
    "denim_jacket": "a denim jacket over a hoodie",
    "knit_sweater": "a chunky knit sweater",
    "uniform_doctor": "a doctor's white coat over scrubs",
    "uniform_chef": "a chef's white jacket and apron",
    "uniform_pilot": "an airline pilot's uniform",
    "traditional_kimono": "a traditional Japanese kimono",
    "traditional_poncho": "a traditional Andean woollen poncho",
    "period_victorian": "Victorian-era clothing",
    "period_twenties": "1920s clothing",
    "period_renaissance": "Renaissance clothing",
    "fantasy_knight": "a medieval knight's armour",
    "fantasy_wizard": "a long wizard's robe",
    "scifi_suit": "a futuristic science-fiction suit",
    "astronaut": "an astronaut's spacesuit",
}

HAIRSTYLES = {
    "pixie": "a short pixie cut",
    "buzz_cut": "a buzz cut",
    "crew_cut": "a classic short crew cut",
    "undercut": "an undercut with longer hair on top",
    "side_part": "a classic side-parted short haircut",
    "quiff": "a quiff",
    "bob": "a chin-length bob",
    "long_bob": "a shoulder-length lob",
    "fringe": "straight bangs (a fringe)",
    "curtain_bangs": "curtain bangs",
    "layers": "a layered medium-length haircut",
    "long_straight": "long straight hair",
    "long_waves": "long wavy hair",
    "beach_waves": "loose beach waves",
    "curly": "voluminous curly hair",
    "afro": "a full afro",
    "braids": "two long braids",
    "box_braids": "box braids",
    "french_braid": "a French braid",
    "ponytail": "a high ponytail",
    "bun": "a neat bun",
    "messy_bun": "a messy bun",
    "updo": "an elegant updo",
    "mohawk": "a mohawk",
    "kids_bowl": "a children's bowl cut",
    "kids_pigtails": "children's pigtails",
    "fantasy_long": "very long flowing fantasy hair",
}

HAIR_COLOURS = {
    "black": "black",
    "dark_brown": "dark brown",
    "chestnut": "chestnut brown",
    "auburn": "auburn",
    "copper": "copper red",
    "blonde": "golden blonde",
    "platinum": "platinum blonde",
    "grey": "natural grey",
    "white": "white",
    "highlights": "with blonde highlights",
    "balayage": "with a soft balayage",
    "ombre": "with an ombre from dark roots to light ends",
    "pastel_pink": "pastel pink",
    "blue": "vivid blue",
}

EXPRESSIONS = {
    "smile": "a warm, gentle smile",
    "big_smile": "a broad smile showing the teeth",
    "laugh": "laughing",
    "sad": "a sad expression",
    "surprised": "a surprised expression, eyebrows raised and mouth slightly open",
    "angry": "an angry expression with a frown",
    "calm": "a calm, serene expression",
    "serious": "a serious, neutral expression",
    "look_left": "the eyes looking to the left",
    "look_right": "the eyes looking to the right",
    "look_camera": "the eyes looking straight at the camera",
    "raised_eyebrows": "raised eyebrows",
    "eyes_closed": "the eyes gently closed",
    "eyes_wide": "the eyes wide open",
    "mouth_open": "the mouth slightly open",
    "wink": "a playful wink",
}

_REDUCING = re.compile(
    r"\b(naked|nude|nudity|topless|shirtless|bottomless|lingerie|underwear|bra|panties|thong|"
    r"bikini|see[- ]through|sheer|transparent|undress\w*|striptease|stripped|take off|remove the|"
    r"without (?:a |the )?(?:shirt|top|clothes|dress)|desnud\w*|lencer[ií]a|ropa interior|"
    r"tanga|transparente\w*|sin (?:ropa|camisa|blusa|vestido|polera)|quit\w* la ropa)\b",
    re.IGNORECASE)


def reduces_clothing(text):
    """True when `text` asks to remove clothing or to reduce what it covers (English or Spanish)."""
    return bool(_REDUCING.search(" ".join(str(text or "").split())))


def look(table, key, extra):
    """The phrase for `key` in `table` (None: none chosen) followed by the user's own words."""
    words = " ".join(str(extra or "").split()).strip(" ,.")
    if key is not None and key not in table:
        raise ValueError(f"unknown choice {key!r}")
    parts = [table[key]] if key is not None else []
    if words:
        parts.append(words)
    if not parts:
        raise ValueError("choose a look or describe it")
    return ", ".join(parts)
