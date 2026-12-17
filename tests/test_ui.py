"""The review window, driven like a user would. Needs a display; OCR and
webshop answers are replayed from the fixtures.

Run only these with ``pytest -m gui``; skip them with ``pytest -m "not gui"``.
"""

import copy
import sys
import threading
import tkinter as tk
from dataclasses import replace

import pytest

from conftest import FIXTURES
from harness import CachedSession, CachedSessionWithoutSkus
from label_miner.pipeline import look_up_again
from label_miner.records import ShopResult

pytestmark = pytest.mark.gui


@pytest.fixture(scope="module")
def root():
    """One Tk root for the module: creating many Tk interpreters in a row is
    unreliable on Windows."""
    try:
        root = tk.Tk()
    except tk.TclError as error:  # no display
        pytest.skip(f"no display: {error}")
    root.withdraw()
    yield root
    root.destroy()


class FakeApp:
    """The parts of the main window a ReviewWindow talks to."""

    def __init__(self, root):
        self.root = root
        self.http_session = CachedSession(FIXTURES / "shop")
        self.thumbnail_cache = {}
        self.price_cache = {}
        self.price_cache_lock = threading.Lock()
        self.review_completed, self.review_total = 0, 20
        self.open_standalone_windows = {}
        self.exported = False
        self.finished, self.retried = [], []
        self.choices, self.remembered = {}, []
        self.settings = {"stk_from_antal": True}

    @property
    def active_choices(self):
        return self.choices

    def review_finished(self, record, updated):
        self.finished.append((record.path.name, updated is not None))

    def retry_review(self, record, working_image, standalone=False):
        self.retried.append(record.path.name)

    def upsert_result_row(self, *args):
        pass

    def remember_choice(self, mk_varenummer, varenavn, candidate):
        self.remembered.append((mk_varenummer, varenavn, candidate.id))


@pytest.fixture
def review(root, pipeline_results):
    from label_miner.ui.review_window import ReviewWindow

    def record(name):
        """A fresh copy of the photo's record, waiting for review."""
        return replace(copy.deepcopy(pipeline_results[name]), review_pending=True)

    app = FakeApp(root)
    window = ReviewWindow(app, record("24-9/IMG_0302.HEIC"))
    root.update()
    yield window, app, record
    window.window.destroy()


def in_review(rec):
    """The record with a word on its label that the shop doesn't have, so it
    waits for review with its number's variants as suggestions."""
    rec.label.varenavn += " Stoffbezug"
    return look_up_again(rec, CachedSession(FIXTURES / "shop"), {}, threading.Lock())


def test_the_product_with_the_labels_whole_name_is_selected_already(review, dialogs):
    """The label's number is mistyped (106258 is another product): the
    right product and number are filled in, and nothing is saved yet."""
    window, app, record = review
    rec = window.record
    before = copy.deepcopy(rec)
    assert window.selected_candidate is window.candidates[0]
    assert window.entries["varenavn"].get().startswith("Manhattan")
    assert window.entries["price"].get() == "17.999 kr (24.999 kr)"
    assert window.entries["mk_varenummer"].get() == "101362"
    assert rec == before and not window.fields_changed()


def test_the_number_follows_the_picked_product(review, dialogs):
    window, app, record = review
    number = window.entries["mk_varenummer"]
    window.select_candidate(1)  # the product the label's number belongs to
    assert window.entries["varenavn"].get().startswith("Vetro") and number.get() == "106258"
    window.select_candidate(0)
    assert number.get() == "101362"
    window.select_candidate(0)  # undone
    assert number.get() == "106258" and window.entries["varenavn"].get().startswith("Manhattan")
    number.delete(0, tk.END)
    number.insert(0, "123456")
    window.select_candidate(0)  # a number the user typed counts as the label's
    assert number.get() == "101362"
    window.select_candidate(0)
    assert number.get() == "123456"


def test_a_corrected_number_keeps_its_part(review, dialogs):
    window, app, record = review
    rec = record("24-9/IMG_0302.HEIC")
    rec.label.mk_varenummer, rec.label.part = "106258_1/2", "1/2"
    window.load_record(rec)
    assert window.entries["mk_varenummer"].get() == "101362_1/2"
    assert window.entries["price"].get() == "OBS: delvis vare (1/2)"


