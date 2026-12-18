"""Label text -> fields, and label name vs. webshop name. Real OCR output from the test photos."""

import pytest

from label_miner.designs import design_of
from label_miner.names import danish_search_text, name_tokens, token_coverage, words_for_number
from label_miner.parsing import item_part, number_and_name
from label_miner.records import Warning
from label_miner.review import review_question

MISSING_ANTAL = Warning("missing", "Kunne ikke læse antallet", ("antal",))


def parse_label_fields(text):
    """(label, keywords_missing), parsed as the design the text is in."""
    return design_of(text).parse(text)


def label_warnings(text, use_antal=True):
    design = design_of(text)
    return design.warnings(*design.parse(text), use_antal)


# (OCR text in reading order) -> (MK number, name, order number, STAND, part of item)
PARSE_CASES = [
    pytest.param(
        "103169, Palermo chaiselong sofa, venstrevendt Loop Mørk Beige OUTLET 146421 STAND: B",
        ("103169", "Palermo chaiselong sofa, venstrevendt Loop Mørk Beige", "146421", "B", ""),
        id="plain",
    ),
    pytest.param(
        "VN 19987-330, Undra tæppe, 250×350 Beige OUTLET 137980 STAND: B",
        ("VN 19987-330", "Undra tæppe, 250x350 Beige", "137980", "B", ""),
        id="dash inside a supplier code is not the separator",
    ),
    pytest.param(
        "AY H000017492 - Stanford LUX U-sovesofa, højrevendt |opbevaring OUTLET 120332 STAND B",
        ("AY H000017492", "Stanford LUX U-sovesofa, højrevendt | opbevaring", "120332", "B", ""),
        id="supplier code with a letter",
    ),
    pytest.param(
        "101338_1/2,Vega sofabord, latte marmor |090 OUTLET 149426 STAND: B",
        ("101338_1/2", "Vega sofabord, latte marmor | Ø90", "149426", "B", "1/2"),
        id="part of an item in the number",
    ),
    pytest.param(
        "96919 - 2/2 Vega latte marmor sofabord, 90×90 OUTLET 149991 STAND B",
        ("96919", "2/2 Vega latte marmor sofabord, 90x90", "149991", "B", "2/2"),
        id="part of an item in the name",
    ),
    pytest.param(
        "108940 - Carno spisebord, 0120 OUTLET 147433 STAND A",
        ("108940", "Carno spisebord, Ø120", "147433", "A", ""),
        id="diameter read as a zero",
    ),
    pytest.param(
        "OBELK OM 103490, Plush Esszimmerstuhl, Amiya Bouclé Braun OUTLET #DE 2280 STAND: A",
        ("103490", "Plush Esszimmerstuhl, Amiya Bouclé Braun", "#DE 2280", "A", ""),
        id="box print in front of the number",
    ),
    pytest.param(
        "UE 45990201, Carno spisebord, 0120 OUTLET 137.017 STAND: A",
        ("UE 45990201", "Carno spisebord, Ø120", "137017", "A", ""),
        id="smudge read as a dot in the order number",
    ),
    pytest.param(
        "102105 Venice 3 personers sovesofa, opbevaring - Aragon Beige OUTLET FRA LAGER",
        ("102105", "Venice 3 personers sovesofa, opbevaring - Aragon Beige", "FRA LAGER", "", ""),
        id="no separator after the number, no STAND",
    ),
    pytest.param(
        "AY H000022202, Vega sofabord, latte marmor | 90x90 OUTLET 135800 STAND: AP",
        ("AY H000022202", "Vega sofabord, latte marmor | 90x90", "135800", "AP", ""),
        id="unusual STAND kept as printed",
    ),
    # The T1 codes are made up from the shop's SKUs: no photo has one yet
    pytest.param(
        "T1 T-LIS-C-R-DT19, Lissabon chaiselong, højrevendt Danubio Beige OUTLET 142415 STAND: B",
        ("T1 T-LIS-C-R-DT19", "Lissabon chaiselong, højrevendt Danubio Beige", "142415", "B", ""),
        id="supplier code of letters and dashes",
    ),
    pytest.param(
        "T1 T-LIS-K-SILVER-Lissabon XL sædemodul OUTLET 142415 STAND: B",
        ("T1 T-LIS-K-SILVER", "Lissabon XL sædemodul", "142415", "B", ""),
        id="such a code with the name right after the dash",
    ),
    pytest.param(
        "T1 T-LIS-D-L-DT49_1/2 - Lissabon chaiselong, venstrevendt OUTLET 142415 STAND: B",
        ("T1 T-LIS-D-L-DT49_1/2", "Lissabon chaiselong, venstrevendt", "142415", "B", "1/2"),
        id="part of an item with such a code",
    ),
]


