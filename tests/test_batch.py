"""Zip extraction, batch naming and the clean-up of leftover temp folders."""

import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from label_miner.batch import (
    EXTRACT_OWNER_FILE,
    clean_up_old_extract_dirs,
    derive_source_folder,
    excel_rows,
    export_directory,
    format_duration,
    load_images_from_zip,
    unique_export_path,
)
from label_miner.records import Label, Record, Warning


def make_folder(base: Path, name: str, owner=None, age_hours: float = 0) -> Path:
    folder = base / name
    (folder / "24-9").mkdir(parents=True)
    (folder / "24-9" / "IMG_0001.HEIC").write_bytes(b"photo")
    if owner is not None:
        (folder / EXTRACT_OWNER_FILE).write_text(str(owner), encoding="ascii")
    if age_hours:
        old = time.time() - age_hours * 3600
        os.utime(folder, (old, old))
    return folder


@pytest.fixture
def processes():
    """The id of a process that has exited, and one that is still running."""
    finished = subprocess.Popen([sys.executable, "-c", "pass"])
    finished.wait()
    running = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    yield finished.pid, running.pid
    running.kill()


@pytest.mark.skipif(sys.platform != "win32", reason="process check uses the Windows API")
def test_clean_up_only_removes_folders_nobody_uses(tmp_path, processes):
    finished, running = processes
    cases = {
        # folder: should it be removed?
        make_folder(tmp_path, "label_miner_a", running, age_hours=72): False,  # its program is running
        make_folder(tmp_path, "label_miner_b", os.getpid()): False,  # this program's own folder
        make_folder(tmp_path, "label_miner_c", finished): True,  # its program has exited
        make_folder(tmp_path, "label_miner_d", age_hours=48): True,  # unmarked (v1.0) and old
        make_folder(tmp_path, "label_miner_e", age_hours=1): False,  # unmarked but recent
        make_folder(tmp_path, "label_miner_f", "not-a-number"): False,  # can't tell whose it is
        make_folder(tmp_path, "something_else", age_hours=72): False,  # not ours at all
    }
    removed = set(clean_up_old_extract_dirs(tmp_path))
    for folder, should_go in cases.items():
        assert (not folder.exists()) == should_go, folder.name
        assert (folder in removed) == should_go, folder.name


def test_zip_extraction_and_batch_name(tmp_path):
    zip_path = tmp_path / "9-20260924T112830Z-1-001.zip"  # a Google Drive download
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("24-9/IMG_0001.HEIC", b"photo")
        archive.writestr("24-9/notes.txt", b"not a photo")
        archive.writestr("__MACOSX/24-9/._IMG_0001.HEIC", b"mac metadata")
    files, folder = load_images_from_zip(zip_path)
    try:
        assert [f.name for f in files] == ["IMG_0001.HEIC"]
        assert (folder / EXTRACT_OWNER_FILE).read_text() == str(os.getpid())
        name, export_dir = derive_source_folder(files, extraction_root=folder, zip_path=zip_path)
        assert (name, export_dir) == ("24-9", tmp_path)
    finally:
        import shutil

        shutil.rmtree(folder)


def test_unique_export_path_never_overwrites(tmp_path):
    (tmp_path / "24-9.xlsx").write_bytes(b"")
    (tmp_path / "24-9 (1).xlsx").write_bytes(b"")
    assert unique_export_path(tmp_path, "24-9") == tmp_path / "24-9 (2).xlsx"


@pytest.mark.parametrize(("seconds", "text"), [(5, "5 sek"), (125, "2 min 5 sek"), (3720, "1 t 2 min")])
def test_format_duration(seconds, text):
    assert format_duration(seconds) == text


def record(name, number="", order="", stand="", price="", warnings=(), antal=""):
    # antal: only the new label design prints it
    label = Label(mk_varenummer=number, varenavn="Vega sofa", mk_ordrenr=order, stand=stand, antal=antal)
    return Record(Path(name), label=label, price=price, warnings=list(warnings))


def test_excel_rows_groups_photos_of_the_same_item():
    records = [
        record("IMG_1.HEIC", "101338", "200101", "A", "8.999 kr"),
        record("IMG_2.HEIC", "101338", "200101", "A", "8.999 kr"),
        record("IMG_3.HEIC", "101338", "200102", "A"),
        # Unreadable photos are never merged, as they can't be told apart
        record("IMG_4.HEIC"),
        record("IMG_5.HEIC", warnings=[Warning("missing", "Kunne ikke læse standen", ("stand",))]),
    ]
    rows = excel_rows(records, "24-9")

    assert rows[0][0] == "24-9"
    items = rows[1:]
    assert [row[5] for row in items] == [2, 1, 1, 1]  # STK
    assert items[0][11] == "IMG_1.HEIC, IMG_2.HEIC"
    assert items[0][7] == "8.999 kr"
    # A warning left on a record ends up in the comments column
    assert items[3][7] == "Kunne ikke læse standen"


