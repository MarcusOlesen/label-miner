"""A batch of photos: zip extraction, temp folder clean-up and the export.

Photos arrive as a zip downloaded from Google Drive (one folder per delivery,
e.g. "24-9"). The zip is extracted to a temp folder for the session, and the
result is exported as a spreadsheet next to the zip, named after the folder.
"""

import os
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .config import COPY_COLUMNS, EXCEL_COLUMNS, SUPPORTED_EXTENSIONS
from .parsing import WHITESPACE_RE
from .records import Record
from .review import warning_messages
from .system import process_is_running

# The suffix Google Drive adds to a downloaded folder's zip,
# e.g. "9-20260917T102218Z-1-001" -> "9"
GOOGLE_DRIVE_ZIP_SUFFIX_RE = re.compile(r"-\d{8}T\d{6}Z-\d+-\d+$")

EXTRACT_DIR_PREFIX = "label_miner_"
# Written into each extraction folder: the process id of the Label Miner
# using it (see clean_up_old_extract_dirs)
EXTRACT_OWNER_FILE = "owner.pid"
# Folders without an owner file (from v1.0) are removed once this old
UNMARKED_EXTRACT_DIR_MAX_AGE = 24 * 60 * 60


def format_duration(seconds: float) -> str:
    """Remaining time in Danish: "2 min 5 sek"."""
    seconds = max(0, int(round(seconds)))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} t {minutes} min"
    if minutes:
        return f"{minutes} min {seconds} sek"
    return f"{seconds} sek"


def derive_source_folder(
    image_files: list[Path], extraction_root: Path | None = None, zip_path: Path | None = None
) -> tuple[str, Path]:
    """The batch name (the export's first row and file name) and the folder
    to save the export in.

    From a zip: the name of the folder inside it (e.g. "15-9"), or the zip's
    own name if the photos sit at its root; saved next to the zip. From
    loose photos: their common folder is both the name and the place.
    """
    parents = {path.parent for path in image_files}
    try:
        # commonpath raises ValueError for paths on different drives
        # (e.g. photos picked from C:\ and a USB stick together)
        common = Path(os.path.commonpath([str(parent) for parent in parents])) if parents else None
    except ValueError:
        common = None

    if extraction_root is not None:
        if common is not None and common != extraction_root:
            return common.name, zip_path.parent
        name = GOOGLE_DRIVE_ZIP_SUFFIX_RE.sub("", zip_path.stem) or zip_path.stem
        return name, zip_path.parent

    if common is not None and common.name:
        return common.name, common
    return datetime.now().strftime("%d-%m"), (common or Path.cwd())


class NoPhotosError(Exception):
    """The chosen files can't be read as one batch. ``title`` and the message
    are shown to the user, in Danish."""

    def __init__(self, title: str, message: str):
        super().__init__(message)
        self.title = title


@dataclass
class PhotoInput:
    """The photos of one batch, its name and where its export is saved."""

    photos: list[Path]
    name: str
    folder: Path
    # Temp folders zips were extracted to: kept while the photos are in use
    temp_dirs: list[Path] = field(default_factory=list)

    def clean_up(self) -> None:
        for folder in self.temp_dirs:
            shutil.rmtree(folder, ignore_errors=True)