# The new design: (OCR text in reading order) -> (MK number, name, order
# number, STAND, part of item, antal). Real OCR output from the 4-11 photos.
NEW_DESIGN_CASES = [
    pytest.param(
        "OUTLET·VARENR. 103469 Roots sofabord, 080 ORDRE NR. 156146 Stand: B Antal:1",
        ("103469", "Roots sofabord, Ø80", "156146", "B", "", "1"),
        id="plain",
    ),
    pytest.param(
        "OUTLET·VARENR. VN 61248-103 Vince tæppe, 230x160 ORDRE NR. 156950 Stand: A Antal:1",
        ("VN 61248-103", "Vince tæppe, 230x160", "156950", "A", "", "1"),
        id="supplier code",
    ),
    pytest.param(
        "OUTLET·VARENR. T1 T-LIS-L-DT19 Lissabon puf ORDRE NR. 156146 Antal:1 Stand: B",
        ("T1 T-LIS-L-DT19", "Lissabon puf", "156146", "B", "", "1"),
        id="supplier code of letters and dashes",
    ),
    pytest.param(
        "OUTLET·VARENR. AY 0000108453 Cholet sengebord, væghængt | vild eg ORDRE NR. 154165 Antal:1 Stand: B",
        ("AY 0000108453", "Cholet sengebord, væghængt | vild eg", "154165", "B", "", "1"),
        id="supplier code, Antal before Stand",
    ),
    pytest.param(
        "OUTLET·VARENR. 103162_1/2 1/2 Palermo chaiselong sofa, venstrevendt - Aragon Blà "
        "ORDRE NR. 124504 Antal:1 Stand: C",
        ("103162_1/2", "1/2 Palermo chaiselong sofa, venstrevendt - Aragon Blå", "124504", "C", "1/2", "1"),
        id="part of an item, name over two lines, å read as à",
    ),
    pytest.param(
        "OUTLET·VARENR. 103485 Curve spisebordsstol ORDRE NR. Lager Antal: 24 Stand: A",
        ("103485", "Curve spisebordsstol", "Lager", "A", "", "24"),
        id="from stock",
    ),
    pytest.param(
        "OUTLET·VARENR. 102511 Plint spisebord, inkl. tillægsplade | 200/250x100 ORDRENR. 152973 "
        "Antal:1 Stand: B",
        ("102511", "Plint spisebord, inkl. tillægsplade | 200/250x100", "152973", "B", "", "1"),
        id="ORDRE NR. read without the space",
    ),
]


@pytest.mark.parametrize(("text", "expected"), NEW_DESIGN_CASES)
def test_parse_new_design(text, expected):
    label, keywords_missing = parse_label_fields(text)
    fields = ("mk_varenummer", "varenavn", "mk_ordrenr", "stand", "part", "antal")
    assert tuple(getattr(label, k) for k in fields) == expected
    assert not keywords_missing
    assert label_warnings(text) == []


@pytest.mark.parametrize(
    ("text", "new"),
    [
        ("OUTLET·VARENR. 103469 Roots sofabord ORDRE NR. 156146 Stand: B Antal:1", True),
        ("103469 Roots sofabord ORDRE NR. 156146 Stand: B Antal:1", True),  # OUTLET·VARENR. not read
        ("103297, Holdbar spisebord OUTLET 152406 STAND:B", False),
        ("103291, Leonora spisebordsstol OUTLET Uden ordre nr. STAND: B", False),
    ],
)
def test_design_is_told_by_its_words(text, new):
    assert design_of(text).name == ("new" if new else "old")


def test_new_design_without_antal_is_reviewed():
    text = "OUTLET·VARENR. 103469 Roots sofabord ORDRE NR. 156146 Stand: B"
    label, keywords_missing = parse_label_fields(text)
    assert label.antal == ""
    assert not keywords_missing  # one label: Antal isn't needed to tell
    assert label_warnings(text) == [MISSING_ANTAL]


@pytest.mark.parametrize(
    "antal",
    [
        "",  # not read at all
        "Atal: 1",  # the word misread: a line printed through it
        "Antal: l",  # the number misread
    ],
)
def test_antal_only_matters_when_it_is_used(antal):
    # A label whose Antal can't be read goes to review only with "Brug
    # labelens Antal som STK" on - off, Antal isn't used, and the review
    # window doesn't show it, so there would be nothing to fix
    text = f"OUTLET·VARENR. 106843 Struct sofabord, 12x6 ORDRE NR. 151153 {antal} Stand: B"
    assert MISSING_ANTAL in label_warnings(text, use_antal=True)
    assert label_warnings(text, use_antal=False) == []


