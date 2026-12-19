"""A whole batch without a window (label_miner.session), with the real
pipeline on recorded OCR and webshop answers."""

import shutil
import threading
import time
import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

from harness import CachedOcrEngine, CachedSession
from label_miner import batch
from label_miner.batch import NoPhotosError, open_photos
from label_miner.photo_edit import PhotoEdit, edited_photo
from label_miner.pipeline import LabelReader
from label_miner.records import Candidate, Label, Record, ShopResult, Warning
from label_miner.session import BatchSession, StaleLabelError
from label_miner.settings import DEFAULTS

FIXTURES = Path(__file__).parent / "fixtures"
VARIANT = Warning("variant", "Flere varianter", ("varenavn",))
SOFA = Candidate("Roma sofa | Beige", "8.999 kr", id=1, url="https://shop/roma?variant=1")


class FakeShop:
    def __init__(self):
        self.answer = (ShopResult("Roma sofa", "999 kr", url="u", match=SOFA), [])
        self.gate = None  # an Event to wait for, to keep a search going

    def look_up(self, number, name, part=""):
        if self.gate:
            self.gate.wait(10)
        return self.answer

    def forget_failure(self):
        pass


class FakeReader:
    """Reads each photo as the record the test made for its name."""

    def __init__(self, records):
        self.records, self.shop = records, FakeShop()
        self.again = None

    def read(self, path, image=None, **options):
        if image is not None:
            if isinstance(self.again, Exception):
                raise self.again
            return self.again
        record = self.records[path.name]
        if isinstance(record, Exception):
            raise record
        return record

    def look_up_again(self, record, choices=None):
        return Record(record.path, label=record.label, price="999 kr")


def a_record(name, *warnings, candidates=(), number="101388", **kwargs):
    label = Label(number, "Roma sofa", "148603", "B")
    return Record(Path(name), label=label, warnings=list(warnings), candidates=list(candidates), **kwargs)


@pytest.fixture
def make(tmp_path):
    def make(*records, **settings):
        photos = [tmp_path / record.path.name for record in records]
        for path, record in zip(photos, records, strict=True):
            record.path = path
        reader = FakeReader({record.path.name: record for record in records})
        session = BatchSession(
            reader, batch.PhotoInput(photos, "24-9", tmp_path), {**DEFAULTS, **settings}, {}
        )
        session.run()
        return session

    return make


def statuses(session):
    return [photo["status"] for photo in session.overview()["photos"]]


def sheet(path):
    return [list(row) for row in load_workbook(path).active.values]


def wait_until(condition, seconds=10):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "it took too long"
        time.sleep(0.01)


def test_the_real_pipeline(tmp_path, answers):
    """Every label the answer key sends to review waits for the user, and
    nothing is saved before they have all been seen."""
    folder = tmp_path / "24-9"
    shutil.copytree(FIXTURES / "photos" / "24-9", folder)
    photos = open_photos([folder])
    assert photos.name == "24-9"
    reader = LabelReader(CachedOcrEngine(FIXTURES / "ocr"), _shop())
    changed = set()
    session = BatchSession(reader, photos, DEFAULTS, {}, changed.update)
    session.run()
    assert changed == set(range(len(photos.photos)))
    for photo in session.overview()["photos"]:
        expected = answers[f"24-9/{photo['file']}"]["expect"]
        if expected == "review":
            assert photo["status"] == "review", photo["file"]
    waiting = [p["id"] for p in session.overview()["photos"] if p["status"] == "review"]
    assert waiting and not list(folder.glob("*.xlsx"))
    for number in waiting:
        session.skip(number)
    saved = list(folder.glob("*.xlsx"))
    assert [path.name for path in saved] == ["24-9.xlsx"]
    assert len(sheet(saved[0])) == 2 + len(session.overview()["sheet"]["rows"])


def _shop():
    from label_miner.shop import Shop

    return Shop(CachedSession(FIXTURES / "shop"))


