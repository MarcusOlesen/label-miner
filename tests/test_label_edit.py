"""What has to be in order before a label is approved, and what picking and
searching for a product does to it (label_miner.label_edit)."""

from pathlib import Path

import pytest

from label_miner.label_edit import LabelEdit
from label_miner.records import Candidate, Label, Record, ShopResult, Warning

VARIANT = Warning("variant", "Flere varianter", ("varenavn",))
SOFA = Candidate("Roma sofa | Beige", "8.999 kr", "12.999 kr", id=1, url="https://shop/roma?variant=1")
CHAIR = Candidate("Roma stol | Sort", "999 kr", id=2, url="https://shop/stol?variant=2")


def a_record(*candidates, warnings=(VARIANT,), **label) -> Record:
    fields = {"mk_varenummer": "101388", "varenavn": "Roma sofa", "mk_ordrenr": "148603", "stand": "B"}
    return Record(
        Path("a.jpg"),
        label=Label(**{**fields, **label}),
        warnings=list(warnings),
        candidates=list(candidates),
    )


def codes(edit):
    return [check.code for check in edit.checks()]


def test_nothing_is_written_before_it_is_approved():
    record = a_record(SOFA)
    edit = LabelEdit(record)
    edit.update({"stand": "a", "mk_ordrenr": "1"})
    edit.pick(0)
    assert (record.label.stand, record.label.mk_ordrenr, record.price, record.url) == ("B", "148603", "", "")
    assert record.warnings
    edit.apply()
    assert (record.label.stand, record.label.varenavn, record.price) == (
        "A",
        "Roma sofa | Beige",
        "8.999 kr (12.999 kr)",
    )
    assert record.url == SOFA.url
    assert not record.warnings


def test_no_product_picked_is_asked_about():
    edit = LabelEdit(a_record(SOFA, CHAIR))
    assert edit.selected is None
    assert codes(edit) == ["no_product"]
    edit.update({"price": "500 kr"})
    assert codes(edit) == []


def test_picking_again_undoes_it():
    edit = LabelEdit(a_record(SOFA, CHAIR))
    before = dict(edit.fields)
    edit.pick(0)
    edit.pick(1)  # another one: still undone to the label's own words
    edit.pick(1)
    assert edit.fields == before
    assert edit.selected is None


def test_a_likely_product_is_picked_but_not_approved():
    likely = Candidate("Roma sofa | Beige", "8.999 kr", id=1, url="u", likely=True)
    record = a_record(likely)
    edit = LabelEdit(record)
    assert edit.selected == 0
    assert not edit.changed  # the program did that, not the user
    assert record.warnings


@pytest.mark.parametrize("stand, asked", [("", True), ("AP", True), ("b", False), ("C", False)])
def test_stand(stand, asked):
    assert ("stand" in codes(LabelEdit(a_record(stand=stand)))) == asked


@pytest.mark.parametrize(
    "antal, wrong", [("", False), ("2", False), ("0", True), ("2 stk", True), ("²", True)]
)
def test_antal_must_be_a_number_when_it_counts(antal, wrong):
    record = a_record(antal=antal)
    assert [c.blocking for c in LabelEdit(record, antal_counts=True).checks()] == ([True] if wrong else [])
    assert not LabelEdit(record, antal_counts=False).checks()


def test_a_field_that_could_not_be_read_is_asked_about():
    missing = Warning("missing", "Kunne ikke læse MK-ordrenummeret", ("mk_ordrenr",))
    edit = LabelEdit(a_record(warnings=[missing], mk_ordrenr=""))
    assert codes(edit) == ["empty_mk_ordrenr"]
    edit.update({"mk_ordrenr": "148603"})
    assert codes(edit) == []


@pytest.mark.parametrize("label", [{"mk_varenummer": "101338_1/2"}, {"varenavn": "1/2 Vega bord"}])
def test_a_part_never_gets_a_price(label):
    """Also when the part is only in the name, which the shop's name replaces."""
    record = a_record(SOFA, **label)
    edit = LabelEdit(record)
    edit.pick(0)
    assert edit.fields["price"] == "OBS: delvis vare (1/2)"


def test_a_mistyped_number_is_corrected_and_remembered_under_the_labels_own():
    right = Candidate("Roma sofa | Beige", "8.999 kr", id=1, url="u", right_number="101399")
    edit = LabelEdit(a_record(right, mk_varenummer="101388_1/2"))
    edit.pick(0)
    assert edit.fields["mk_varenummer"] == "101399_1/2"
    assert edit.apply() == ("101388_1/2", "Roma sofa", right)

    edit = LabelEdit(a_record(right))
    edit.pick(0)
    edit.update({"mk_varenummer": "222222"})  # the user knows better
    edit.pick(0)
    assert edit.fields["mk_varenummer"] == "222222"


@pytest.mark.parametrize(
    "answer",
    [
        (ShopResult(failed=True), [Warning("shop", "Hjemmesiden svarer ikke")]),
        (ShopResult(), [Warning("not_found", "Findes ikke", ("price",))]),
    ],
)
def test_a_search_without_an_answer_changes_nothing(answer):
    edit = LabelEdit(a_record(SOFA))
    edit.pick(0)
    before, question = dict(edit.fields), edit.question
    edit.searched("101388", "Roma sofa", *answer)
    assert (edit.fields, edit.selected, edit.candidates, edit.question) == (before, 0, [SOFA], question)
    assert edit.answer.message and not edit.answer.ok