def test_picking_a_suggestion_only_fills_the_fields(review, dialogs):
    window, app, record = review
    rec = window.record
    before = copy.deepcopy(rec)
    window.select_candidate(1)
    assert window.entries["varenavn"].get().startswith("Vetro")
    assert window.entries["price"].get().startswith(window.candidates[1].price)
    assert rec == before  # nothing saved yet


def test_skipping_with_edits_asks_and_can_discard(review, dialogs):
    window, app, _ = review
    asked, answers = dialogs
    rec = window.record
    before = copy.deepcopy(rec)
    window.select_candidate(1)
    answers["askyesnocancel"] = None  # "Annuller"
    window.skip()
    assert asked[-1] == "Gem ændringerne?" and window.record is rec
    answers["askyesnocancel"] = False  # "Nej": discard
    window.skip()
    assert app.finished[-1] == ("IMG_0302.HEIC", False)
    assert rec == before


def test_approving_saves_the_picked_product(review, dialogs):
    window, app, record = review
    window.load_record(record("24-9/IMG_0302.HEIC"))
    rec = window.record
    window.confirm()
    assert rec.label.varenavn.startswith("Manhattan")
    assert rec.label.mk_varenummer == "101362"
    assert "manhattan" in rec.url
    # Under what is printed: the next label with the same mistake
    (remembered,) = app.remembered
    assert remembered[:2] == ("106258", "Manhattan chaiselong sofa, venstrevendt Sneak Grå/Beige")
    assert rec.warnings == [] and rec.candidates == []


def test_unpicking_restores_the_label(review, dialogs):
    window, app, record = review
    window.load_record(in_review(record("24-9/IMG_0292.HEIC")))
    before = window.read_fields()
    window.select_candidate(1)
    window.select_candidate(1)
    assert window.read_fields() == before and not window.fields_changed()


def test_unusual_stand_asks_before_approving(review, dialogs):
    window, app, record = review
    asked, answers = dialogs
    window.load_record(record("15-9/IMG_9176.HEIC"))
    rec = window.record
    answers["askyesno"] = False
    window.confirm()
    assert asked[-1] == "Tjek STAND" and window.record is rec
    window.entries["stand"].delete(0, tk.END)
    window.entries["stand"].insert(0, "a")
    window.confirm()
    assert rec.label.stand == "A"


def test_part_of_item_never_gets_a_price(review, dialogs):
    window, app, record = review
    rec = record("24-9/IMG_0302.HEIC")
    rec.label.part = "1/2"
    window.load_record(rec)
    window.select_candidate(1)
    assert window.entries["price"].get() == "OBS: delvis vare (1/2)"


def test_zoom_and_upright_display(review, dialogs):
    window, app, record = review
    window.load_record(record("24-9/IMG_0302.HEIC"))
    full = window.photo.original_image.size
    assert window.photo.zoomed and window.photo.display_base().size < full
    assert window.photo.edited_image().size == full  # re-reading uses the whole photo
    window.photo.toggle_zoom()
    assert window.photo.display_base().size == full
    window.load_record(record("24-9/IMG_0285.HEIC"))  # photographed sideways
    width, height = window.photo.original_image.size
    assert width < height


def test_closing_keeps_the_item_and_its_edits(review, dialogs):
    window, app, record = review
    window.load_record(record("24-9/IMG_0302.HEIC"))
    rec = window.record
    window.entries["mk_ordrenr"].insert(tk.END, "7")
    window.close_window()
    window.show()
    assert window.record is rec and window.entries["mk_ordrenr"].get() == "1490227"


class InlineThread:
    """Runs a "background" job right away, on the test's thread: Tk can only
    be called from the thread that runs it."""

    def __init__(self, target, args=(), daemon=None):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


def run_refresh(window, monkeypatch):
    """Press "Søg på hjemmesiden igen" and let the lookup finish."""
    from label_miner.ui import review_window

    monkeypatch.setattr(review_window.threading, "Thread", InlineThread)
    window._refresh_price()
    window.window.update()
    assert not window.price_refresh_in_progress