def test_finished_when_there_is_nothing_to_check(make, tmp_path):
    session = make(a_record("a.jpg"), a_record("b.jpg"))
    overview = session.overview()
    assert overview["settled"] and overview["saved"]
    assert [row["photos"] for row in overview["sheet"]["rows"]] == [[0, 1]]  # one item, STK 2
    assert overview["sheet"]["rows"][0]["cells"][5] == 2
    assert (tmp_path / "24-9.xlsx").exists()


def test_approve(make, tmp_path):
    session = make(a_record("a.jpg", VARIANT, candidates=[SOFA]))
    label = session.open(0)
    assert session.approve(0, label["revision"], {})["checks"][0]["code"] == "no_product"
    assert statuses(session) == ["review"]
    label = session.pick(0, 0, {"stand": "c"})
    assert session.approve(0, label["revision"], {})["approved"]
    assert statuses(session) == ["approved"]
    row = sheet(tmp_path / "24-9.xlsx")[2]
    assert (row[1], row[4], row[7]) == ("Roma sofa | Beige", "C", "8.999 kr")
    assert session.choices  # suggested first next time


def test_an_answer_lets_only_that_check_pass(make):
    session = make(a_record("a.jpg", VARIANT, candidates=[SOFA]), stk_from_antal=True)
    revision = session.open(0)["revision"]
    left = session.approve(0, revision, {"stand": "X", "antal": "to"}, ("no_product", "antal"))
    assert [check["code"] for check in left["checks"]] == ["stand", "antal"]
    assert statuses(session) == ["review"]


def test_what_the_user_was_not_shown_is_not_approved(make):
    session = make(a_record("a.jpg", VARIANT, candidates=[SOFA]))
    with pytest.raises(StaleLabelError):
        session.approve(0, 1, {})  # never opened
    old = session.open(0)["revision"]
    session.search(0, "101388 Roma sofa", {})
    with pytest.raises(StaleLabelError):
        session.approve(0, old, {}, ("no_product",))
    assert statuses(session) == ["review"]


def test_not_approved_while_searching(make):
    session = make(a_record("a.jpg", VARIANT, candidates=[SOFA]))
    revision = session.open(0)["revision"]
    session.reader.shop.gate = threading.Event()
    search = threading.Thread(target=session.search, args=(0, "101388 Roma sofa", {}))
    search.start()
    wait_until(lambda: session._photos[0].searching)
    with pytest.raises(StaleLabelError):
        session.approve(0, revision, {}, ("no_product",))
    session.reader.shop.gate.set()
    search.join(10)
    assert statuses(session) == ["review"]


def test_skipped_labels_keep_their_warning_in_the_sheet(make, tmp_path):
    session = make(a_record("a.jpg", VARIANT))
    session.open(0)
    session.skip(0)
    assert statuses(session) == ["skipped"]
    assert "Flere varianter" in sheet(tmp_path / "24-9.xlsx")[2][7]
    label = session.open(0)
    session.approve(0, label["revision"], {"price": "5 kr"})
    assert sheet(tmp_path / "24-9.xlsx")[2][7] == "5 kr"  # the same file again
    assert len(list(tmp_path.glob("*.xlsx"))) == 1


def test_drafts_are_kept_and_untouched_labels_closed(make):
    session = make(a_record("a.jpg", VARIANT), a_record("b.jpg", VARIANT, number="2"))
    session.open(0)
    session.keep(0, {"varenavn": "Min rettelse"})
    session.open(1)
    assert session.open(0)["fields"]["varenavn"] == "Min rettelse"
    assert session._photos[1].edit is None


def test_leaving_a_finished_label_undoes_what_was_typed(make):
    session = make(a_record("a.jpg"))
    session.open(0)
    session.skip(0, {"varenavn": "Forkert"})
    assert statuses(session) == ["approved"]
    assert session.open(0)["fields"]["varenavn"] == "Roma sofa"