def test_stk_from_antal_adds_each_labels_antal():
    """The setting ticked: each photo adds its label's Antal."""
    records = [
        # One photo of a label for 24 chairs
        record("IMG_1.JPG", "103485", "Lager", "A", antal="24"),
        # Two photos of the same item, each label "Antal: 1": two pieces
        record("IMG_2.JPG", "105599", "132940", "B", antal="1"),
        record("IMG_3.JPG", "105599", "132940", "B", antal="1"),
        # Antal not read: that photo adds one
        record("IMG_4.JPG", "102138", "153446", "A", antal=""),
        # An old label has no Antal: one per photo, as before
        record("IMG_5.HEIC", "101338", "200101", "A"),
        record("IMG_6.HEIC", "101338", "200101", "A"),
    ]
    items = excel_rows(records, "4-11", stk_from_antal=True)[1:]
    assert [(row[2], row[5]) for row in items] == [
        ("103485", 24),
        ("105599", 2),
        ("102138", 1),
        ("101338", 2),
    ]
    assert all("tjek STK" not in row[7] for row in items)


def test_stk_is_one_per_photo_by_default():
    records = [
        record("IMG_1.JPG", "103485", "Lager", "A", antal="24"),
        record("IMG_2.JPG", "102249", "154908", "A", antal="2"),
        record("IMG_3.JPG", "102249", "154908", "A", antal="2"),
    ]
    items = excel_rows(records, "4-11")[1:]
    assert [(row[2], row[5]) for row in items] == [("103485", 1), ("102249", 2)]


def test_stk_from_antal_flags_a_possible_double_count():
    """Two photos of the same item, both "Antal: 2": two labels for the same
    two chairs, or two pairs? STK says 4, and the comment asks to check it."""
    records = [
        record("IMG_2.JPG", "102249", "154908", "A", price="999 kr", antal="2"),
        record("IMG_3.JPG", "102249", "154908", "A", price="999 kr", antal="2"),
    ]
    [item] = excel_rows(records, "4-11", stk_from_antal=True)[1:]
    assert item[5] == 4
    assert item[7] == "999 kr | OBS: flere billeder af samme vare med Antal – tjek STK"
    # No number in the note: Label Printer reads the column's highest number as
    # the recommended price, and a part of an item has no price of its own
    assert not any(character.isdigit() for character in item[7].split("|")[-1])


def test_export_directory(tmp_path):
    batch = tmp_path / "24-9"
    chosen = tmp_path / "Eksport"
    chosen.mkdir()
    assert export_directory(batch) == batch  # by default: next to the photos
    assert export_directory(batch, str(chosen)) == chosen
    # A chosen folder that is gone (a USB stick, say): next to the photos
    assert export_directory(batch, str(tmp_path / "gone")) == batch


def test_every_cell_is_one_line():
    """A line break in a name (pasted from the webshop's page) split the row
    in two when pasted into Google Sheets, shifting the columns one left."""
    rec = record("IMG_1.JPG", "103023", "151060", "B", price="1.999 kr (1.299 kr)")
    rec.label.varenavn = "Eden spisebordsstol\nEgetræ | Naturflet\t"
    rows = excel_rows([rec], "18/11")
    assert rows[1][1:5] == ["Eden spisebordsstol Egetræ | Naturflet", "103023", "151060", "B"]
    copied = "\n".join("\t".join(str(value) for value in row) for row in rows)
    assert copied.count("\n") == 1 and all(line.count("\t") == 11 for line in copied.split("\n"))


CHECK = Warning("variant", "Nummeret 101338 hører til en anden vare")


@pytest.mark.parametrize("skipped_first", [True, False])
def test_a_skipped_photo_of_an_approved_item_is_seen_in_its_row(skipped_first):
    """In either order, the row has the approved photo's price and says that
    the other one isn't checked."""
    approved = record("IMG_1.HEIC", "101338", "200101", "A", "8.999 kr")
    skipped = record("IMG_2.HEIC", "101338", "200101", "A", warnings=[CHECK])
    [item] = excel_rows([skipped, approved] if skipped_first else [approved, skipped], "24-9")[1:]
    assert item[5] == 2
    assert item[7] == "8.999 kr | OBS: ikke alle billeder af varen er gennemset"
    # Label Printer takes the column's highest number for the price
    assert not any(character.isdigit() for character in item[7].split("|")[-1])


def test_skipped_photos_of_one_item_keep_all_their_warnings():
    other = Warning("suspicious", "Usædvanligt MK-ordrenummer")
    records = [
        record("IMG_1.HEIC", "101338", "200101", "A", warnings=[CHECK]),
        record("IMG_2.HEIC", "101338", "200101", "A", warnings=[CHECK, other]),
    ]
    [item] = excel_rows(records, "24-9")[1:]
    assert item[7] == f"{CHECK.message} | {other.message}"
