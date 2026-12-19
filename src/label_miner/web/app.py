"""The window, and the bridge between the page and the batch.

The page calls ``Api``'s methods (window.pywebview.api in static/bridge.js),
each on a thread of its own; what happens by itself - a photo is read, a label
is back from being read again - is sent to the page as "batch" messages. The
page holds no rules of its own: what it shows comes from BatchSession.
"""

import functools
import json
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote

import requests
import webview
from webview.dom import DOMEventHandler

from ..batch import NoPhotosError, PhotoInput, clean_up_old_extract_dirs, open_photos
from ..choices import load_choices, save_choices
from ..config import APP_VERSION, MANUAL_NAME, SHOP_URL, SUPPORTED_EXTENSIONS
from ..error_log import log_error, log_uncaught_errors
from ..ocr import create_ocr_engine
from ..photo_edit import PhotoEdit
from ..pipeline import LabelReader
from ..session import BatchSession, StaleLabelError
from ..settings import ALLOWED_VALUES, DEFAULTS, load_settings, save_settings
from ..shop import Shop
from ..system import IS_MAC, is_dark, open_file, show_appearance, show_in_folder, work_area
from ..util import DEBUG, REPO_ROOT, debug_log, resource_path
from .server import Server

# The window before the page is drawn: the page's own background (see
# static/label.css), so it doesn't flash white
BACKGROUND = {"dark": "#131516", "light": "#e4e7ea"}
SIZE, SMALLEST = (1200, 800), (960, 640)
# Changes are gathered for this long before the page is told: photos are read
# a few at a time, and one message with three is better than three
GATHER_SECONDS = 0.05


def answered(method):
    """Give the page an answer in any case: {"error": {title, message}} when
    the method couldn't do it, with a text for the user."""

    @functools.wraps(method)
    def call(self, *args):
        try:
            return method(self, *args)
        except NoPhotosError as error:
            return {"error": {"title": error.title, "message": str(error)}}
        except StaleLabelError as error:
            return {"error": {"title": "Labelen er ændret", "message": str(error), "stale": True}}
        except Exception as error:
            log_error(f"The window asked for {method.__name__}", error)
            return {"error": {"title": "Det gik galt", "message": str(error) or type(error).__name__}}

    return call


