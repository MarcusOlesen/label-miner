"""One batch of photos, from the first is read until the Excel file is saved -
without any windows.

A front end makes a ``BatchSession``, is told by ``notify`` which photos have
changed, and asks for the rest: ``overview`` for what to show, ``open`` for one
label, and ``pick``, ``search``, ``approve``, ``skip`` and ``reread`` for what
the user does with it.

Photos are known by their position in the batch, and what goes out is plain
data. Every method can be called from any thread: a front end's calls, the
reading and the lookups overlap. The webshop and the OCR are never waited for
with the lock held.
"""

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import batch
from .choices import remember_choice, save_choices
from .config import EXCEL_COLUMNS, OCR_WORKERS
from .designs import layout_of
from .error_log import log_error
from .label_edit import LabelEdit
from .parsing import number_and_name
from .photo_edit import PhotoEdit, edited_photo, shown_photo
from .pipeline import LabelReader
from .progress import Batch, next_step
from .records import Record, photo_error
from .review import review_question
from .shop import format_combined_price
from .system import open_file
from .util import debug_log

# Where a photo has got to
READING = "reading"  # waiting to be read, or being read again
REVIEW = "review"  # the user must look at its label
APPROVED = "approved"  # nothing to check, or the user approved it
SKIPPED = "skipped"  # passed over: in the export, with its warnings


class StaleLabelError(Exception):
    """The label changed after the front end last showed it (it was read
    again, say), so the user can't have meant what it says now."""


@dataclass
class _Photo:
    path: Path
    status: str = READING
    record: Record | None = None
    # What the user has done with the label and not approved yet. Kept when
    # they look at another label meanwhile
    edit: LabelEdit | None = None
    searching: bool = False
    by_user: bool = False  # approved by the user, not automatically
    # Counts what has happened to the label, so an approval of something the
    # user wasn't shown can be told apart (see StaleLabelError)
    revision: int = 0
    readings: int = 0  # how many times the photo has been read


