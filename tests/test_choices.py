"""Remembered choices: the product the user picked for a label, offered first next time."""

from conftest import FIXTURES
from harness import CachedOcrEngine, CachedSession
from label_miner.choices import (
    choice_key,
    choices_path,
    load_choices,
    remember_choice,
    remembered_choice,
    save_choices,
)
from label_miner.pipeline import LabelReader
from label_miner.records import Candidate
from label_miner.shop import Shop

NORD_URL = "https://moebelkompagniet.dk/products/nord-spisebordsstol"
NORD_BEIGE = Candidate(
    "Nord spisebordsstol Beige", id=54932797686137, url=f"{NORD_URL}?variant=54932797686137"
)
NORD_TAUPE = Candidate(
    "Nord spisebordsstol Taupe", id=54932797653369, url=f"{NORD_URL}?variant=54932797653369"
)


def test_key_is_the_label_as_read():
    # Case, spacing and punctuation don't matter; the supplier prefix does
    assert choice_key("ay 0000108453", "Cholet sengebord, væghængt | vild eg") == choice_key(
        "AY  0000108453", "cholet sengebord væghængt vild eg"
    )
    assert choice_key("AY 0000108453", "Cholet") != choice_key("0000108453", "Cholet")
    assert choice_key("103284", "Nord spisebordsstol") != choice_key("103284", "Nord")
    # A number or a name alone says too little
    assert choice_key("", "Nord spisebordsstol") is None
    assert choice_key("103284", "") is None


def test_same_product_counts_up_another_replaces_it():
    choices = {}
    assert remember_choice(choices, "103284", "Nord spisebordsstol", NORD_BEIGE)
    remember_choice(choices, "103284", "Nord spisebordsstol", NORD_BEIGE)
    assert remembered_choice(choices, "103284", "Nord spisebordsstol")["count"] == 2
    # A different pick - e.g. the first one was a mistake - starts over
    remember_choice(choices, "103284", "Nord spisebordsstol", NORD_TAUPE)
    choice = remembered_choice(choices, "103284", "Nord spisebordsstol")
    assert (choice["variant_id"], choice["count"]) == (NORD_TAUPE.id, 1)
    assert not remember_choice(choices, "", "Nord spisebordsstol", NORD_BEIGE)


def test_saved_and_loaded(tmp_path):
    choices = {}
    remember_choice(choices, "103284", "Nord spisebordsstol", NORD_BEIGE)
    save_choices(choices)
    assert choices_path().exists()
    assert load_choices() == choices
    damaged = tmp_path / "choices.json"
    for content in ("{not json", "[]", '{"choices": {"x": {"url": 3}}}'):
        damaged.write_text(content, encoding="utf-8")
        assert load_choices(damaged) == {}


def test_a_choice_missing_a_part_is_dropped(tmp_path):
    """A hand-edited file may lack a choice's name or count: that choice is
    left out, and the labels it was for are read as if it weren't there."""
    choices = {}
    remember_choice(choices, "103284", "Nord spisebordsstol", NORD_BEIGE)
    remember_choice(choices, "106258", "Manhattan chaiselong sofa", NORD_TAUPE)
    (good_key, good), (bad_key, bad) = choices.items()
    path = tmp_path / "choices.json"
    for broken in ({k: v for k, v in bad.items() if k != "name"}, {**bad, "count": "2"}):
        save_choices({good_key: good, bad_key: broken}, path)
        loaded = load_choices(path)
        assert loaded == {good_key: good}
        remember_choice(loaded, "106258", "Manhattan chaiselong sofa", NORD_TAUPE)
        assert loaded[bad_key]["count"] == 1


def session():
    return CachedSession(FIXTURES / "shop")


def suggested(choices):
    """What the shop suggests for the Nord label with these choices, and no
    suggestions of its own."""
    return Shop(session()).with_remembered_choice(choices, "103284", "Nord spisebordsstol", [])


def choice_for(candidate):
    choices = {}
    remember_choice(choices, "103284", "Nord spisebordsstol", candidate)
    return choices


def test_remembered_product_with_todays_price():
    (candidate,) = suggested(choice_for(NORD_BEIGE))
    assert candidate.id == NORD_BEIGE.id and candidate.price == "899 kr"
    assert candidate.chosen_before == 1 and candidate.found_by == "valgt før"


def test_remembered_product_the_shop_changed_is_dropped():
    choices = choice_for(NORD_BEIGE)
    (key,) = choices
    renamed = {**choices[key], "name": "Nord spisebordsstol Sort"}
    assert suggested({key: renamed}) == []
    gone = {**choices[key], "variant_id": 123}
    assert suggested({key: gone}) == []
    unknown_product = {**choices[key], "url": "https://moebelkompagniet.dk/products/not-on-the-shop"}
    assert suggested({key: unknown_product}) == []


def run(name, choices):
    reader = LabelReader(CachedOcrEngine(FIXTURES / "ocr"), Shop(session()))
    return reader.read(FIXTURES / "photos" / name, choices=choices)


def test_a_label_in_review_gets_its_remembered_product_first():
    """A label whose number and name don't match: the product picked last
    time comes first - and the label still goes to review."""
    label_name = "Manhattan chaiselong sofa, venstrevendt Sneak Grå/Beige"
    picked = run("24-9/IMG_0302.HEIC", {}).candidates[1]
    assert picked.name.startswith("Vetro")
    choices = {}
    remember_choice(choices, "106258", label_name, picked)
    record = run("24-9/IMG_0302.HEIC", choices)
    candidates = record.candidates
    assert [w.category for w in record.warnings] == ["conflict"]
    assert candidates[0].id == picked.id and candidates[0].chosen_before == 1
    assert [c.id for c in candidates].count(picked.id) == 1
    assert record.price == "" and record.url == ""  # nothing filled in or approved


def test_an_approved_label_ignores_remembered_choices():
    choices = {}
    remember_choice(choices, "106854", "Oris sofabord, marmor emperador | Ø82", NORD_BEIGE)
    record = run("4-11/IMG_0978.JPG", choices)
    assert record.warnings == [] and record.candidates == []
    assert "/products/oris-sofabord-marmor-emperador-o82" in record.url


def test_without_shop_lookup_the_shop_is_never_asked(pipeline_results):
    """With "Slå varer op på hjemmesiden automatisk" off, the label is read
    as always, with no price, link or suggestions, and no shop warnings."""

    class NoShop:
        def post(self, *args, **kwargs):
            raise AssertionError("the webshop was asked")

    for name, looked_up in pipeline_results.items():
        reader = LabelReader(CachedOcrEngine(FIXTURES / "ocr"), Shop(NoShop()))
        record = reader.read(FIXTURES / "photos" / name, shop_lookup=False)
        assert record.label.mk_varenummer == looked_up.label.mk_varenummer
        assert record.url == "" and record.candidates == []
        shop_warnings = ("conflict", "by_name", "by_number", "variant", "not_found", "shop")
        assert not [w.category for w in record.warnings if w.category in shop_warnings]
