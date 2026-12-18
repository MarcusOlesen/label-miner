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
    edit.searched(ShopResult("Roma sofa | Beige", "8.999 kr", url="u"), [])
    if "mk_varenummer" in label:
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


def test_a_failed_search_changes_nothing():
    edit = LabelEdit(a_record(SOFA))
    edit.pick(0)
    before = dict(edit.fields)
    edit.searched(ShopResult(failed=True), [Warning("shop", "Hjemmesiden svarer ikke")])
    assert (edit.fields, edit.selected, edit.candidates) == (before, 0, [SOFA])
    assert (edit.answer.message, edit.answer.ok) == ("Hjemmesiden svarer ikke", False)


def test_a_search_keeps_a_typed_price_but_not_the_last_products():
    nothing = (ShopResult(), [Warning("not_found", "Findes ikke", ("varenavn",))])
    edit = LabelEdit(a_record(SOFA))
    edit.pick(0)
    edit.searched(*nothing)
    assert edit.fields["price"] == ""

    edit = LabelEdit(a_record(SOFA))
    edit.update({"price": "500 kr"})
    edit.searched(*nothing)
    assert edit.fields["price"] == "500 kr"


def test_a_search_never_approves():
    record = a_record(SOFA)
    edit = LabelEdit(record)
    edit.searched(ShopResult("Roma sofa | Beige", "8.999 kr", url="u"), [])
    assert edit.answer.ok
    assert record.warnings and not record.url
    edit.apply()
    assert record.url == "u"


def test_pasted_line_breaks_are_removed():
    edit = LabelEdit(a_record())
    edit.update({"varenavn": " Roma\n sofa\tBeige "})
    assert edit.fields["varenavn"] == "Roma sofa Beige"