@pytest.mark.parametrize("antal", ["Antal: 1O", "Antal: 2 4", "Antal: l", "Antal: 0", "Antal:"])
def test_new_design_unclear_antal_is_not_guessed(antal):
    text = f"OUTLET·VARENR. 103469 Roots sofabord ORDRE NR. 156146 {antal} Stand: B"
    label, _ = parse_label_fields(text)
    assert label.antal == ""
    assert MISSING_ANTAL in label_warnings(text)


def test_new_design_two_labels_in_one_photo_are_reviewed():
    # Two labels one above the other: the first label's fields read fine,
    # but the second label would silently be lost
    text = (
        "OUTLET·VARENR. 102686 Como puf ORDRE NR. 141807 Antal: 1 Stand: B "
        "OUTLET·VARENR. 106854 Oris sofabord ORDRE NR. 157498 Stand: A Antal:1"
    )
    _, keywords_missing = parse_label_fields(text)
    assert keywords_missing
    assert "partial" in {w.category for w in label_warnings(text)}


def test_old_design_has_no_antal():
    text = "103297, Holdbar spisebord OUTLET 152406 STAND:B"
    label, _ = parse_label_fields(text)
    assert "antal" not in design_of(text).fields and label.antal == ""
    assert label_warnings(text) == []  # so its missing Antal is no warning


@pytest.mark.parametrize(("text", "expected"), PARSE_CASES)
def test_parse_label_fields(text, expected):
    label, _ = parse_label_fields(text)
    fields = ("mk_varenummer", "varenavn", "mk_ordrenr", "stand", "part")
    assert tuple(getattr(label, k) for k in fields) == expected


def test_missing_keywords_are_reported():
    text = "102105 Venice sovesofa OUTLET FRA LAGER"
    _, keywords_missing = parse_label_fields(text)
    categories = {w.category for w in label_warnings(text)}
    assert keywords_missing
    assert {"missing", "partial"} <= categories


def test_unusual_stand_is_suspicious():
    text = "AY H000022202, Vega sofabord OUTLET 135800 STAND: AP"
    assert Warning("suspicious", "Usædvanlig STAND på labelen: »AP«", ("stand",)) in label_warnings(text)


def test_the_question_marks_the_fields_its_warnings_are_about():
    """The review window marks what the warnings say they are about - never
    what their wording happens to mention, which may be reworded any day."""
    text = "AY H000022202, Vega sofabord OUTLET 135800 STAND: AP"
    question = review_question(label_warnings(text))
    assert (question.title, question.fields) == ("Tjek STAND", ("stand",))
    reworded = [Warning("suspicious", "Den står som noget andet", ("stand",))]
    assert review_question(reworded).fields == ("stand",)
    missing = [Warning("missing", "a", ("mk_ordrenr",)), Warning("missing", "b", ("stand",))]
    assert review_question(missing).fields == ("mk_ordrenr", "stand")
    assert review_question([Warning("missing", "c", ("stand",))]).title == "Skriv STAND (A, B eller C)"


@pytest.mark.parametrize(
    ("order_number", "suspicious"),
    [
        ("135800", False),
        ("FRA LAGER", False),
        ("LAGERVARE", False),
        ("#DE 2021", False),
        ("Uden ordre nr.", True),
        ("154197 sniseborus", True),  # box print read into the order number
    ],
)
def test_unusual_order_number_is_suspicious(order_number, suspicious):
    text = f"103291, Leonora spisebordsstol OUTLET {order_number} STAND: B"
    label, _ = parse_label_fields(text)
    assert label.mk_ordrenr == order_number
    assert any(w.category == "suspicious" for w in label_warnings(text)) == suspicious


@pytest.mark.parametrize(
    ("number", "name", "part"),
    [("101338_1/2", "Vega", "1/2"), ("96919", "2/2 Vega", "2/2"), ("101338", "Vega 90x90", "")],
)
def test_item_part(number, name, part):
    assert item_part(number, name) == part


