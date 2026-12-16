"""Comparing the name on a label with a product's name on the webshop.

The two are written by different people and read by an OCR engine, so equal
names rarely look equal: "egetrae" for "egetræ", "0130" or "|130" for "Ø130",
and on the labels from the German shop "Dunkelbeige" for "Mørk Beige". The
rules here forgive those, and nothing that could be another product: "Bali"
is not "Cali", and "140x200" is not "200x300".
"""

import difflib
import functools
import re

from .parsing import PART_PREFIX_RE, STK_TAG_RE

DEFAULT_TITLE_RE = re.compile(r"\bDefault Title\b", flags=re.IGNORECASE)

# Letters the OCR mixes up (egetræ/egetrae, armlæn/armlaen), and the German
# ones, as their plain ones
_PLAIN_LETTERS = str.maketrans(
    {"æ": "ae", "ø": "o", "å": "a", "ä": "a", "ö": "o", "ü": "u", "ß": "ss", "é": "e", "è": "e", "à": "a"}
)
# The ways "Ø130" is read: with the Ø as another round character, or lost.
# Another digit only in front of three, as "180" may really be 180 cm while no
# furniture is 8130
_READ_DIAMETER_RE = re.compile(r"(?:[0oqdgc]|\d(?=\d{3}))?(\d{2,3})")

# The words on the German shop's labels, in Danish: every way the Danish shop
# may say it, the usual one first. The item numbers are the same in both shops,
# so this is only for checking that the name agrees with the number, and for
# searching by name; a word that is missing here sends the label to review.
_GERMAN = {
    # Furniture
    "sitzer": ("personers",),
    "sofa": ("sofa",),
    "ecksofa": ("hjørnesofa",),
    "schlafsofa": ("sovesofa",),
    "ecke": ("hjørne",),
    "chaiselongue": ("chaiselong",),
    "eckmodul": ("hjørnemodul",),
    "sitzmodul": ("sædemodul",),
    "mittelmodul": ("midtermodul",),
    "liegemodul": ("hvilemodul",),
    "sessel": ("lænestol",),
    "loungesessel": ("loungestol", "lænestol"),
    "hocker": ("puf", "skammel"),
    "fußhocker": ("fodskammel",),
    "pouf": ("puf",),
    "bank": ("bænk",),
    "stuhl": ("stol",),
    "esszimmerstuhl": ("spisebordsstol",),
    "esszimmerstühle": ("spisebordsstole",),
    "counterstuhl": ("counterstol",),
    "barstuhl": ("barstol",),
    "barhocker": ("barstol",),
    "tisch": ("bord",),
    "esstisch": ("spisebord",),
    "couchtisch": ("sofabord",),
    "beistelltisch": ("sidebord", "hjørnebord"),
    "ecktisch": ("hjørnebord",),
    "konsolentisch": ("konsolbord",),
    "nachttisch": ("sengebord",),
    "schreibtisch": ("skrivebord",),
    "zusatzplatte": ("tillægsplade", "tillægsplader"),
    "zusatzplatten": ("tillægsplader", "tillægsplade"),
    "sideboard": ("skænk",),
    "kommode": ("kommode",),
    "regal": ("reol",),
    "wandregal": ("væghylde",),
    "schrank": ("skab",),
    "bett": ("seng",),
    "spiegel": ("spejl",),
    "teppich": ("tæppe",),
    "sockel": ("piedestal",),
    # What it is like
    "links": ("venstrevendt", "venstre"),
    "rechts": ("højrevendt", "højre"),
    "wendbar": ("vendbar",),
    "klein": ("lille",),
    "kleine": ("lille",),
    "kleiner": ("lille",),
    "kleines": ("lille",),
    "groß": ("stor",),
    "großes": ("stor",),
    "stauraum": ("opbevaring",),
    "bettkasten": ("opbevaring",),
    "armlehne": ("armlæn",),
    "armlehnen": ("armlæn",),
    "drehfunktion": ("drejefunktion",),
    "auszug": ("udtræk",),
    "stapelbar": ("stabelbar",),
    "rund": ("rundt", "rund"),
    "mit": ("med", "m", "inkl"),
    "ohne": ("uden", "ekskl"),
    "und": ("og",),
    # What it is made of
    "eiche": ("egetræ", "eg"),
    "eichenholz": ("egetræ", "eg"),
    "räuchereiche": ("røget egetræ", "røget eg"),
    "geräuchert": ("røget",),
    "geräucherte": ("røget",),
    "geräuchertes": ("røget",),
    "nussbaum": ("valnød",),
    "walnuss": ("valnød",),
    "stoff": ("stof",),
    "leder": ("læder",),
    "kunstleder": ("pu læder",),
    "samt": ("fløjl",),
    "geflecht": ("flet",),
    "naturgeflecht": ("naturflet",),
    "stahl": ("stål",),
    "travertinmarmor": ("travertin marmor",),
    # Colours; dunkel- and hell- are put together in _in_danish
    "weiß": ("hvid",),
    "schwarz": ("sort",),
    "grau": ("grå",),
    "braun": ("brun",),
    "grün": ("grøn",),
    "blau": ("blå",),
    "gelb": ("gul",),
    "rot": ("rød",),
    "kupfer": ("kobber",),
}
_GERMAN_SHADES = {"dunkel": "mørk", "hell": "lys"}