class Api:
    """What the page can ask for. Public methods only: pywebview gives the page
    everything that doesn't start with an underscore."""

    def __init__(self, paths=(), reader_factory=None):
        self._window = None
        self._settings = load_settings()
        self._choices = load_choices()
        self._server = Server(self._shown_photo, self._theme)
        self._reader_factory = reader_factory or self._make_reader
        self._reader = None
        self._engine = {"state": "loading", "message": ""}
        self._batch_number = 0
        self._session: BatchSession | None = None
        # Opened while the text recognition was still starting
        self._waiting: PhotoInput | None = None
        # Dropped while another batch wasn't finished: the user is asked first
        self._dropped: list[Path] = []
        self._start_paths = [Path(path) for path in paths]
        self._lock = threading.RLock()
        self._changed: set[int] = set()
        self._news = threading.Event()
        self._closing = False
        self._asked_to_close = float("-inf")

    # ---- Starting -----------------------------------------------------------

    @staticmethod
    def _make_reader() -> LabelReader:
        return LabelReader(create_ocr_engine(), Shop(requests.Session()))

    def _run_in_background(self) -> None:
        for work in (self._load, self._tell_page, clean_up_old_extract_dirs):
            threading.Thread(target=work, daemon=True).start()

    def _load(self) -> None:
        self._engine = {"state": "loading", "message": ""}
        try:
            reader = self._reader_factory()
        except Exception as error:
            log_error("Starting the text recognition", error)
            self._engine = {"state": "failed", "message": str(error)}
        else:
            with self._lock:
                self._reader = reader
                self._engine = {"state": "ready", "message": ""}
                waiting, self._waiting = self._waiting, None
            if waiting is not None:
                self._start(waiting)
        self._send("engine", self._engine)

    @answered
    def hello(self) -> dict:
        """The page is ready: everything it needs to begin."""
        paths, self._start_paths = self._start_paths, []
        problem = None
        if paths:  # dropped on the program's icon, or opened with it
            try:
                self._begin(paths)
            except NoPhotosError as error:
                problem = {"title": error.title, "message": str(error)}
        return {
            "version": APP_VERSION,
            "mac": IS_MAC,
            "settings": self._settings,
            "remembered": len(self._choices),
            "engine": self._engine,
            "photos": f"photo/{self._server.secret}",
            "problem": problem,
            **self._state(),
        }

    @answered
    def load_again(self) -> dict:
        threading.Thread(target=self._load, daemon=True).start()
        return {}

    def _state(self) -> dict:
        with self._lock:
            session, waiting = self._session, self._waiting
            number = self._batch_number
        return {
            "batch_number": number,
            "batch": session.overview() if session else None,
            "waiting": {"name": waiting.name, "photos": len(waiting.photos)} if waiting else None,
        }

    # ---- Telling the page ---------------------------------------------------

    def _send(self, kind: str, content) -> None:
        if self._window is None or self._closing:
            return
        try:
            self._window.run_js(f"window.labelMiner?.receive({json.dumps(kind)}, {json.dumps(content)})")
        except Exception as error:  # the window is closing, or not there yet
            debug_log(f"Could not tell the page {kind}: {error!r}")

    def _notify(self, session: BatchSession, changed: set[int]) -> None:
        with self._lock:
            if session is self._session:
                self._changed |= changed
        self._news.set()

    def _tell_page(self) -> None:
        """One thread sends every change, as the batch is when it is sent: a
        message can't overtake a newer one."""
        while not self._closing:
            self._news.wait()
            time.sleep(GATHER_SECONDS)
            self._news.clear()
            with self._lock:
                changed, self._changed = self._changed, set()
                session, number = self._session, self._batch_number
            if session is not None:
                self._send("batch", {"batch_number": number, "batch": session.overview(changed)})

    # ---- Choosing photos ----------------------------------------------------

    @answered
    def choose_photos(self) -> dict:
        patterns = ";".join(f"*{extension}" for extension in sorted(SUPPORTED_EXTENSIONS))
        chosen = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=True,
            file_types=(f"Billeder og ZIP ({patterns};*.zip)", "Alle filer (*.*)"),
        )
        return self._begin(chosen) if chosen else {}

    @answered
    def choose_folder_of_photos(self) -> dict:
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return self._begin(chosen) if chosen else {}

    def _on_drop(self, event) -> None:
        files = (event.get("dataTransfer") or {}).get("files") or []
        paths = [Path(file["pywebviewFullPath"]) for file in files if file.get("pywebviewFullPath")]
        if not paths:
            problem = {"title": "Kunne ikke åbne det", "message": "Brug »Vælg billeder…« i stedet."}
            self._send("problem", problem if files else {"title": "", "message": ""})
            return
        with self._lock:
            session = self._session
        if session is not None and session.unsaved:
            self._dropped = paths
            self._send("ask_start_over", self._unsaved(session))
            return
        try:
            self._send("started", self._begin(paths))
        except NoPhotosError as error:
            self._send("problem", {"title": error.title, "message": str(error)})

    def _begin(self, paths) -> dict:
        """Start on the photos - or as soon as the text recognition is ready.
        The batch there was is closed, but not until the new one could be
        opened."""
        self._send("opening", {})
        photos = open_photos([Path(path) for path in paths])
        with self._lock:
            ready = self._reader is not None
            if not ready:
                replaced, self._waiting = self._waiting, photos
        if ready:
            self._start(photos)
        elif replaced is not None:
            replaced.clean_up()
        return self._state()

    def _start(self, photos: PhotoInput) -> None:
        session = BatchSession(self._reader, photos, self._settings, self._choices)
        session.notify = functools.partial(self._notify, session)
        with self._lock:
            old, self._session = self._session, session
            self._batch_number += 1
            self._changed = set()
        if old is not None:
            old.close()
        session.start()
        self._send("started", self._state())

    @staticmethod
    def _unsaved(session: BatchSession) -> dict:
        return {"name": session.input.name, "settled": session.settled}

    @answered
    def start_over(self, sure: bool = False) -> dict:
        """Leave the batch, for other photos. {"ask": ...} when that would lose
        something and the user hasn't said it is fine."""
        with self._lock:
            session = self._session
            if session is not None and session.unsaved and not sure:
                return {"ask": self._unsaved(session)}
            self._session = None
            dropped, self._dropped = self._dropped, []
        if session is not None:
            session.close()
        return self._begin(dropped) if dropped else self._state()

    @answered
    def forget_dropped(self) -> dict:
        self._dropped = []
        return {}

    # ---- One label ----------------------------------------------------------

    def _current(self, batch_number: int) -> BatchSession:
        with self._lock:
            if self._session is None or batch_number != self._batch_number:
                raise StaleLabelError("Der er begyndt på nogle andre billeder.")
            return self._session

    @answered
    def open_label(self, batch: int, number: int) -> dict:
        return self._current(batch).open(number)

    @answered
    def keep(self, batch: int, number: int, fields: dict) -> dict:
        self._current(batch).keep(number, fields)
        return {}

    @answered
    def pick(self, batch: int, number: int, index: int, fields: dict) -> dict:
        return self._current(batch).pick(number, index, fields)

    @answered
    def search(self, batch: int, number: int, text: str, fields: dict) -> dict:
        return self._current(batch).search(number, text, fields)

    @answered
    def approve(self, batch: int, number: int, revision: int, fields: dict, confirmed: list) -> dict:
        return self._current(batch).approve(number, revision, fields, tuple(confirmed))

    @answered
    def skip(self, batch: int, number: int, fields: dict) -> dict:
        self._current(batch).skip(number, fields)
        return {}

    @answered
    def reread(self, batch: int, number: int, edit: dict) -> dict:
        self._current(batch).reread(number, PhotoEdit.from_dict(edit))
        return {}

    @answered
    def open_product(self, url: str) -> dict:
        """A product's page on the webshop, in the user's own browser."""
        if url.startswith(f"{SHOP_URL}/"):
            webbrowser.open(url)
        return {}

    @answered
    def search_in_browser(self, text: str) -> dict:
        """The webshop's own search, in the user's own browser."""
        text = text.strip()
        webbrowser.open(f"{SHOP_URL}/search?q={quote(text)}" if text else SHOP_URL)
        return {}

    def _shown_photo(self, batch: int, number: int, from_original: bool):
        try:
            return self._current(batch).shown_photo(number, from_original)
        except StaleLabelError as error:
            raise LookupError from error

    # ---- The result ---------------------------------------------------------

    @answered
    def save(self, batch: int) -> dict:
        return {"saved": self._current(batch).save()}

    @answered
    def result_text(self, batch: int) -> dict:
        return {"text": self._current(batch).clipboard_text()}

    @answered
    def result_copied(self, batch: int) -> dict:
        self._current(batch).mark_copied()
        return {}

    @answered
    def open_excel(self, batch: int) -> dict:
        open_file(self._current(batch).export_path)
        return {}

    @answered
    def show_excel(self, batch: int) -> dict:
        show_in_folder(self._current(batch).export_path)
        return {}

    # ---- Settings and help --------------------------------------------------

    @answered
    def change_setting(self, key: str, value) -> dict:
        """Saved at once. A batch that is begun keeps the settings it has."""
        if not isinstance(value, type(DEFAULTS[key])) or value not in ALLOWED_VALUES.get(key, {value}):
            raise ValueError(f"{key}: {value!r}")
        self._settings = {**self._settings, key: value}
        save_settings(self._settings)
        if key == "appearance":
            self._show_appearance()
        return self._settings

    def _theme(self) -> str:
        """The look the setting "appearance" means right now."""
        appearance = self._settings["appearance"]
        if appearance == "system":
            return "dark" if is_dark() else "light"
        return appearance

    def _show_appearance(self) -> None:
        try:
            show_appearance(self._window, self._settings["appearance"])
        except Exception as error:  # only the frame around the page
            debug_log(f"The window's frame keeps its look: {error!r}")

    @answered
    def remembered_choices(self) -> dict:
        return {"remembered": len(self._choices)}

    @answered
    def forget_choices(self) -> dict:
        """Every product remembered for a label (see choices.py)."""
        self._choices.clear()  # the batch that is open has the same dict
        save_choices(self._choices)
        return self.remembered_choices()

    @answered
    def choose_export_folder(self) -> dict:
        chosen = self._window.create_file_dialog(
            webview.FileDialog.FOLDER, directory=self._settings["export_folder"]
        )
        return self.change_setting("export_folder", str(chosen[0])) if chosen else self._settings

    @answered
    def open_manual(self) -> dict:
        manual = resource_path(MANUAL_NAME)
        open_file(manual if manual.exists() else REPO_ROOT / "docs" / MANUAL_NAME)
        return {}

    @answered
    def report(self, text: str) -> dict:
        """An error in the page itself, for the log."""
        log_error(f"The page: {str(text)[:2000]}")
        return {}

    # ---- The window ---------------------------------------------------------

    def _on_closing(self):
        """Ask before work is lost. Closing it again within ten seconds does
        close it: a page that doesn't answer mustn't keep the window open."""
        session = self._session
        asked_already = time.monotonic() - self._asked_to_close < 10
        if session is not None and session.unsaved and not self._closing and not asked_already:
            self._asked_to_close = time.monotonic()
            # Not from here: the page can't answer before this has returned
            question = ("ask_close", self._unsaved(session))
            threading.Thread(target=self._send, args=question, daemon=True).start()
            return False
        self._closing = True
        if session is not None:
            session.close()
        return True

    @answered
    def close(self) -> dict:
        """The user said yes to closing."""
        self._closing = True
        self._window.destroy()
        return {}

    def _on_loaded(self) -> None:
        if self._settings["appearance"] != "system":
            self._show_appearance()
        self._window.dom.document.events.drop += DOMEventHandler(self._on_drop, prevent_default=True)