# (name on the label, name on the webshop, same product?)
MATCH_CASES = [
    ("Plush spisebordsstol, Kobber - 1 stk.", "Plush spisebordsstol, Kobber", True),
    (
        "Leonora spisebordsstol, armlæn | Røget egetræ - 6 stk.",
        "Leonora spisebordsstol, armlæn | Røget egetræ",
        True,
    ),
    (
        "Marmoris spisebord, keramik 1200x100 Pandora/Hvid",
        "Marmoris spisebord, keramik | 200x100 Pandora/Hvid",
        True,
    ),
    (
        "Stanford LUX U-sovesofa, højrevendt Iopbevaring",
        "Stanford LUX U-sovesofa, højrevendt | opbevaring",
        True,
    ),
    ("Undra tæppe, 250x350 Beige", "Undra tæppe, 250×350 Beige", True),
    # Near misses the webshop's own search suggests - these must NOT match
    ("Bali chaiselong sofa, højrevendt Hygge Beige", "Cali chaiselong sofa, højrevendt Hygge Beige", False),
    ("Siesta tæppe, 140x200 Lyseblå/Mørkeblå", "Siesta tæppe, 200x300 Lyseblå/Mørkeblå", False),
    ("Ground TV-stander Natur egetræ", "Frame TV-stander Natur egetræ", False),
    ("Plush spisebordsstol, Amiya Bouclé Brun", "Plush spisebordsstol, Amiya Bouclé Beige", False),
    # The Ø read as something else, or lost
    ("Roots sofabord, 080", "Roots sofabord, Ø80", True),
    ("Naxos spisebord, hvid marmor |130", "Naxos spisebord, hvid marmor | Ø130", True),
    ("Naxos spisebord, 6130", "Naxos spisebord, Ø130", True),
    ("Roots sofabord, 180", "Roots sofabord, Ø80", False),
    ("Roots sofabord, Ø80", "Roots sofabord, Ø90", False),
    ("Roots spisebord, Ø130", "Roots spisebord, 130x80", False),
    # æ, ø and å read as plain letters, and words split differently
    ("Relate spisebordsstol, egetrae | stof", "Relate spisebordsstol, egetræ | stof", True),
    ("Roots sofabord, Roget egetræ", "Roots sofabord, Røget egetræ", True),
    ("Balo spisebord | butterflyudtræk", "Balo spisebord | butterfly udtræk", True),
    ("Balo spisebord | butterfly udtræk", "Balo spisebord | butterflyudtræk", True),
    # The German shop's labels
    ("Plush Esszimmerstuhl, Amiya Bouclé Braun", "Plush spisebordsstol, Amiya Bouclé Brun", True),
    ("Pax 3-Sitzer-Schlafsofa Aragon Grau/Beige", "Pax 3 personers sovesofa Aragon Grå/Beige", True),
    ("Sway Esszimmerstuhl Dunkelgreige", "Sway spisebordsstol Mørk Greige", True),
    ("Lissabon 2-Sitzer-Sofa Dunkelbraun", "Lissabon 2 personers sofa Mørkebrun", True),
    ("Balo Counterstuhl, Eiche | Stoff", "Balo counterstol, egetræ | Stof", True),
    ("Sway Esszimmerstuhl Dunkelgreige", "Sway spisebordsstol Greige", False),
    ("Sway Esszimmerstuhl Dunkelgrau", "Sway spisebordsstol Lys Grå", False),
    ("Sevilla Chaiselongue-Sofa, rechts", "Sevilla chaiselong sofa, venstrevendt", False),
    ("Pax 3-Sitzer-Schlafsofa", "Pax 2 personers sovesofa", False),
    ("Plush Esszimmerstuhl Braun", "Plush barstol Brun", False),
]


@pytest.mark.parametrize(("label", "shop", "same"), MATCH_CASES)
def test_name_matching(label, shop, same):
    assert (token_coverage(name_tokens(label), name_tokens(shop)) == 1.0) == same


def test_words_for_a_number():
    """A renamed product's old name counts when the number has found it - but
    not when it tells another variant of it apart."""
    renamed = words_for_number("Roots sofabord Espresso egetræ", ["Roots sofabord Natur egetræ"])
    assert "røget" in renamed and "natur" not in renamed
    both = words_for_number("Roots sofabord Espresso egetræ", ["Roots sofabord Røget egetræ"])
    assert "røget" not in both


def test_the_shop_is_searched_in_danish():
    tokens = name_tokens("Pax 3-Sitzer-Schlafsofa Aragon Dunkelbraun")
    assert danish_search_text(tokens) == "pax 3 personers sovesofa aragon mørk brun"
    assert danish_search_text(["nord", "spisebordsstol"]) == "nord spisebordsstol"


@pytest.mark.parametrize(
    ("header", "number", "name"),
    [
        ("101337 Naxos spisebord ∅130", "101337", "Naxos spisebord Ø130"),
        ("103226 - Naxos Esstisch /0130", "103226", "Naxos Esstisch /Ø130"),
        ("105000 Vega sofabord 90x90", "105000", "Vega sofabord 90x90"),
    ],
)
def test_number_and_name(header, number, name):
    assert number_and_name(header) == (number, name)


def test_every_design_shows_its_own_fields():
    """Each design's layout (what the app draws next to the photo) has all the
    fields the design prints, and no others."""
    from label_miner.designs import DESIGNS, PLAIN_LAYOUT

    for design in DESIGNS:
        assert sorted(design.layout.fields()) == sorted(design.fields), design.name
    assert set(PLAIN_LAYOUT.fields()) == {"mk_varenummer", "varenavn", "mk_ordrenr", "stand"}