def test_typed_number_fills_in_the_fields(review, dialogs, monkeypatch):
    """New labels can arrive with no number or name read: typing the
    number and searching fills in name and price - for the user to approve."""
    window, app, record = review
    window.load_record(record("4-11/IMG_0978.JPG"))
    for key in ("mk_varenummer", "varenavn", "price"):
        window.entries[key].delete(0, tk.END)
    window.entries["mk_varenummer"].insert(0, "106854")
    run_refresh(window, monkeypatch)
    assert window.entries["varenavn"].get() == "Oris sofabord, marmor emperador | Ø82"
    assert window.entries["price"].get() == "2.699 kr"
    assert window.question_title.cget("text") == "Er det den rigtige vare?"
    rec = window.record
    window.confirm()  # the found product's link is saved with the fields
    assert rec.label.mk_varenummer == "106854"
    assert "/products/oris-sofabord-marmor-emperador-o82" in rec.url


def test_searching_only_fills_the_fields(review, dialogs, monkeypatch):
    """Like picking a card: a search for a corrected number must not leave
    the new product's name and price in the record next to the old number
    when the label is then skipped."""
    window, app, record = review
    asked, answers = dialogs
    window.load_record(record("24-9/IMG_0302.HEIC"))
    rec = window.record
    before = copy.deepcopy(rec)
    for key in ("mk_varenummer", "varenavn"):
        window.entries[key].delete(0, tk.END)
    window.entries["mk_varenummer"].insert(0, "106854")
    run_refresh(window, monkeypatch)
    assert window.entries["varenavn"].get() == "Oris sofabord, marmor emperador | Ø82"
    assert rec == before
    answers["askyesnocancel"] = False  # "Nej": discard
    window.skip()
    assert asked[-1] == "Gem ændringerne?"
    assert rec == before


def test_searching_keeps_what_was_typed(review, dialogs, monkeypatch):
    """A search without a certain product leaves the typed name and a typed
    price alone."""
    from label_miner.ui import review_window

    window, app, record = review
    window.load_record(record("24-9/IMG_0302.HEIC"))
    cards = list(window.candidates)[:2]
    assert len(cards) == 2

    def uncertain(*args):
        return ShopResult(candidates=cards), [("variant", "Navnet passer ikke præcist med hjemmesiden")]

    monkeypatch.setattr(review_window, "look_up_product", uncertain)
    for key in ("varenavn", "price"):
        window.entries[key].delete(0, tk.END)
    window.entries["varenavn"].insert(0, "Nord stol")
    window.entries["price"].insert(0, "500 kr")
    run_refresh(window, monkeypatch)
    assert len(window.candidates) == 2
    assert window.entries["varenavn"].get() == "Nord stol"
    assert window.entries["price"].get() == "500 kr"
    window.select_candidate(0)
    window.select_candidate(0)  # picked, then undone: back to what was typed
    assert window.entries["varenavn"].get() == "Nord stol"
    assert window.entries["price"].get() == "500 kr"


def test_a_failed_search_changes_nothing(review, dialogs, monkeypatch):
    window, app, record = review

    class NoInternet:
        def post(self, *args, **kwargs):
            raise ConnectionError("no internet")

    window.load_record(record("24-9/IMG_0302.HEIC"))
    fields, cards = window.read_fields(), list(window.candidates)
    assert cards
    app.http_session = NoInternet()
    window.entries["mk_varenummer"].insert(tk.END, "9")
    run_refresh(window, monkeypatch)
    assert "no internet" in window.price_refresh_status.cget("text")
    assert window.read_fields() == {**fields, "mk_varenummer": fields["mk_varenummer"] + "9"}
    assert window.candidates == cards
    assert window.price_refresh_button.cget("text") == window.SEARCH_BUTTON_TEXT