def test_a_photo_that_fails_is_reviewed(make, tmp_path):
    a, b = a_record("a.jpg"), a_record("b.jpg")
    session = make(a, b)
    session.reader.records["b.jpg"] = OSError("ødelagt fil")
    session = BatchSession(session.reader, session.input, DEFAULTS, {})
    session.run()
    assert statuses(session) == ["approved", "review"]
    assert "ødelagt fil" in session.open(1)["question"]["detail"]


def test_lookups_that_failed_are_tried_again(make):
    down = Warning("shop", "Hjemmesiden svarer ikke")
    session = make(a_record("a.jpg", down, lookup_failed=True))
    assert statuses(session) == ["approved"]


def test_a_shop_that_still_does_not_answer_is_asked_only_once_more(make):
    down = Warning("shop", "Hjemmesiden svarer ikke")
    session = make(*(a_record(name, down) for name in ("a.jpg", "b.jpg")))
    for photo in session._photos:
        photo.record.lookup_failed = True
    asked = []

    def still_down(record, choices=None):
        asked.append(record.path.name)
        return Record(record.path, label=record.label, warnings=[down], lookup_failed=True)

    session.reader.look_up_again = still_down
    session._look_up_failed_again()
    assert asked == ["a.jpg"]
    assert statuses(session) == ["review", "review"]


@pytest.mark.parametrize("warnings, status", [([], "approved"), ([VARIANT], "review")])
def test_reading_a_photo_again(make, tmp_path, warnings, status):
    from PIL import Image

    session = make(a_record("a.jpg", VARIANT))
    Image.new("RGB", (400, 200), "white").save(tmp_path / "a.jpg")
    old = session.open(0)["revision"]
    session.reader.again = a_record("a.jpg", *warnings, number="999999")
    session.reread(0, PhotoEdit(turn=90, crop=(0, 0, 1, 0.5)))
    wait_until(lambda: statuses(session) != ["reading"])
    assert statuses(session) == [status]
    assert session.shown_photo(0).size == (200, 200)
    assert session.shown_photo(0, from_original=True).size == (400, 200)
    with pytest.raises(StaleLabelError):
        session.approve(0, old, {})


def test_reading_again_fails(make, tmp_path):
    session = make(a_record("a.jpg"))  # there is no such photo
    session.reread(0, PhotoEdit(turn=90))
    wait_until(lambda: statuses(session) == ["review"])


def test_a_file_that_is_open_in_excel(make, monkeypatch):
    session = make(a_record("a.jpg"))
    saving = batch.save_excel

    def locked(path, rows):
        raise PermissionError

    monkeypatch.setattr(batch, "save_excel", locked)
    assert not session.save()
    step = session.overview()["step"]
    assert "Excel" in step["detail"] and step["tone"] == "error"
    assert session.unsaved
    monkeypatch.setattr(batch, "save_excel", saving)
    assert session.save()
    assert not session.unsaved


def test_copied_is_out_of_date_after_a_change(make):
    session = make(a_record("a.jpg"), save_excel=False)
    assert session.unsaved and not session.exported
    assert "Roma sofa" in session.clipboard_text()
    assert session.unsaved  # not before it is on the clipboard
    session.mark_copied()
    assert not session.unsaved
    session.approve(0, session.open(0)["revision"], {"stand": "A"})
    assert session.unsaved


def a_zip(path, folder, *names):
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(f"{folder}/{name}", b"")
    return path


def test_google_drives_split_zips_are_one_batch(tmp_path):
    parts = [a_zip(tmp_path / f"24-9-00{n}.zip", "24-9", f"{n}.jpg") for n in (1, 2)]
    opened = open_photos(parts)
    assert (opened.name, [path.name for path in opened.photos]) == ("24-9", ["1.jpg", "2.jpg"])
    assert opened.folder == tmp_path
    opened.clean_up()
    assert not any(folder.exists() for folder in opened.temp_dirs)