def menu(api: Api) -> list:
    """The Mac's menu bar; Windows programs like this one have none. pywebview
    adds the app's own menu, Rediger and Vis."""
    from webview.menu import Menu, MenuAction, MenuSeparator

    def command(title, name):
        return MenuAction(title, lambda: api._send("command", name))

    return [
        Menu(
            "Arkiv",
            [
                command("Vælg billeder eller ZIP-fil…", "choose"),
                command("Vælg mappe…", "choose_folder"),
                MenuSeparator(),
                command("Åbn Excel-filen", "open_excel"),
                command("Kopiér resultat", "copy"),
                MenuSeparator(),
                command("Indstillinger…", "settings"),
            ],
        ),
        Menu(
            "Label",
            [
                command("Godkend", "approve"),
                command("Spring over", "skip"),
                MenuSeparator(),
                command("Drej til venstre", "turn_left"),
                command("Drej til højre", "turn_right"),
                command("Hele billedet", "whole_photo"),
                command("Læs billedet igen", "reread"),
            ],
        ),
        Menu("Hjælp", [command("Vejledning", "manual")]),
    ]


# pywebview's own words, where the system shows them
DANISH = {
    "global.quitConfirmation": "Vil du lukke Label Miner?",
    "global.ok": "OK",
    "global.quit": "Luk",
    "global.cancel": "Annuller",
    "global.saveFile": "Gem fil",
    "cocoa.menu.about": "Om",
    "cocoa.menu.services": "Tjenester",
    "cocoa.menu.view": "Vis",
    "cocoa.menu.edit": "Rediger",
    "cocoa.menu.hide": "Skjul",
    "cocoa.menu.hideOthers": "Skjul andre",
    "cocoa.menu.showAll": "Vis alle",
    "cocoa.menu.quit": "Slut",
    "cocoa.menu.fullscreen": "Brug fuld skærm",
    "cocoa.menu.cut": "Klip",
    "cocoa.menu.copy": "Kopiér",
    "cocoa.menu.paste": "Sæt ind",
    "cocoa.menu.selectAll": "Vælg alle",
    "windows.fileFilter.allFiles": "Alle filer",
    "windows.fileFilter.otherFiles": "Andre filer",
}


def fitted(size: tuple[int, int], area: tuple[int, int] | None) -> tuple[int, int]:
    """As large as ``size``, but no larger than the screen has room for: the
    buttons are at the bottom of the window."""
    return (min(size[0], area[0]), min(size[1], area[1])) if area else size


def main() -> None:
    log_uncaught_errors()
    area = work_area()
    width, height = fitted(SIZE, area)
    api = Api([argument for argument in sys.argv[1:] if not argument.startswith("--")])
    api._window = webview.create_window(
        "Label Miner",
        url=api._server,
        js_api=api,
        width=width,
        height=height,
        min_size=fitted(SMALLEST, area),
        background_color=BACKGROUND[api._theme()],
        text_select=True,
    )
    api._window.events.closing += api._on_closing
    api._window.events.loaded += api._on_loaded
    icon = None if IS_MAC else str(resource_path("label_miner.ico"))
    webview.start(
        api._run_in_background,
        localization=DANISH,
        menu=menu(api) if IS_MAC else [],
        icon=icon,
        debug=DEBUG,
    )