def test_searching_again_always_asks_the_shop(review, dialogs, monkeypatch):
    """The shop isn't asked for a minute after a failure - but pressing the
    button is the user asking, so it is never answered with the old failure."""
    window, app, record = review
    working = app.http_session

    class NoInternet:
        def post(self, *args, **kwargs):
            raise ConnectionError("no internet")

    window.load_record(record("4-11/IMG_0978.JPG"))
    for key in ("mk_varenummer", "varenavn"):
        window.entries[key].delete(0, tk.END)
    window.entries["mk_varenummer"].insert(0, "103284")
    app.http_session = NoInternet()
    run_refresh(window, monkeypatch)
    assert "no internet" in window.price_refresh_status.cget("text")
    app.http_session = working  # the connection is back at once
    run_refresh(window, monkeypatch)
    assert window.entries["varenavn"].get() == "Nord spisebordsstol Taupe"


def test_typed_number_fills_in_its_exact_variant(review, dialogs, monkeypatch):
    """The number is the SKU of one variant, so the colour is filled in too."""
    window, app, record = review
    window.load_record(record("4-11/IMG_0978.JPG"))
    for key in ("mk_varenummer", "varenavn"):
        window.entries[key].delete(0, tk.END)
    window.entries["mk_varenummer"].insert(0, "103284")
    run_refresh(window, monkeypatch)
    assert window.entries["varenavn"].get() == "Nord spisebordsstol Taupe"
    assert window.entries["price"].get() == "899 kr (1.399 kr)"


def test_a_number_the_shop_doesnt_have_offers_cards_by_name(review, dialogs, monkeypatch):
    """A number that is no variant's SKU: the name finds the product, and
    each colour is a card to pick from."""
    window, app, record = review
    app.http_session = CachedSessionWithoutSkus(FIXTURES / "shop")
    window.load_record(record("4-11/IMG_0978.JPG"))
    for key in ("mk_varenummer", "varenavn"):
        window.entries[key].delete(0, tk.END)
    window.entries["mk_varenummer"].insert(0, "103284")
    window.entries["varenavn"].insert(0, "Nord spisebordsstol")
    run_refresh(window, monkeypatch)
    assert sorted(candidate.name for candidate in window.candidates) == [
        "Nord spisebordsstol Beige",
        "Nord spisebordsstol Taupe",
    ]
    window.select_candidate(0)
    assert window.entries["varenavn"].get() == window.candidates[0].name
    assert window.entries["price"].get() == "899 kr (1.399 kr)"


def test_approving_a_picked_product_remembers_it_under_the_label(review, dialogs):
    window, app, record = review
    window.load_record(in_review(record("24-9/IMG_0292.HEIC")))
    dark_beige = next(i for i, c in enumerate(window.candidates) if c.name.endswith("Mørk Beige"))
    window.select_candidate(dark_beige)
    window.confirm()
    # Under the label's own name - not the shop's, which replaced it in the field
    name = "Lissabon 2 personers sofa Rebel Mørk Beige Stoffbezug"
    assert app.remembered == [("100718", name, 48466917294417)]


def test_typed_price_without_a_pick_is_not_remembered(review, dialogs):
    window, app, record = review
    window.load_record(record("4-11/IMG_0974.JPG"))
    window.entries["price"].insert(0, "899 kr")
    window.confirm()
    assert app.remembered == []


def test_remembered_product_is_selected_already(review, dialogs):
    window, app, record = review
    rec = in_review(record("24-9/IMG_0292.HEIC"))
    name = rec.label.varenavn
    remembered = replace(rec.candidates[1], found_by="valgt før", chosen_before=2)
    rec.candidates = [remembered, rec.candidates[0]]
    price = f"{remembered.price} ({remembered.compare_price})"
    window.load_record(rec)
    assert window.selected_candidate is window.candidates[0]
    assert window.entries["varenavn"].get() == remembered.name
    assert window.entries["price"].get() == price
    assert not window.fields_changed()  # the pre-selection is not the user's edit
    asked, _ = dialogs
    window.skip()  # nothing to ask, nothing saved
    assert asked == [] and rec.price == ""

    window.load_record(rec)
    window.confirm()  # one click: approved, and remembered once more under the label's name
    assert app.remembered == [("100718", name, remembered.id)]
    assert rec.price == price and rec.warnings == []