class BatchSession:
    def __init__(
        self,
        reader: LabelReader,
        photos: batch.PhotoInput,
        settings: dict,
        choices: dict,
        notify: Callable[[set[int]], None] = lambda changed: None,
    ):
        """``settings`` apply as they are now: changing them halfway through
        must not make half of a batch count pieces differently. ``notify`` is
        called with the numbers of the photos that changed (none: only the
        batch did), from any thread and without the lock."""
        self.reader = reader
        self.input = photos
        self.settings = dict(settings)
        self.choices = choices
        self.notify = notify
        self._photos = [_Photo(path) for path in photos.photos]
        self._lock = threading.RLock()
        self._saving = threading.Lock()
        self._durations: list[float] = []
        self._read = 0
        self._busy = True  # until every photo is read and the lookups are done
        self._closed = False
        self._sequence = 0
        self.export_path: Path | None = None
        self.exported = False
        self.export_failure = ""
        self.export_note = ""
        self.copied = False

    # ---- Reading the photos -------------------------------------------------

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True).start()

    def run(self) -> None:
        """Read every photo, OCR_WORKERS at a time. Returns when all are read;
        ``start`` does it in the background."""
        workers = max(1, min(OCR_WORKERS, len(self._photos)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(self._read_one, photo.path): number
                for number, photo in enumerate(self._photos)
            }
            for future in as_completed(futures):
                record, duration = future.result()
                number = futures[future]
                with self._lock:
                    self._durations.append(duration)
                    self._read += 1
                    self._take_record(self._photos[number], record)
                self.notify({number})
        try:
            self._look_up_failed_again()
        except Exception as error:  # the labels wait for the user, as they did before it
            log_error("Looking up again what the shop didn't answer", error)
        with self._lock:
            self._busy = False
        self._settled()

    def close(self) -> None:
        """The batch is done with, or given up: read no more of it, and remove
        what its zip files were extracted to."""
        self._closed = True
        self.input.clean_up()

    def _read_options(self) -> dict:
        return {
            "shop_lookup": self.settings["shop_lookup"],
            "use_antal": self.settings["stk_from_antal"],
            "choices": self._active_choices(),
        }

    def _active_choices(self) -> dict | None:
        return self.choices if self.settings["remember_choices"] else None

    def _read_one(self, path: Path) -> tuple[Record, float]:
        started = time.perf_counter()
        if self._closed:
            return Record(path), 0.0
        try:
            record = self.reader.read(path, **self._read_options())
        except Exception as error:  # one bad photo mustn't stop the rest
            log_error(f"Reading {path.name}", error)
            record = Record(path, warnings=[photo_error(f"Behandling af billedet fejlede: {error}")])
        debug_log(f"\n===== {path.name} =====\n{record.raw_text}\n{record.label}")
        return record, time.perf_counter() - started

    def _take_record(self, photo: _Photo, record: Record) -> None:
        photo.record = record
        photo.edit = None
        photo.by_user = False
        photo.status = REVIEW if record.warnings else APPROVED
        photo.revision += 1
        photo.readings += 1

    def _look_up_failed_again(self) -> None:
        """Once every photo is read: try the labels the webshop didn't answer
        for once more, so a short break in the connection doesn't leave the
        user to search for each of them."""
        with self._lock:
            failed = [(n, p) for n, p in enumerate(self._photos) if p.record and p.record.lookup_failed]
        if not failed or self._closed:
            return
        self.reader.shop.forget_failure()
        for number, photo in failed:
            with self._lock:
                revision, record = photo.revision, photo.record
            reading = self.reader.look_up_again(record, self._active_choices())
            if reading.lookup_failed:
                return  # still no answer: the rest would fail the same way
            with self._lock:
                # Not when the user has got to it meanwhile
                if photo.revision != revision or photo.edit is not None or photo.status != REVIEW:
                    continue
                record.take_reading(reading)
                self._take_record(photo, record)
            self.notify({number})

    # ---- One label ----------------------------------------------------------

    def _photo(self, number: int) -> _Photo:
        photo = self._photos[number]
        if photo.status == READING:
            raise StaleLabelError("Billedet læses lige nu.")
        return photo

    def _edit(self, photo: _Photo) -> LabelEdit:
        if photo.edit is None:
            photo.edit = LabelEdit(photo.record, self.settings["stk_from_antal"])
            photo.revision += 1
        return photo.edit

    def open(self, number: int) -> dict:
        """The label, to be reviewed or corrected. Labels looked at without
        changing anything are closed again; changes are kept."""
        with self._lock:
            photo = self._photo(number)
            for other in self._photos:
                if other is not photo and other.edit and not other.edit.changed and not other.searching:
                    other.edit = None
            self._edit(photo)
            return self._label(number)

    def keep(self, number: int, fields: dict[str, str]) -> None:
        """What the user has typed so far, when they go to another label."""
        with self._lock:
            photo = self._photos[number]
            if photo.edit is not None and photo.status != READING:
                photo.edit.update(fields)

    def pick(self, number: int, index: int, fields: dict[str, str]) -> dict:
        """Pick one of the webshop's products, or undo picking it. Only fills
        in the fields: the label still has to be approved."""
        with self._lock:
            photo = self._photo(number)
            edit = self._edit(photo)
            edit.update(fields)
            edit.pick(index)
            photo.revision += 1
            return self._label(number)

    def search(self, number: int, text: str, fields: dict[str, str]) -> dict:
        """Ask the webshop for a number, a name or both. The answer is other
        products to pick from (see LabelEdit.searched)."""
        wanted_number, wanted_name = number_and_name(text)
        with self._lock:
            photo = self._photo(number)
            if photo.searching:
                raise StaleLabelError("Der søges allerede.")
            edit = self._edit(photo)
            edit.update(fields)
            photo.searching = True
        try:
            self.reader.shop.forget_failure()
            result, warnings = self.reader.shop.look_up(wanted_number, wanted_name, edit.part)
        finally:
            with self._lock:
                photo.searching = False
        with self._lock:
            if photo.edit is edit:
                edit.searched(wanted_number, wanted_name, result, warnings)
                photo.revision += 1
            return self._label(number)

    def approve(
        self, number: int, revision: int, fields: dict[str, str], confirmed: tuple[str, ...] = ()
    ) -> dict:
        """Approve the label as it was shown at ``revision``, with what the
        fields say. Returns {"approved": True}, or the checks that stand in the
        way: the ones the user has answered "Godkend alligevel" to are passed in
        ``confirmed`` - which never helps for one that must be corrected.

        This is the only way a label with a warning is ever approved."""
        with self._lock:
            photo = self._photo(number)
            if photo.revision != revision or photo.edit is None or photo.searching:
                raise StaleLabelError("Labelen er ændret siden. Gennemse den igen.")
            photo.edit.update(fields)
            checks = [c for c in photo.edit.checks() if c.blocking or c.code not in confirmed]
            if checks:
                return {"approved": False, "checks": [asdict(check) for check in checks]}
            choice = photo.edit.apply()
            photo.edit = None
            photo.status, photo.by_user = APPROVED, True
            photo.revision += 1
            if (
                choice is not None
                and self.settings["remember_choices"]
                and remember_choice(self.choices, *choice)
            ):
                save_choices(self.choices)
        self.notify({number})
        self._settled()
        return {"approved": True, "checks": []}

    def skip(self, number: int, fields: dict[str, str] | None = None) -> None:
        """Pass over a label: it stays in the export with its warnings, so the
        sheet shows that it isn't checked. An approved one stays as it was
        approved, without what was typed since."""
        with self._lock:
            photo = self._photo(number)
            if photo.status == APPROVED:
                photo.edit = None
            if photo.edit is not None and fields is not None:
                photo.edit.update(fields)
                if not photo.edit.changed:
                    photo.edit = None
            if photo.status == REVIEW:
                photo.status = SKIPPED
                photo.revision += 1
        self.notify({number})
        self._settled()

    # ---- The photo ----------------------------------------------------------

    def shown_photo(self, number: int, from_original: bool = False):
        """The photo as the review shows it (a PIL image)."""
        with self._lock:
            photo = self._photos[number]
            record = replace(photo.record) if photo.record else Record(photo.path)
        return shown_photo(record, from_original)

    def reread(self, number: int, edit: PhotoEdit) -> None:
        """ "Læs billedet igen": read the photo as the user turned or cut it.
        Returns at once; the label is back through ``notify``. What was typed
        is replaced by the new reading."""
        with self._lock:
            photo = self._photo(number)
            if photo.searching:
                raise StaleLabelError("Vent, til søgningen er færdig.")
            photo.status = READING
            photo.revision += 1
        self.notify({number})
        threading.Thread(target=self._reread, args=(number, edit), daemon=True).start()

    def _reread(self, number: int, edit: PhotoEdit) -> None:
        photo = self._photos[number]
        try:
            image = edited_photo(shown_photo(photo.record, edit.from_original), edit)
            self.reader.shop.forget_failure()
            reading = self.reader.read(photo.path, image, **self._read_options())
        except Exception as error:
            log_error(f"Reading {photo.path.name} again", error)
            with self._lock:
                # Nothing new was read: the label is as it was, but to be checked
                photo.record.warnings = [photo_error(f"Billedet kunne ikke læses igen: {error}")]
                self._take_record(photo, photo.record)
        else:
            with self._lock:
                photo.record.take_reading(reading)
                photo.record.working_image = image
                self._take_record(photo, photo.record)
        self.notify({number})
        self._settled()

    # ---- The result ---------------------------------------------------------

    @property
    def settled(self) -> bool:
        """Whether every photo is read and no label waits for the user."""
        with self._lock:
            return not self._busy and all(p.status in (APPROVED, SKIPPED) for p in self._photos)

    @property
    def unsaved(self) -> bool:
        """Whether starting over would lose something."""
        with self._lock:
            saved = self.exported and not self.export_failure and self.settled
            return not saved and not self.copied and any(photo.record for photo in self._photos)

    def _settled(self) -> None:
        """Save the Excel file once nothing is left to review, and again
        whenever a label is changed afterwards, so it is never out of date."""
        if self.settled and not self._closed:
            with self._lock:
                self.copied = False
            if self.settings["save_excel"]:
                self.save()
                return
        self.notify(set())

    def save(self) -> bool:
        """Save the Excel file; whether it went well. The name is picked once,
        so later saves update the same file. "Åbn Excel-filen, når den er gemt"
        only opens it the first time: Excel has it open already after that."""
        with self._saving:
            first = not self.exported
            failure = ""
            try:
                if self.export_path is None:
                    chosen = self.settings["export_folder"]
                    folder = batch.export_directory(self.input.folder, chosen)
                    if chosen and folder != Path(chosen):
                        self.export_note = f"Mappen {chosen} findes ikke, så filen er gemt ved billederne."
                    self.export_path = batch.unique_export_path(folder, self.input.name)
                batch.save_excel(self.export_path, self.rows())
            except PermissionError:
                # Once it has been saved, most often the file is open in Excel, which locks it
                failure = (
                    f"{self.export_path.name} er åben i et andet program, fx Excel. "
                    "Luk den, og tryk »Gem igen«."
                    if self.exported
                    else f"Der må ikke gemmes i {self.export_path.parent}. Kopiér resultatet i stedet."
                )
            except Exception as error:
                log_error("Saving the Excel file", error)
                failure = str(error)
            with self._lock:
                self.export_failure = failure
                self.exported = self.exported or not failure
                if failure and first:
                    self.export_path = None  # the folder may work next time
        self.notify(set())
        if first and not failure and self.settings["open_excel"]:
            try:
                open_file(self.export_path)
            except OSError as error:  # it is saved all the same, and the window says where
                log_error(f"Opening {self.export_path.name}", error, trace=False)
        return not failure

    def _records(self) -> list[Record]:
        return [photo.record for photo in self._photos if photo.record is not None]

    def rows(self) -> list[list]:
        with self._lock:
            return batch.excel_rows(self._records(), self.input.name, self.settings["stk_from_antal"])

    def clipboard_text(self) -> str:
        """The result to copy; say so with ``mark_copied`` once it is."""
        return batch.clipboard_text(self.rows())

    def mark_copied(self) -> None:
        with self._lock:
            self.copied = True

    # ---- What a front end shows ---------------------------------------------

    def overview(self, changed: set[int] | None = None) -> dict:
        """The batch as plain data: what to do next and the photos - all of
        them, or the ``changed`` ones - and the sheet once it is finished."""
        with self._lock:
            numbers = range(len(self._photos)) if changed is None else sorted(changed)
            step = next_step(self._where_we_are())
            self._sequence += 1  # so an older overview that arrives late can be told apart
            return {
                "sequence": self._sequence,
                "name": self.input.name,
                "total": len(self._photos),
                "read": self._read,
                "reading": self._busy,
                "settled": self.settled,
                "step": asdict(step),
                "note": self.export_note,
                "saved": self.exported and not self.export_failure,
                "photos": [self._summary(number) for number in numbers],
                "sheet": self._sheet() if self.settled else None,
            }

    def _where_we_are(self) -> Batch:
        workers = max(1, min(OCR_WORKERS, len(self._photos)))
        statuses = [photo.status for photo in self._photos]
        return Batch(
            photos=len(self._photos),
            read=self._read,
            reading=self._busy,
            seconds_per_photo=(
                sum(self._durations) / len(self._durations) / workers if self._durations else None
            ),
            waiting=statuses.count(REVIEW),
            skipped=statuses.count(SKIPPED),
            rereading=0 if self._busy else statuses.count(READING),
            saves_excel=self.settings["save_excel"],
            saved_as=self.export_path.name if self.exported else "",
            saved_in=str(self.export_path.parent) if self.exported else "",
            failure=self.export_failure,
        )

    def _summary(self, number: int) -> dict:
        photo = self._photos[number]
        summary = {
            "id": number,
            "file": photo.path.name,
            "status": photo.status,
            "revision": photo.revision,
            "reading": photo.readings,
            "by_user": photo.by_user,
            "draft": photo.edit is not None and photo.edit.changed,
        }
        if photo.record is not None:
            question = review_question(photo.record.warnings, photo.record.label.part)
            summary |= {
                "fields": photo.record.editable_fields(),
                "layout": asdict(layout_of(photo.record)),
                "question": question.title if question else "",
            }
        return summary

    def _label(self, number: int) -> dict:
        photo = self._photos[number]
        if photo.edit is None:  # it was read again meanwhile
            return self._summary(number)
        record, edit = photo.record, photo.edit
        return self._summary(number) | {
            "fields": dict(edit.fields),
            "antal_counts": edit.antal_counts,
            "question": asdict(edit.question) if edit.question else None,
            "candidates": [
                {
                    **asdict(candidate),
                    "shown_price": format_combined_price(candidate.price, candidate.compare_price),
                }
                for candidate in edit.candidates
            ],
            "selected": edit.selected,
            "answer": asdict(edit.answer) if edit.answer else None,
            "own_words": list(edit.own_words),
            "part": edit.part,
            "box": record.label_box,
            "edited_photo": record.working_image is not None,
            "raw_text": record.raw_text,
            "url": edit.product_url,
        }

    def _sheet(self) -> dict:
        """The export as it is saved, with the photos behind each row."""
        rows = self.rows()
        groups = batch.item_groups(self._records())
        numbers = {id(photo.record): number for number, photo in enumerate(self._photos)}
        return {
            "columns": EXCEL_COLUMNS,
            "title": rows[0][0],
            "rows": [
                {
                    "cells": row,
                    "photos": [numbers[id(record)] for record in group],
                    # The one to look at: one that isn't checked, else the one the row is from
                    "opens": numbers[
                        id(next((r for r in group if r.warnings), None) or batch.main_record(group))
                    ],
                    "skipped": any(record.warnings for record in group),
                }
                for row, group in zip(rows[1:], groups, strict=True)
            ],
        }