def open_photos(paths: list[Path]) -> PhotoInput:
    """The batch in what the user chose or dropped: photos, a folder of them,
    or a zip. Google Drive splits a large folder into several zips, which are
    read together; zips of different deliveries are refused, as a batch's name
    is the delivery's. Raises NoPhotosError."""
    paths = [Path(path) for path in paths]
    zips = sorted(path for path in paths if path.suffix.lower() == ".zip")
    if not zips:
        photos = [path for path in paths if path.suffix.lower() in SUPPORTED_EXTENSIONS]
        for folder in (path for path in paths if path.is_dir()):
            photos += _photos_in(folder)
        if not photos:
            raise NoPhotosError(
                "Ingen billeder fundet", "Der er ingen billeder, programmet kan læse, i det, du valgte."
            )
        return PhotoInput(photos, *derive_source_folder(photos))

    opened = PhotoInput([], "", zips[0].parent)
    names = []
    try:
        for zip_path in zips:
            try:
                photos, extract_dir = load_images_from_zip(zip_path)
            except (OSError, zipfile.BadZipFile, RuntimeError) as error:
                raise NoPhotosError("Kunne ikke åbne ZIP-filen", f"{zip_path.name}: {error}") from error
            opened.temp_dirs.append(extract_dir)
            if photos:
                opened.photos += photos
                names.append(derive_source_folder(photos, extract_dir, zip_path)[0])
        if not opened.photos:
            raise NoPhotosError(
                "Ingen billeder fundet", "Der er ingen billeder i ZIP-filen, som programmet kan læse."
            )
        if len(set(names)) > 1:
            raise NoPhotosError(
                "Vælg én levering ad gangen",
                f"ZIP-filerne er fra forskellige leveringer: {', '.join(dict.fromkeys(names))}.",
            )
    except NoPhotosError:
        opened.clean_up()
        raise
    opened.name = names[0]
    return opened


def clean_up_old_extract_dirs(temp_dir: Path | None = None) -> list[Path]:
    """Delete extraction folders left behind by sessions that didn't close
    normally (a normal close removes its own). Returns the removed folders.

    A folder another running Label Miner is using is never touched: a folder
    is removed only if the program in its owner.pid has exited - however old
    the folder is, as a batch can stay open for days - or, without an owner
    file (v1.0), once it is more than a day old.
    """
    temp_dir = Path(temp_dir or tempfile.gettempdir())
    removed = []
    for folder in temp_dir.glob(f"{EXTRACT_DIR_PREFIX}*"):
        if not folder.is_dir():
            continue
        owner_file = folder / EXTRACT_OWNER_FILE
        try:
            if owner_file.exists():
                owner = int(owner_file.read_text(encoding="ascii").strip())
                if owner == os.getpid() or process_is_running(owner):
                    continue
            elif time.time() - folder.stat().st_mtime < UNMARKED_EXTRACT_DIR_MAX_AGE:
                continue
        except (OSError, ValueError):
            continue  # can't tell whose it is - leave it
        shutil.rmtree(folder, ignore_errors=True)
        removed.append(folder)
    return removed


def _photos_in(folder: Path) -> list[Path]:
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file()
        and path.suffix.lower() in SUPPORTED_EXTENSIONS
        and "__MACOSX" not in path.parts
        and not path.name.startswith("._")
    )


def load_images_from_zip(zip_path: Path) -> tuple[list[Path], Path]:
    """Extract the zip to a new temp folder and find the photos in it.

    Returns (image_files, extract_dir). The folder stays for the whole
    session, as the review window reopens the photos from it.
    """
    extract_dir = Path(tempfile.mkdtemp(prefix=EXTRACT_DIR_PREFIX))
    # Mark the folder as this program's, so another Label Miner starting up
    # leaves it alone
    (extract_dir / EXTRACT_OWNER_FILE).write_text(str(os.getpid()), encoding="ascii")
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(extract_dir)
    return _photos_in(extract_dir), extract_dir


def export_directory(batch_folder: Path, chosen_folder: str = "") -> Path:
    """Where the export is saved: the folder chosen in the settings, if it
    still exists (a USB stick or network drive may be gone), else the
    batch's own folder - next to the ZIP file or the photos."""
    if chosen_folder and Path(chosen_folder).is_dir():
        return Path(chosen_folder)
    return batch_folder


def unique_export_path(directory: Path, base_name: str) -> Path:
    """A new file name for the export: "24-9.xlsx", else "24-9 (1).xlsx", ...
    An existing file is never overwritten."""
    candidate = directory / f"{base_name}.xlsx"
    if not candidate.exists():
        return candidate
    counter = 1
    while True:
        candidate = directory / f"{base_name} ({counter}).xlsx"
        if not candidate.exists():
            return candidate
        counter += 1


def _antal(record: Record) -> int | None:
    value = record.label.antal
    return int(value) if value.isdigit() and int(value) > 0 else None