def test_a_pasted_line_break_becomes_a_space(review, dialogs):
    window, app, record = review
    rec = record("4-11/IMG_0974.JPG")
    window.load_record(rec)
    window.entries["varenavn"].delete(0, tk.END)
    window.entries["varenavn"].insert(0, "Lyon chaiselong sofa |\nHøjrevendt")
    window.entries["price"].insert(0, "9.499 kr")
    window.confirm()
    assert rec.label.varenavn == "Lyon chaiselong sofa | Højrevendt"


def test_antal_is_only_shown_when_it_counts(review, dialogs):
    """Antal only matters with "Brug labelens Antal som STK" on; off, the
    field is hidden and its value kept as read."""
    window, app, record = review
    rec = record("4-11/IMG_0974.JPG")
    app.settings["stk_from_antal"] = False
    window.load_record(rec)
    window.window.update_idletasks()
    assert not window.entries["antal"].winfo_ismapped()
    antal = rec.label.antal
    window.entries["price"].insert(0, "9.499 kr")
    window.confirm()
    assert rec.label.antal == antal
    app.settings["stk_from_antal"] = True
    window.load_record(record("4-11/IMG_0974.JPG"))
    window.window.update_idletasks()
    assert window.entries["antal"].winfo_ismapped()


def test_everything_that_is_approved_can_be_seen(review, dialogs):
    """However many suggestions there are, they scroll on their own: every
    field, and the approve button, stay inside the window - also when it is
    as small as it gets."""
    window, app, record = review
    rec = record("24-9/IMG_0302.HEIC")
    rec.candidates = rec.candidates * 3
    smallest = "x".join(str(side) for side in window.window.minsize())
    for size in ("", smallest):
        if size:
            window.window.geometry(size)
        window.load_record(rec)
        for _ in range(3):
            window.window.update()
        top = window.window.winfo_rooty()
        bottom = top + window.window.winfo_height()
        for widget in (*window.entries.values(), window.approve_button):
            assert top <= widget.winfo_rooty()
            assert widget.winfo_rooty() + widget.winfo_height() <= bottom
        assert window.content_scrollbar.winfo_ismapped()


def test_cards_and_approving_work_from_the_keyboard(review, dialogs):
    window, app, record = review
    window.load_record(record("24-9/IMG_0302.HEIC"))
    rec = window.record
    card = window.cards.cards[1]["frame"]
    window.window.update()
    card.focus_force()
    card.event_generate("<space>")
    assert window.selected_candidate is window.candidates[1]
    window.window.event_generate("<Command-Return>" if sys.platform == "darwin" else "<Control-Return>")
    assert rec.warnings == [] and app.finished[-1] == ("IMG_0302.HEIC", True)


def test_suggestions_get_the_room_there_is(review, dialogs):
    """They scroll only when the window is full - whichever label was shown
    before this one, and however much its question took up."""
    window, app, record = review
    names = ["15-9/IMG_9167", "24-9/IMG_0302", "24-9/IMG_0296", "24-9/IMG_0275", "24-9/IMG_0283"]
    for name in names + names[::-1] + names[::2]:
        window.load_record(record(f"{name}.HEIC"))
        for _ in range(3):
            window.window.update()
        unused = window.approve_button.master.winfo_y() - (
            window.price_refresh_status.winfo_y() + window.price_refresh_status.winfo_height()
        )
        shown, wanted = window.content_canvas.winfo_height(), window.content.winfo_reqheight()
        assert shown >= wanted or unused <= 20, f"{name}: {shown} of {wanted} shown, {unused} unused"


def test_no_text_is_cut_in_the_smallest_window(review, dialogs):
    window, app, record = review
    width, height = window.window.minsize()
    if width < 1080:
        pytest.skip("the screen is smaller than the app is made for")
    window.window.geometry(f"{width}x{height}")
    window.load_record(record("24-9/IMG_0302.HEIC"))
    for _ in range(2):  # both texts of the zoom button
        for _ in range(3):
            window.window.update()
        for button in window.photo.actions.winfo_children():
            assert button.winfo_width() >= button.winfo_reqwidth(), button.cget("text")
        window.photo.toggle_zoom()
    for card in window.cards.cards:
        for part in card["frame"].winfo_children():
            assert part.winfo_width() >= part.winfo_reqwidth(), part.cget("text")