def test_a_search_only_offers_products():
    edit = LabelEdit(a_record(SOFA))
    before = dict(edit.fields)
    edit.pick(0)
    edit.searched("", "stol", ShopResult(candidates=[CHAIR]), [Warning("by_name", "Via navnet")])
    assert (edit.fields, edit.selected, edit.candidates) == (before, None, [CHAIR])
    assert codes(edit) == ["no_product"]


def test_a_certain_answer_is_picked_but_not_approved():
    record = a_record(CHAIR)
    edit = LabelEdit(record)
    edit.searched("101388", "Roma sofa", ShopResult("Roma sofa | Beige", match=SOFA), [])
    assert edit.answer.ok and edit.question is None
    assert (edit.selected, edit.fields["price"]) == (0, "8.999 kr (12.999 kr)")
    assert record.warnings and not record.url
    edit.apply()
    assert record.url == SOFA.url


def test_a_number_alone_is_not_certain():
    by_number = [Warning("by_number", "Udfyldt ud fra nummeret", ("varenavn",))]
    edit = LabelEdit(a_record())
    edit.searched("101388", "", ShopResult("Roma sofa | Beige", match=SOFA), by_number)
    assert (edit.selected, edit.candidates) == (None, [SOFA])


def test_a_correction_is_only_for_the_number_searched_for():
    right = Candidate("Roma sofa | Beige", "8.999 kr", id=1, url="u", right_number="101399")
    edit = LabelEdit(a_record())
    edit.searched("101398", "Roma sofa", ShopResult(candidates=[right]), [])
    edit.pick(0)
    assert edit.fields["mk_varenummer"] == "101388"


def test_the_products_page():
    record = a_record(SOFA, CHAIR)
    record.url = "https://shop/read"
    edit = LabelEdit(record)
    assert edit.product_url == "https://shop/read"
    edit.pick(1)
    assert edit.product_url == CHAIR.url
    edit.pick(1)
    edit.update({"mk_varenummer": "999999"})  # another product than the one read
    assert edit.product_url == ""


def test_it_searches_for_the_labels_own_words():
    edit = LabelEdit(a_record(SOFA))
    edit.pick(0)
    assert edit.own_words == ("101388", "Roma sofa")
    edit.update({"varenavn": "Roma puf"})  # typed after it was picked
    assert edit.own_words == ("101388", "Roma puf")


def test_the_price_of_a_corrected_number_is_asked_about():
    """The product was found for the number as it was read; when the user
    corrects that, its price and link are another product's."""
    record = a_record(warnings=[Warning("missing", "Kunne ikke læse standen", ("stand",))])
    record.price, record.url = "8.999 kr", SOFA.url
    edit = LabelEdit(record)
    assert codes(edit) == []
    edit.update({"mk_varenummer": "101389"})
    assert codes(edit) == ["old_price"]
    edit.update({"price": "5.000 kr"})
    assert codes(edit) == []
    edit.apply()
    assert record.url == ""


def test_pasted_line_breaks_are_removed():
    edit = LabelEdit(a_record())
    edit.update({"varenavn": " Roma\n sofa\tBeige "})
    assert edit.fields["varenavn"] == "Roma sofa Beige"


LIKELY = Candidate("Roma sofa | Beige", "8.999 kr", id=1, sku="101399", url="u", likely=True)


@pytest.mark.parametrize("picked_by_the_user", [True, False])
def test_a_picked_product_is_asked_about_when_the_number_is_corrected(picked_by_the_user):
    """Its name, price and link would go out under another item's number, and
    be suggested for that number next time."""
    edit = LabelEdit(a_record(CHAIR if picked_by_the_user else LIKELY))
    if picked_by_the_user:
        edit.pick(0)
    assert edit.selected == 0 and codes(edit) == []
    edit.update({"mk_varenummer": "222222"})
    assert codes(edit) == ["other_number"]
    assert not edit.checks()[0].blocking  # a supplier's own number is never the shop's
    edit.update({"mk_varenummer": "101388"})
    assert codes(edit) == []


def test_correcting_the_number_to_the_picked_products_own_is_fine():
    edit = LabelEdit(a_record(LIKELY, mk_varenummer="101389"))
    edit.update({"mk_varenummer": "101399_1/2"})
    assert codes(edit) == []


def test_picking_for_the_corrected_number_is_fine():
    edit = LabelEdit(a_record(SOFA, CHAIR))
    edit.pick(0)
    edit.update({"mk_varenummer": "222222"})
    edit.pick(1)
    assert codes(edit) == []


def test_a_product_searched_for_under_another_number_is_asked_about():
    """A certain answer is picked by itself, also when the number searched
    for isn't the label's."""
    edit = LabelEdit(a_record())
    edit.searched("222222", "Roma sofa", ShopResult("Roma sofa | Beige", match=SOFA), [])
    assert edit.selected == 0 and edit.fields["mk_varenummer"] == "101388"
    assert codes(edit) == ["other_number"]
    edit.update({"mk_varenummer": "222222"})
    assert codes(edit) == []


@pytest.mark.parametrize("key", ["mk_varenummer", "varenavn", "mk_ordrenr"])
def test_an_emptied_field_is_asked_about(key):
    """Also when the question was about something else, or there was none."""
    for warnings in ((), (VARIANT,)):
        edit = LabelEdit(a_record(warnings=warnings))
        edit.update({key: " "})
        assert codes(edit) == [f"empty_{key}"]


def test_a_price_typed_without_picking_a_product_is_not_remembered():
    edit = LabelEdit(a_record(SOFA))
    edit.update({"price": "500 kr"})
    assert edit.apply() is None
