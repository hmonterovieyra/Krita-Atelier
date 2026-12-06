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

# One garment offers its own kinds (all the clothes offers the outfits above): a hat never becomes
# a business suit. Keys shared with OUTFITS mean the same thing.
GARMENT_LOOKS = {
    "shirt": {"white_shirt": "a crisp white button-up shirt",
              "flannel_shirt": "a checked flannel shirt",
              "hawaiian_shirt": "a Hawaiian shirt with a floral print",
              "plain_tshirt": "a plain t-shirt",
              "silk_blouse": "a silk blouse"},
    "jacket": {"leather_jacket": "a black leather jacket",
               "denim_jacket": "a denim jacket",
               "blazer": "a tailored blazer",
               "bomber_jacket": "a bomber jacket"},
    "coat": {"winter_coat": "a warm winter coat",
             "raincoat": "a yellow raincoat",
             "trench_coat": "a beige trench coat",
             "wool_overcoat": "a long dark wool overcoat"},
    "dress": {"evening_gown": "a long elegant evening gown",
              "summer_dress": "a light floral summer dress",
              "business_dress": "an elegant knee-length business dress",
              "little_black_dress": "a little black dress"},
    "trousers": {"blue_jeans": "blue jeans",
                 "chinos": "chino trousers",
                 "suit_trousers": "tailored suit trousers",
                 "cargo_trousers": "cargo trousers"},
    "skirt": {"pencil_skirt": "a pencil skirt",
              "pleated_skirt": "a pleated skirt",
              "maxi_skirt": "a long maxi skirt",
              "denim_skirt": "a denim skirt"},
    "shoes": {"white_sneakers": "white sneakers",
              "ankle_boots": "leather ankle boots",
              "high_heels": "high heels",
              "loafers": "leather loafers"},
    "hat": {"fedora": "a fedora",
            "beanie": "a knit beanie",
            "baseball_cap": "a baseball cap",
            "sun_hat": "a wide-brimmed sun hat"},
}


def wardrobe_choices(garment):
    """The looks offered for `garment`: the whole outfits for all the clothes, else that
    garment's own kinds."""
    if garment == "clothes":
        return OUTFITS
    if garment not in GARMENT_LOOKS:
        raise ValueError(f"unknown garment {garment!r}; expected one of {GARMENTS}")
    return GARMENT_LOOKS[garment]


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
# Colours that need length: not offered with cuts too short to show them.
VERY_SHORT = ("buzz_cut", "crew_cut")
SHORT = ("pixie", "undercut", "side_part", "quiff", "mohawk", "kids_bowl")
NEEDS_LENGTH = {"very_short": {"highlights", "balayage", "ombre"},
                "short": {"balayage", "ombre"}}


def hair_colours(hairstyle):
    """The colours offered with `hairstyle` (None: the same hairstyle, length unknown: all)."""
    if hairstyle is not None and hairstyle not in HAIRSTYLES:
        raise ValueError(f"unknown hairstyle {hairstyle!r}")
    left_out = (NEEDS_LENGTH["very_short"] if hairstyle in VERY_SHORT
                else NEEDS_LENGTH["short"] if hairstyle in SHORT else set())
    return tuple(key for key in HAIR_COLOURS if key not in left_out)

# Expression is two choices: the emotion (its strength said in words) and, optionally, what the
# eyes or the mouth do. An action that contradicts or repeats the emotion is not offered with it.
EMOTIONS = {
    "smile": "a warm, gentle smile",
    "big_smile": "a broad smile showing the teeth",
    "laugh": "laughing",
    "sad": "a sad expression",
    "surprised": "a surprised expression, eyebrows raised and mouth slightly open",
    "angry": "an angry expression with a frown",
    "calm": "a calm, serene expression",
    "serious": "a serious, neutral expression",
    # mixes of two feelings, kept because Klein paints them well (checked on a real portrait)
    "bittersweet": "a bittersweet expression: sad eyes with a faint, wistful smile",
    "nervous_smile": "a nervous smile with worried eyebrows",
    "tears_of_joy": "a joyful smile with tears of joy in the eyes",
    "menacing_smile": "a menacing smile with angry, narrowed eyes",
}
MIXES = ("bittersweet", "nervous_smile", "tears_of_joy", "menacing_smile")
FACE_ACTIONS = {
    "look_left": "the eyes looking to the left",
    "look_right": "the eyes looking to the right",
    "look_camera": "the eyes looking straight at the camera",
    "raised_eyebrows": "raised eyebrows",
    "eyes_closed": "the eyes gently closed",
    "eyes_wide": "the eyes wide open",
    "mouth_open": "the mouth slightly open",
    "wink": "a playful wink",
}
EXPRESSIONS = {**EMOTIONS, **FACE_ACTIONS}
CLASHES = {  # the actions an emotion contradicts or already has
    "big_smile": {"mouth_open"},
    "laugh": {"mouth_open"},
    "sad": {"wink"},
    "surprised": {"raised_eyebrows", "mouth_open", "eyes_wide", "eyes_closed", "wink"},
    "angry": {"raised_eyebrows", "wink"},
    "calm": {"eyes_wide", "raised_eyebrows", "wink"},
    "serious": {"wink"},
    "bittersweet": {"wink", "eyes_wide", "mouth_open"},
    "nervous_smile": {"wink"},
    "tears_of_joy": {"wink"},
    "menacing_smile": {"raised_eyebrows", "eyes_wide", "wink"},
}


def face_actions(emotion):
    """The eye and mouth actions offered with `emotion` (None: all), in catalogue order."""
    if emotion is not None and emotion not in EMOTIONS:
        raise ValueError(f"unknown emotion {emotion!r}")
    clash = CLASHES.get(emotion, set())
    return tuple(key for key in FACE_ACTIONS if key not in clash)


def expression_words(emotion, action, details):
    """(the emotion's phrase or "", the action's phrase and the user's words or ""), for
    klein_text.expression_instruction; ValueError when nothing is chosen or the two clash."""
    if action is not None and action not in face_actions(emotion):
        raise ValueError(f"{action!r} is not offered with {emotion!r}")
    words = " ".join(str(details or "").split()).strip(" ,.")
    rest = ", ".join(part for part in (FACE_ACTIONS.get(action, ""), words) if part)
    feeling = EMOTIONS[emotion] if emotion is not None else ""
    if not feeling and not rest:
        raise ValueError("choose an expression or describe it")
    return feeling, rest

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