# What the shop has renamed since the labels were printed (December 2026): the
# same item numbers, but "røget egetræ" is now "espresso egetræ". Only for a
# product found by its number, see words_for_number.
_RENAMED = {"espresso": "røget"}


def name_tokens(name: str) -> list[str]:
    """The words used to compare a label's product name with a webshop
    name: lowercase, punctuation and "|" dropped, × read as x, and without
    a "- 6 stk." quantity tag or a "1/2 " part prefix - those are on the
    label but never in the shop's name."""
    name = PART_PREFIX_RE.sub("", (name or "").strip())
    name = STK_TAG_RE.sub("", name)
    name = DEFAULT_TITLE_RE.sub("", name).replace("×", "x")
    return [token for token in re.split(r"[^\w]+", name.casefold()) if token]


def _plain(word: str) -> str:
    return word.casefold().translate(_PLAIN_LETTERS)


_GERMAN_PLAIN = {_plain(word): danish for word, danish in _GERMAN.items()}


@functools.lru_cache(maxsize=10_000)
def _in_danish(token: str) -> tuple[tuple[str, ...], ...]:
    """The Danish for a German word - each way to say it, as its words - or
    nothing for a word that isn't German (or isn't known)."""
    word = _plain(token)
    ways = [tuple(danish.split()) for danish in _GERMAN_PLAIN.get(word, ())]
    for german, danish in _GERMAN_SHADES.items():
        colour = word.removeprefix(german)
        if colour != word and colour:
            for (shade,) in _in_danish(colour) or ((colour,),):
                ways += [(danish, shade), (danish + shade,), (danish + "e" + shade,)]
    return tuple(ways)


def danish_search_text(label_tokens: list[str]) -> str:
    """The label's name as the Danish shop's search knows it."""
    return " ".join(" ".join(_in_danish(token)[0]) if _in_danish(token) else token for token in label_tokens)


@functools.lru_cache(maxsize=100_000)
def tokens_match(label_token: str, shop_token: str) -> bool:
    """Exact match, or a match despite one of these OCR slips:
    - æ, ø and å as plain letters ("egetrae")
    - the Ø of a diameter as another round character, or lost ("0130", "130")
    - a "|" read as "1"/"I"/"l" and glued onto the next word
      ("1200x100" for "| 200x100", "Iopbevaring" for "| opbevaring")
    - a small misread inside a longer plain word
    Otherwise numbers, sizes and short words must match exactly: "Bali" is
    not "Cali", and "140x200" is not "200x300"."""
    diameter = shop_token[1:] if shop_token[:1] == "ø" and shop_token[1:].isdigit() else ""
    label_token, shop_token = _plain(label_token), _plain(shop_token)
    if label_token == shop_token:
        return True
    if diameter:
        read = _READ_DIAMETER_RE.fullmatch(label_token)
        return read is not None and read[1] == diameter
    if len(shop_token) >= 3 and label_token[:1] in ("1", "i", "l") and label_token[1:] == shop_token:
        return True
    return (
        len(label_token) >= 5
        and len(shop_token) >= 5
        and label_token.isalpha()
        and shop_token.isalpha()
        and difflib.SequenceMatcher(None, label_token, shop_token).ratio() >= 0.85
    )


def _is_there(token: str, others: list[str]) -> bool:
    return any(tokens_match(token, other) for other in others)


def token_coverage(tokens: list[str], other_tokens: list[str]) -> float:
    """Share of a label's words found in a shop name's words (0.0 - 1.0),
    in Danish or German. A word may be written as one in one name and as two
    in the other ("butterflyudtræk", "butterfly udtræk")."""
    if not tokens:
        return 0.0
    pairs = [first + second for first, second in zip(other_tokens, other_tokens[1:], strict=False)]
    found = [
        _is_there(token, other_tokens)
        or (len(token) >= 8 and _is_there(token, pairs))
        or any(all(_is_there(word, other_tokens) for word in way) for way in _in_danish(token))
        for token in tokens
    ]
    for index in range(len(tokens) - 1):
        together = tokens[index] + tokens[index + 1]
        if len(together) >= 8 and together.isalpha() and _plain(together) in map(_plain, other_tokens):
            found[index] = found[index + 1] = True
    return sum(found) / len(tokens)


def words_for_number(name: str, url: str, sibling_names: list[str]) -> list[str]:
    """The words a label may use for the variant its number belongs to. The
    number has already told which product and variant it is, so besides the
    shop's name these may be:
    - what the shop called it before: the words in its link ("vega-rundt-
      marmor-sofabord"), and the old name of what it has renamed
    but never a word that tells another variant of the product apart."""
    words = name_tokens(name)
    others = {word for sibling in sibling_names for word in name_tokens(sibling)} - set(words)
    old_words = re.split(r"\W+", url.split("?")[0].rsplit("/", 1)[-1])
    old_words += [old for new, old in _RENAMED.items() if new in words]
    return words + [word for word in old_words if word and not _is_there(word, list(others))]
