"""A whole batch in the main window, driven like a user would. Needs a display;
OCR and webshop answers are replayed from the fixtures.

Kept apart from test_ui.py: the app needs its own Tk root, and two Tk roots
alive at the same time mix up their images.
"""

import queue
import shutil
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import FIXTURES
from harness import CachedOcrEngine, CachedSession
from label_miner.choices import load_choices
from label_miner.pipeline import extract_label
from label_miner.settings import load_settings

pytestmark = pytest.mark.gui


def run_until(root, condition, timeout=240):
    """Run Tk's main loop until condition() holds (the app's worker threads
    report back with root.after, which needs a running main loop)."""
    deadline = time.time() + timeout

    def poll():
        if condition() or time.time() > deadline:
            root.quit()
        else:
            root.after(100, poll)

    root.after(100, poll)
    root.mainloop()
    assert condition(), "timed out"


def test_a_whole_batch(tmp_path, monkeypatch, dialogs):
    """Five photos: three approved automatically (one sideways), two for review,
    reviewed through the button and exported to Excel."""
    from openpyxl import load_workbook

    from label_miner.ui import app as app_module

    names = ["24-9/IMG_0302", "24-9/IMG_0276", "24-9/IMG_0283", "24-9/IMG_0275", "15-9/IMG_9164"]
    photos = [f"{name}.HEIC" for name in names]
    batch = tmp_path / "e2e"
    batch.mkdir()
    for name in photos:
        shutil.copy(FIXTURES / "photos" / name, batch / Path(name).name)

    engine = CachedOcrEngine(FIXTURES / "ocr")
    monkeypatch.setattr(
        app_module.LabelMinerApp, "load_ocr_engine", lambda self: setattr(self, "ocr_engine", engine)
    )
    monkeypatch.setattr(app_module, "clean_up_old_extract_dirs", lambda *args: [])  # leave %TEMP% alone
    # pytest's own arguments (e.g. tests/test_app.py) would be taken for dropped photos
    monkeypatch.setattr(sys, "argv", sys.argv[:1])
    try:
        root = app_module.TkinterDnD.Tk() if app_module.TkinterDnD is not None else tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no display: {error}")
    try:
        app = app_module.LabelMinerApp(root)
        app.http_session = CachedSession(FIXTURES / "shop")
        assert app.stk_from_antal.get() is False  # STK = one per photo unless the user ticks it
        # The defaults: save the Excel file next to the photos, don't open it,
        # remember the products picked, dark look
        assert (app.save_excel.get(), app.export_folder.get(), app.open_excel.get()) == (True, "", False)
        assert app.remember_choices.get() and app.dark_appearance.get()
        app.ocr_engine_ready()
        settings = app.open_settings()  # the ⚙ button: a page of the main window, not a popup
        root.update()
        assert app.settings_open and not app.select_frame.winfo_ismapped()
        app.close_settings()  # the back arrow (or Esc): the start screen again
        root.update()
        assert not app.settings_open and app.select_frame.winfo_ismapped()
        assert app.open_settings() is settings  # built once, shown again
        app.settings_rows["stk_from_antal"][1].invoke()  # switching it on: remembered for the next run
        assert app.stk_from_antal.get() is True
        tooltip = app.settings_tooltips["stk_from_antal"]
        tooltip.show()  # the ? explains the setting
        assert "Antal" in tooltip.text and tooltip.tip.winfo_exists()
        tooltip.hide()
        assert tooltip.tip is None
        assert load_settings()["stk_from_antal"] is True
        app.settings_rows["stk_from_antal"][1].invoke()
        assert load_settings()["stk_from_antal"] is False

        # Saving off: no folder to choose, nothing to open
        app.settings_rows["save_excel"][1].invoke()
        assert app.settings_rows["open_excel"][1].instate(["disabled"])
        assert app.folder_button.instate(["disabled"])
        app.settings_rows["save_excel"][1].invoke()
        assert not app.settings_rows["open_excel"][1].instate(["disabled"])
        # A folder of its own, and open the file once it is saved
        export_folder = tmp_path / "eksport"
        export_folder.mkdir()
        monkeypatch.setattr(app_module.filedialog, "askdirectory", lambda **kwargs: str(export_folder))
        app.folder_button.invoke()
        assert load_settings()["export_folder"] == str(export_folder)
        app.settings_rows["open_excel"][1].invoke()
        opened = []
        monkeypatch.setattr(app_module.os, "startfile", opened.append, raising=False)
        # The light look and back: the icons follow
        app.settings_rows["appearance"][1].invoke()
        assert load_settings()["appearance"] == "light"
        light_background = app.settings_button.cget("background")
        app.settings_rows["appearance"][1].invoke()
        assert app.settings_button.cget("background") != light_background
        app.begin_processing(sorted(batch.iterdir()))
        assert not app.settings_open  # the batch is made with the settings as they are
        run_until(root, lambda: not app.processing and app.work_completed >= len(photos))

        assert app.review_window is None  # no automatic popup
        run_until(root, lambda: app.review_bar_visible)
        assert "(2)" in app.review_button.cget("text")

        app.open_review()
        first = app.review_window.record
        app.review_window.close_window()  # ✕ keeps the place
        app.open_review()
        assert app.review_window.record is first

        # Double-clicking the other waiting row opens that one, not the next in line
        second = next(r for r in app.records if r.review_pending and r is not first)
        root.update()
        _, y, _, height = app.results_tree.bbox(str(second.path))
        app.reopen_record_review(type("Event", (), {"y": y + height // 2})())
        assert app.review_window.record is second
        assert app.review_queue.queue[0] is first

        for _ in range(2):
            window = app.review_window
            assert window.selected_candidate is not None  # the label's whole name: selected already
            window.confirm()
        run_until(root, lambda: app.exported and not app.review_bar_visible)

        assert app.export_path.parent == export_folder  # the folder chosen in the settings
        assert opened == [app.export_path]
        app.auto_export_excel()  # saved again after an edit: not opened a second time
        assert opened == [app.export_path]
        rows = list(load_workbook(app.export_path).active.iter_rows(values_only=True))[2:]
        by_image = {row[11]: row for row in rows}
        # The conflict, resolved: the mistyped number is corrected, a supplier's is kept
        assert by_image["IMG_0302.HEIC"][1].startswith("Manhattan")
        assert by_image["IMG_0302.HEIC"][2] == "101362"
        assert by_image["IMG_0275.HEIC"][2] == "UE 45990201"
        assert by_image["IMG_0283.HEIC"][7] == "OBS: delvis vare (1/2)"  # part of an item: no price
        assert by_image["IMG_9164.HEIC"][1].startswith("Paris U-sofa")  # sideways, approved on its own
        # The products picked in the reviews are remembered for next time (see choices.py)
        assert any(choice["name"].startswith("Manhattan") for choice in load_choices().values())
    finally:
        root.destroy()


class Offline:
    """A lost connection, counting the attempts."""

    def __init__(self):
        self.attempts = 0

    def post(self, *args, **kwargs):
        self.attempts += 1
        raise ConnectionError("no internet")


# Read while the connection was gone: approved when the shop answers, a
# question when it answers, and one the user has opened meanwhile
READ_OFFLINE = ["4-11/IMG_0978.JPG", "24-9/IMG_0302.HEIC", "4-11/IMG_0974.JPG"]


@pytest.fixture
def batch_read_offline():
    """The parts of the main window the end of a batch uses, without a
    window, after a batch where the shop never answered."""
    from label_miner.ui.app import LabelMinerApp

    app = LabelMinerApp.__new__(LabelMinerApp)
    app.root = SimpleNamespace(after=lambda delay, call, *args: call(*args))  # at once
    app.status = SimpleNamespace(set=lambda text: None)
    app.rows = {}
    app.upsert_result_row = lambda record: app.rows.update({record.path.name: list(record.warnings)})
    app.price_cache, app.price_cache_lock = {}, threading.Lock()
    app.settings, app.choices = {"remember_choices": False}, {}
    app.http_session = Offline()
    app.records = [
        extract_label(
            CachedOcrEngine(FIXTURES / "ocr"),
            FIXTURES / "photos" / name,
            app.http_session,
            app.price_cache,
            app.price_cache_lock,
        )
        for name in READ_OFFLINE
    ]
    app.review_queue = queue.Queue()
    app.review_total, app.review_completed = len(app.records), 0
    for record in app.records:
        assert record.lookup_failed and [category for category, _ in record.warnings] == ["shop"]
        record.review_pending = True
        app.review_queue.put(record)
    return app


def test_failed_lookups_get_another_try_when_the_batch_is_read(batch_read_offline):
    app = batch_read_offline
    certain, question, opened = app.records
    app.review_queue.queue.remove(opened)  # the user is looking at it
    app.http_session = CachedSession(FIXTURES / "shop")
    app._look_up_failed_again()

    assert certain.warnings == [] and not certain.review_pending
    assert certain.label.varenavn.startswith("Oris sofabord") and certain.price == "2.699 kr"
    assert "conflict" in {category for category, _ in question.warnings}
    assert question.review_pending and question.candidates
    assert opened.lookup_failed and opened.price == ""  # not changed under the user
    assert list(app.review_queue.queue) == [question]
    assert (app.review_completed, app.review_total) == (1, 3)
    assert set(app.rows) == {"IMG_0978.JPG", "IMG_0302.HEIC"}


def test_a_shop_that_still_does_not_answer_is_asked_only_once_more(batch_read_offline):
    app = batch_read_offline
    app.http_session = Offline()
    app._look_up_failed_again()
    assert app.http_session.attempts == 1
    assert app.review_queue.qsize() == 3 and app.rows == {}