def pieces(records: list[Record], stk_from_antal: bool = False) -> int:
    """STK for photos of one item.

    By default each photo is one piece. With stk_from_antal (a setting on
    the start screen, off by default) each photo is as many pieces as its
    label's Antal says - for when one photo is taken per label rather than
    per piece; a label without Antal (the old design, or not read) counts
    one."""
    if not stk_from_antal:
        return len(records)
    return sum(_antal(record) or 1 for record in records)


def _stk_note(records: list[Record], stk_from_antal: bool) -> str:
    """A comment when STK may count the same pieces twice: several photos of
    one item whose labels say Antal 2+ - a retake, or each piece's label
    showing the whole order line's Antal. Without a number in it: this
    column is read as the recommended price downstream (Label Printer takes
    the highest number in it)."""
    if not stk_from_antal or len(records) < 2:
        return ""
    if not any((_antal(record) or 1) > 1 for record in records):
        return ""
    return "OBS: flere billeder af samme vare med Antal – tjek STK"


def _main_record(group: list[Record]) -> Record:
    """The photo that gives its row the name, price and link: an approved
    one before one that was skipped, and then one with a price."""
    return min(group, key=lambda record: (bool(record.warnings), not record.price))


def _unchecked_note(group: list[Record]) -> str:
    """What the comments say about the photos of an item that weren't
    approved. When another photo of it was, the row has that one's price, so
    the note is without a number like _stk_note's: a warning may quote an item
    number, which would be taken for the price."""
    if not all(record.warnings for record in group):
        unchecked = any(record.warnings for record in group)
        return "OBS: ikke alle billeder af varen er gennemset" if unchecked else ""
    messages = [message for record in group for message in warning_messages(record.warnings)]
    return " | ".join(dict.fromkeys(messages))


def item_groups(records: list[Record]) -> list[list[Record]]:
    """The photos behind each of the export's rows, in the rows' order:
    photos of the same item (same MK number, order number and STAND) belong
    together. Photos whose three fields are all empty (e.g. an unreadable
    photo) are never put together, as they can't be told apart."""
    groups = {}
    for record in records:
        label = record.label
        key = (label.mk_varenummer, label.mk_ordrenr, label.stand)
        if not any(key):
            key = ("__unique__", id(record))
        groups.setdefault(key, []).append(record)
    return list(groups.values())


def excel_rows(records: list[Record], batch_name: str, stk_from_antal: bool = False) -> list[list]:
    """The export's rows: the batch name, then one row per item.

    Photos of the same item become one row (see item_groups), with STK
    counted as stk_from_antal says (see pieces). Warnings left on any of them
    go into the comments column, so an unchecked row is visible in the sheet.
    """
    rows = [[batch_name] + [""] * (len(EXCEL_COLUMNS) - 1)]
    for group in item_groups(records):
        record = _main_record(group)
        label = record.label
        stk_note = _stk_note(group, stk_from_antal)
        comments = " | ".join(value for value in (record.price, _unchecked_note(group), stk_note) if value)
        row = [
            "",
            label.varenavn,
            label.mk_varenummer,
            label.mk_ordrenr,
            label.stand,
            pieces(group, stk_from_antal),
            "X",
            comments,
            "",
            "",
            record.url,
            ", ".join(photo.path.name for photo in group),
        ]
        # Every cell on one line: "Kopiér resultat" pastes the rows as tab-separated
        # lines, so a line break inside a name (pasted from the webshop's page into
        # the review window) split the row in two and shifted the columns
        rows.append(
            [WHITESPACE_RE.sub(" ", value).strip() if isinstance(value, str) else value for value in row]
        )
    return rows


def save_excel(path: Path, rows: list[list]) -> None:
    """Write excel_rows() as a spreadsheet: the batch's own row first, then
    the column names, then the items."""
    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Label Miner"
    worksheet.append(rows[0])
    worksheet.append(EXCEL_COLUMNS)
    for row in rows[1:]:
        worksheet.append(row)
    workbook.save(path)


def clipboard_text(rows: list[list]) -> str:
    """excel_rows() as it is pasted into Google Sheets: tab-separated, without
    the column names and the columns only the Excel file has."""
    return "\n".join("\t".join(str(value) for value in row[: len(COPY_COLUMNS)]) for row in rows)