def test_different_deliveries_are_not_mixed(tmp_path):
    zips = [a_zip(tmp_path / f"{name}.zip", name, "1.jpg") for name in ("24-9", "25-9")]
    with pytest.raises(NoPhotosError, match="24-9, 25-9"):
        open_photos(zips)


@pytest.mark.parametrize("name", ["notes.txt", "broken.zip"])
def test_nothing_to_read(tmp_path, name):
    (tmp_path / name).write_text("x")
    with pytest.raises(NoPhotosError):
        open_photos([tmp_path / name])


def test_edited_photo():
    from PIL import Image

    image = Image.new("RGB", (40, 20), "white")
    image.putpixel((0, 0), (255, 0, 0))
    assert edited_photo(image, PhotoEdit(turn=90)).getpixel((19, 0)) == (255, 0, 0)  # clockwise
    assert edited_photo(image, PhotoEdit(mirror=True)).getpixel((39, 0)) == (255, 0, 0)
    assert edited_photo(image, PhotoEdit(crop=(0.5, 0, 1, 1))).size == (20, 20)
    with pytest.raises(ValueError):
        PhotoEdit.from_dict({"crop": [0.5, 0.5, 0.5, 0.9]})


def test_the_excel_file_is_opened_once(make, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr("label_miner.session.open_file", opened.append)
    session = make(a_record("a.jpg"), open_excel=True)
    assert opened == [tmp_path / "24-9.xlsx"]
    session.approve(0, session.open(0)["revision"], {"stand": "A"})  # saved again
    assert len(opened) == 1
    make(a_record("b.jpg"))  # the setting is off
    assert len(opened) == 1


def test_a_file_that_cannot_be_opened_is_saved_all_the_same(make, monkeypatch):
    def no_program(path):
        raise OSError("no program for it")

    monkeypatch.setattr("label_miner.session.open_file", no_program)
    assert make(a_record("a.jpg"), open_excel=True).overview()["saved"]


def test_a_remembered_product_is_picked_but_not_approved(make):
    before = Candidate("Roma sofa | Beige", "8.999 kr", id=1, url="u", chosen_before=2)
    session = make(a_record("a.jpg", VARIANT, candidates=[before]))
    assert statuses(session) == ["review"]
    assert session.open(0)["selected"] == 0


def test_a_corrected_number_is_not_approved_with_the_old_product(make):
    """Nothing is approved, or remembered, before the user has answered."""
    likely = Candidate("Roma sofa | Beige", "8.999 kr", id=1, url="u", likely=True)
    session = make(a_record("a.jpg", VARIANT, candidates=[likely]))
    revision = session.open(0)["revision"]
    answer = session.approve(0, revision, {"mk_varenummer": "222222"})
    assert [check["code"] for check in answer["checks"]] == ["other_number"]
    assert statuses(session) == ["review"] and not session.choices


def test_an_error_in_the_last_lookup_does_not_stop_the_batch(make, monkeypatch):
    def broken(self, record, choices=None):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(FakeReader, "look_up_again", broken)
    down = Warning("shop", "Hjemmesiden svarer ikke")
    session = make(a_record("a.jpg", down, lookup_failed=True))
    assert not session.overview()["reading"]
    assert statuses(session) == ["review"]
    session.skip(0)
    assert session.settled and session.exported


def test_a_row_opens_the_photo_that_is_not_checked(make):
    session = make(a_record("a.jpg"), a_record("b.jpg", VARIANT))
    session.skip(1)
    [row] = session.overview()["sheet"]["rows"]
    assert (row["photos"], row["opens"], row["skipped"]) == ([0, 1], 1, True)
    session.approve(1, session.open(1)["revision"], {"price": "5 kr"})
    [row] = session.overview()["sheet"]["rows"]
    assert (row["opens"], row["cells"][7], row["skipped"]) == (1, "5 kr", False)  # the row is from it
