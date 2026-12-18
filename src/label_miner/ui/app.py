"""The main window: loading, choosing photos, the batch being read, and the export."""

import json
import queue
import shutil
import sys
import threading
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, replace
from pathlib import Path
from tkinter import filedialog, ttk

import requests
from requests.adapters import HTTPAdapter

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:  # optional: drag and drop
    DND_FILES = None
    TkinterDnD = None
from ..batch import (
    clean_up_old_extract_dirs,
    clipboard_text,
    derive_source_folder,
    excel_rows,
    export_directory,
    load_images_from_zip,
    save_excel,
    unique_export_path,
)
from ..choices import load_choices, remember_choice, save_choices
from ..config import APP_VERSION, OCR_WORKERS, SUPPORTED_EXTENSIONS
from ..ocr import create_ocr_engine, remove_temporary_files, save_temporary_png
from ..pipeline import extract_label, look_up_again
from ..records import Record
from ..review import warning_messages
from ..settings import load_settings
from ..shop import forget_failure
from ..system import IS_MAC, open_file
from ..util import debug_log
from .dialogs import ask, tell
from .menu_bar import MenuBar
from .next_step import Batch, count_of, next_step
from .results_list import ResultsList
from .review_window import ReviewWindow
from .settings_page import SettingsPage
from .theme import (
    DARK,
    IconButton,
    accent_button_style,
    apply_theme,
    center_window,
    look,
    open_manual,
    palette,
    set_window_icon,
    wrap_to_width,
)

ROW_HINT = "Dobbeltklik på en række for at rette den."


class LabelMinerApp:
    def __init__(self, root, theme_applied=True):
        self.root = root
        self.root.title(f"Label Miner {APP_VERSION}")
        center_window(self.root, 1000, 660, 760, 480)
        set_window_icon(self.root)

        self.theme_applied = theme_applied
        self.files = []
        self.records = []
        self.ocr_engine = None
        self.http_session = requests.Session()
        # Room for every OCR worker's webshop requests at once; requests'
        # default pool of 10 connections would quietly make them wait.
        adapter = HTTPAdapter(pool_maxsize=max(OCR_WORKERS * 2, 10))
        self.http_session.mount("https://", adapter)
        self.http_session.mount("http://", adapter)
        self.price_cache = {}
        self.price_cache_lock = threading.Lock()
        # Product photos for the review window's suggestion cards, by URL
        self.thumbnail_cache = {}
        self.processing = False
        self.source_folder_name = ""
        self.export_dir = None
        self.exported = False
        self.export_path = None
        self.export_failure = ""  # why the last save failed, in Danish
        self.copied = False
        self.temp_extract_dirs = []
        self.review_queue = queue.Queue()
        self.review_window = None
        # Tracks standalone editors opened via open_record, keyed by
        # id(record) - lets a second double-click on the same row (e.g.
        # while a "Læs billedet igen" it just kicked off is still running in
        # the background, see _retry_finished) bring the existing editor
        # forward instead of opening a second one that could race the first
        # (or the in-flight retry thread) writing to the same record.
        self.open_standalone_windows = {}
        self.review_total = 0
        self.review_completed = 0
        self.photos_read = 0
        self.read_durations = []
        self.rereading = 0  # photos being read again in the background
        self.shown_step = None  # see _show_next_step

        self.status = tk.StringVar(value="Starter tekstgenkendelsen…")
        # Kept between runs (see settings.py and choices.py). The worker
        # threads read the settings from this dict, never from the window.
        self.settings = load_settings()
        self.choices = load_choices()
        # Photos opened with the program before it was ready for them
        self.startup_paths = [arg for arg in sys.argv[1:] if not arg.startswith("--") and Path(arg).exists()]

        # The window shows one "screen" at a time: a boot screen while the
        # OCR models load, a select screen with one big button (and the
        # settings behind it), and the work screen while photos are processed
        # - rather than one crowded window with unexplained disabled controls.
        self.screen_container = ttk.Frame(root, padding=24)
        self.screen_container.pack(fill="both", expand=True)

        self._build_boot_screen()
        self._build_select_screen()
        self._build_work_screen()
        self.settings_page = None  # built when first opened
        self.root.bind("<Escape>", lambda event: self.close_settings(), add="+")
        if IS_MAC:
            # Photos dropped on the program's icon arrive as an event on a Mac,
            # not as arguments; and Cmd+Q must clean up like closing the window
            self.root.createcommand("::tk::mac::OpenDocument", self._opened_with)
            self.root.createcommand("::tk::mac::Quit", self.on_close)
            MenuBar(self)
        self._show_screen(self.boot_frame)

        self.root.after(100, self._poll)
        self.boot_progress.start(50)
        threading.Thread(target=self.load_ocr_engine, daemon=True).start()
        threading.Thread(target=self._clean_up_old_extract_dirs, daemon=True).start()

    def _clean_up_old_extract_dirs(self):
        try:
            for folder in clean_up_old_extract_dirs():
                debug_log(f"Removed leftover temp folder {folder}")
        except Exception as error:
            debug_log(f"Cleaning up old temp folders failed: {error!r}")

    # ---- Screens ------------------------------------------------------------

    def _show_screen(self, screen):
        self.screen = screen  # the one shown, or about to be: Tk only draws it in a moment
        for other in self.screen_container.winfo_children():
            if other is not screen:
                other.pack_forget()
        screen.pack(fill="both", expand=True)

    def _build_boot_screen(self):
        self.boot_frame = ttk.Frame(self.screen_container)
        center = ttk.Frame(self.boot_frame)
        center.pack(expand=True)
        ttk.Label(center, text="Label Miner", style="Display.TLabel").pack(pady=(0, 24))
        if not self.theme_applied:
            ttk.Label(
                center,
                text=(
                    "Tip: kør »pip install sv-ttk«, og genstart for det "
                    "moderne udseende – det er ikke installeret lige nu."
                ),
                style="Warning.TLabel",
                wraplength=380,
                justify="center",
            ).pack(pady=(0, 16))
        self.boot_progress = ttk.Progressbar(center, mode="indeterminate", length=280)
        self.boot_progress.pack()
        ttk.Label(center, textvariable=self.status, style="Muted.TLabel").pack(pady=(12, 0))
        self.boot_problem = ttk.Label(center, wraplength=460, justify="center")
        # Only shown if loading fails, so a broken OCR install doesn't leave
        # the user staring at a spinner that will never finish
        self.boot_retry_button = ttk.Button(center, text="Prøv igen", command=self._retry_load_ocr_engine)

    def _build_select_screen(self):
        self.select_frame = ttk.Frame(self.screen_container)
        bar = ttk.Frame(self.select_frame)
        bar.pack(fill="x")
        # The settings are chosen before a batch starts: only on this screen,
        # as the batch is read and exported with them
        self.settings_button = IconButton(bar, "", "⚙", 15, command=self.open_settings)
        self.settings_button.pack(side="left")
        self.start_help_button = ttk.Button(bar, text="?  Hjælp", command=lambda: open_manual(self.root))
        self.start_help_button.pack(side="right")

        # The whole area takes a drop, and lights up when files are held over it
        self.drop_area = tk.Frame(self.select_frame, highlightthickness=2)
        self.drop_area.pack(fill="both", expand=True, pady=(16, 0))
        center = ttk.Frame(self.drop_area)
        center.place(relx=0.5, rely=0.46, anchor="center")
        ttk.Label(center, text="Label Miner", style="Display.TLabel").pack()
        ttk.Label(
            center,
            text="Læser varelabels på billeder og finder varerne på hjemmesiden.",
            style="Muted.TLabel",
        ).pack(pady=(4, 28))
        self.select_button = ttk.Button(
            center,
            text="Vælg billeder eller ZIP-fil",
            command=self._select_images,
            style="Big." + accent_button_style(),
        )
        self.select_button.pack()
        self.drop_hint = ttk.Label(center, style="Muted.TLabel")
        self.drop_hint.pack(pady=(14, 0))
        self._drop_highlight(False)
        self.drop_area.bind("<<ThemeChanged>>", lambda event: self._drop_highlight(False), add="+")
        if DND_FILES is None or not hasattr(self.root, "drop_target_register"):
            self.drop_hint.configure(text="")
            return
        for widget in (self.select_frame, self.drop_area, center, *center.winfo_children()):
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<DropEnter>>", lambda event: self._drop_highlight(True, event))
            widget.dnd_bind("<<DropLeave>>", lambda event: self._drop_highlight(False, event))
            widget.dnd_bind("<<Drop>>", self._handle_dropped_files)

    def _drop_highlight(self, held_over, event=None):
        colors = palette(self.root)
        self.drop_area.configure(
            background=colors.background,
            highlightbackground=colors.accent if held_over else colors.card,
        )
        self.drop_hint.configure(
            text="Slip for at læse billederne" if held_over else "eller træk dem ind i vinduet"
        )
        return event.action if event is not None else None  # tkinterdnd2 wants the action back

    def open_settings(self):
        """The ⚙ button. Returns the page."""
        if self.settings_page is None:
            self.settings_page = SettingsPage(
                self.screen_container,
                self.settings,
                self.choices,
                on_appearance=lambda: apply_theme(self.root, self.settings["appearance"]),
                on_close=self.close_settings,
            )
        self.settings_page.refresh()
        self._show_screen(self.settings_page)
        self.settings_page.focus_set()
        return self.settings_page

    def show_settings(self):
        """From the menu bar, on whichever screen the user is."""
        if self.screen is self.select_frame:
            self.open_settings()
        elif self.screen is self.work_frame:
            tell(
                self.root,
                "Indstillingerne ændres på startskærmen",
                "Disse billeder læses med de indstillinger, der var valgt, da du startede.",
            )

    def close_settings(self):
        """Back from the settings page to the start screen."""
        if self.settings_open:
            self._show_screen(self.select_frame)

    @property
    def settings_open(self):
        return self.settings_page is not None and self.screen is self.settings_page

    def _build_work_screen(self):
        self.work_frame = ttk.Frame(self.screen_container)
        header = ttk.Frame(self.work_frame)
        header.pack(fill="x")
        self.batch_title = ttk.Label(header, style="Title.TLabel")
        self.batch_title.pack(side="left")
        self.batch_size = ttk.Label(header, style="Muted.TLabel")
        self.batch_size.pack(side="left", anchor="s", padx=(10, 0), pady=(0, 4))
        self.help_button = ttk.Button(header, text="?  Hjælp", command=lambda: open_manual(self.root))
        self.help_button.pack(side="right")

        # Always the same place to look: how far the batch is, and what to do
        # next (see next_step.py). The button for it is right there.
        self.step_panel = ttk.Frame(self.work_frame, style="Panel.TFrame", padding=(16, 14))
        self.step_panel.pack(fill="x", pady=(16, 0))
        self.step_panel.columnconfigure(0, weight=1)
        self.step_title = ttk.Label(self.step_panel, style="Panel.Heading.TLabel")
        self.step_title.grid(row=0, column=0, sticky="sew")
        self.step_detail = ttk.Label(self.step_panel, style="Panel.Muted.TLabel")
        self.step_detail.grid(row=1, column=0, sticky="new", pady=(2, 0))
        for label in (self.step_title, self.step_detail):
            wrap_to_width(label)
        self.step_actions = ttk.Frame(self.step_panel, style="Panel.TFrame")
        self.step_actions.grid(row=0, column=1, rowspan=2, sticky="e", padx=(16, 0))
        self.review_button = ttk.Button(self.step_actions, command=self.open_review)
        self.copy_button = ttk.Button(self.step_actions, text="Kopiér resultat", command=self._copy_result)
        self.open_button = ttk.Button(self.step_actions, text="Åbn Excel-filen", command=self._open_excel)
        self.save_button = ttk.Button(self.step_actions, text="Gem igen", command=self.auto_export_excel)
        self.again_button = ttk.Button(self.step_actions, text="Læs flere billeder", command=self.new_batch)
        self.step_buttons = {
            "review": self.review_button,
            "copy": self.copy_button,
            "open": self.open_button,
            "save": self.save_button,
            "again": self.again_button,
        }
        self.progress = ttk.Progressbar(self.step_panel, mode="determinate")
        self.progress.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        # Packed before the list, so a small window takes the room from the list
        ttk.Label(self.work_frame, textvariable=self.status, style="Muted.TLabel").pack(
            side="bottom", anchor="w", pady=(10, 0)
        )
        self.results = ResultsList(self.work_frame, on_open=self.open_record)
        self.results.pack(fill="both", expand=True, pady=(16, 0))

    # ---- Loading the OCR engine ---------------------------------------------

    def load_ocr_engine(self):
        """Background thread: load the OCR models (takes a few seconds)."""
        try:
            self.ocr_engine = create_ocr_engine()
        except Exception as error:
            self.root.after(0, self._loading_failed, error)
            return
        self.root.after(0, self.ocr_engine_ready)

    def ocr_engine_ready(self):
        self.boot_progress.stop()
        self._show_screen(self.select_frame)
        # Photos or a zip dropped onto the program's icon (or opened with it):
        # start on them right away, as if they'd been picked in the file dialog
        paths, self.startup_paths = self.startup_paths, []
        if paths:
            self.begin_processing(paths)

    def _opened_with(self, *paths):
        """Mac: photos were dropped on the program's icon, or opened with it."""
        if self.screen is self.boot_frame or self.ocr_engine is None:
            self.startup_paths += paths
        elif self.root.grab_current() is not None:
            return  # a question is waiting for its answer
        elif self._back_to_start():
            self.begin_processing(paths)
        elif not self.can("again"):
            tell(
                self.root,
                "Gør disse billeder færdige først",
                "Når alle labels er gennemset, kan du læse flere billeder.",
            )

    def _back_to_start(self):
        """To the start screen, ready for other photos, when the batch is
        finished or there is none. False if it isn't, or the user stays."""
        if self.can("again"):
            self.new_batch()
        return self.screen is self.select_frame or self.settings_open

    def _loading_failed(self, error):
        self.boot_progress.stop()
        self.status.set("Label Miner kan ikke læse labels lige nu.")
        debug_log(f"Loading the OCR models failed: {error!r}")
        self.boot_problem.configure(
            text=f"Prøv igen. Hjælper det ikke, så installér Label Miner igen.\n\nFejlen var: {error}"
        )
        self.boot_problem.pack(pady=(16, 0))
        self.boot_retry_button.pack(pady=(16, 0))

    def _retry_load_ocr_engine(self):
        self.boot_retry_button.pack_forget()
        self.boot_problem.pack_forget()
        self.status.set("Starter tekstgenkendelsen…")
        self.boot_progress.start(50)
        threading.Thread(target=self.load_ocr_engine, daemon=True).start()

    # ---- Remembered choices -------------------------------------------------

    @property
    def active_choices(self):
        """The remembered choices to suggest from - none while "Husk valgte
        varer" is off. Read by the worker threads, so from the settings dict,
        not a Tk variable."""
        return self.choices if self.settings["remember_choices"] else None

    def remember_choice(self, mk_varenummer, varenavn, candidate):
        """The user approved a label with this webshop product picked: offer
        it first next time (see choices.py) - unless "Husk valgte varer" is
        off. Runs on the main thread; the workers only read the dict."""
        if not self.settings["remember_choices"]:
            return
        if remember_choice(self.choices, mk_varenummer, varenavn, candidate):
            save_choices(self.choices)

    # ---- Choosing photos ----------------------------------------------------

    def can_choose_photos(self):
        return self.screen is self.select_frame or self.settings_open or self.can("again")

    def choose_photos(self):
        """From the menu bar, on whichever screen the user is."""
        if self._back_to_start():
            # Not until the menu is closed and the start screen is drawn
            self.root.after(100, self._select_images)

    def _select_images(self):
        image_patterns = [f"*{ext}" for ext in sorted(SUPPORTED_EXTENSIONS)]
        selected = filedialog.askopenfilenames(
            parent=self.root,
            title="Vælg billeder eller en ZIP-fil",
            filetypes=[
                ("Billeder og ZIP", " ".join(image_patterns + ["*.zip"])),
                ("ZIP-fil", "*.zip"),
                ("Billeder", " ".join(image_patterns)),
                ("Alle filer", "*.*"),
            ],
        )
        if not selected:
            return
        self.begin_processing(selected)

    def _handle_dropped_files(self, event):
        self._drop_highlight(False)
        paths = self.root.tk.splitlist(event.data)
        self.root.after_idle(self.begin_processing, paths)  # not while the drop is still going on
        return event.action

    def begin_processing(self, paths):
        """Entry point shared by the file dialog and drag-and-drop. Only a
        non-empty, actually-supported selection consumes the select screen -
        cancelling the dialog or dropping something unsupported leaves the
        start screen as it was."""
        paths = [Path(p) for p in paths]
        zip_paths = [path for path in paths if path.suffix.lower() == ".zip"]

        if zip_paths:
            if len(zip_paths) > 1:
                tell(self.root, "Flere ZIP-filer", "Der blev valgt flere ZIP-filer. Kun den første bruges.")
            zip_path = zip_paths[0]
            self.root.configure(cursor="watch")
            self.root.update_idletasks()
            try:
                files, extract_dir = load_images_from_zip(zip_path)
            except Exception as error:
                tell(self.root, "Kunne ikke åbne ZIP-filen", str(error))
                return
            finally:
                self.root.configure(cursor="")
            self.temp_extract_dirs.append(extract_dir)
            if not files:
                tell(
                    self.root,
                    "Ingen billeder fundet",
                    "Der er ingen billeder i ZIP-filen, som programmet kan læse.",
                )
                return
            folder_name, export_dir = derive_source_folder(
                files, extraction_root=extract_dir, zip_path=zip_path
            )
        else:
            files = [path for path in paths if path.suffix.lower() in SUPPORTED_EXTENSIONS]
            if not files:
                if paths:
                    tell(
                        self.root,
                        "Ingen billeder fundet",
                        "Ingen af filerne er billeder, programmet kan læse.",
                    )
                return
            folder_name, export_dir = derive_source_folder(files)

        self.files = files
        self.source_folder_name = folder_name
        self.export_dir = export_dir
        self._start_processing()

    def new_batch(self):
        """ "Læs flere billeder": back to the start screen for the next
        delivery. The finished one is saved or copied by now - asks first if
        it is neither."""
        if self.rereading or self.open_standalone_windows:
            self.status.set("Luk først den label, der er åben.")
            return
        saved = self.exported and not self.export_failure
        if (
            not saved
            and not self.copied
            and not ask(
                self.root,
                "Resultatet er ikke gemt",
                "Det er hverken gemt eller kopieret, og det forsvinder, når du læser flere billeder.",
                "Læs flere billeder",
            )
        ):
            return
        if self.review_window is not None:
            # Made again when needed, as the look may be switched meanwhile
            self.review_window.window.destroy()
            self.review_window = None
        self._show_screen(self.select_frame)

    # ---- Reading a batch ----------------------------------------------------

    def _start_processing(self):
        if not self.files or self.ocr_engine is None or self.processing:
            return
        self.processing = True
        self.records = []
        self.exported = False
        self.export_path = None
        self.export_failure = ""
        self.copied = False
        self.review_total = 0
        self.review_completed = 0
        self.photos_read = 0
        self.read_durations = []
        self.shown_step = None
        self.batch_title.configure(text=self.source_folder_name)
        self.batch_size.configure(text=count_of(len(self.files), "billede", "billeder"))
        self.results.start(self.files)
        self.status.set(ROW_HINT)
        # Moving back and forth until the first photo is read. Slowly: Tk's
        # own pace makes it flicker.
        self.progress.configure(mode="indeterminate", value=0, maximum=len(self.files))
        self.progress.start(50)
        self._show_screen(self.work_frame)
        self._show_next_step()
        threading.Thread(target=self._process_in_background, daemon=True).start()

    def _extract_one(self, path):
        """Runs on a worker thread (see _process_in_background). Exceptions
        are caught here rather than left in the future, so one bad photo
        can't stop the rest of the batch."""
        started_at = time.perf_counter()
        try:
            record = extract_label(
                self.ocr_engine,
                path,
                self.http_session,
                self.price_cache,
                self.price_cache_lock,
                self.active_choices,
                self.settings["shop_lookup"],
                self.settings["stk_from_antal"],
            )
        except Exception as error:
            record = Record(path, warnings=[("error", f"Behandling af billedet fejlede: {error}")])
        duration = time.perf_counter() - started_at
        return record, duration

    @staticmethod
    def _debug_log_record(record, title):
        debug_log(f"\n===== {title} =====")
        debug_log("RAW TEXT")
        debug_log(record.raw_text or "<empty>")
        debug_log("PARSED LABEL")
        fields = {**asdict(record.label), "price": record.price, "url": record.url}
        debug_log(json.dumps(fields, indent=2, ensure_ascii=False))
        for warning in warning_messages(record.warnings):
            debug_log(f"Advarsel: {warning}")

    def _process_in_background(self):
        """Runs up to OCR_WORKERS images through _extract_one at once
        (see that constant's comment for why this is safe/worthwhile).
        This method itself stays the single thread that ever appends to
        self.records / self.review_queue or increments review_total, so
        those aren't touched concurrently even though the OCR/lookup work
        behind each future is. self.records is pre-sized and filled by
        original file position rather than completion order, so a retry
        or the exported Excel still reflect the batch in the order the
        photos were selected, regardless of which finished OCR first."""
        try:
            self.records = [None] * len(self.files)
            worker_count = max(1, min(OCR_WORKERS, len(self.files)))
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                futures = {
                    executor.submit(self._extract_one, path): (position, path)
                    for position, path in enumerate(self.files)
                }
                for future in as_completed(futures):
                    position, path = futures[future]
                    record, duration = future.result()
                    self._debug_log_record(record, path.name)
                    # True while a record is sitting in review_queue
                    # waiting for (or actively going through) the live
                    # review popup - open_record never opens a
                    # standalone editor for one of these, so a
                    # row can't be resolved twice (once through each
                    # window) and double-count review_completed.
                    record.review_pending = bool(record.warnings)
                    self.records[position] = record
                    if record.warnings:
                        self.review_total += 1
                        self.review_queue.put(record)
                    self.root.after(0, self._show_result, record, duration)
            self._look_up_failed_again()
        except Exception as error:
            self.root.after(0, self._processing_failed, error)
        else:
            self.root.after(0, self._processing_finished)

    def _look_up_failed_again(self):
        """Background thread, once every photo is read: try the labels the
        webshop didn't answer for once more, so a short break in the
        connection doesn't leave the user to search for each of them."""
        failed = [record for record in self.records if record.lookup_failed]
        if not failed:
            return
        self.root.after(0, self.status.set, "Søger igen efter de varer, hjemmesiden ikke svarede på…")
        forget_failure(self.price_cache, self.price_cache_lock)
        for record in failed:
            label = replace(record.label)
            reading = look_up_again(
                record, self.http_session, self.price_cache, self.price_cache_lock, self.active_choices
            )
            if reading.lookup_failed:
                return  # still no answer: the rest would fail the same way
            self.root.after(0, self._take_second_lookup, record, label, reading)

    def _take_second_lookup(self, record, label, reading):
        """Main thread: use a second lookup's answer - unless the user has
        got to the record meanwhile (it is open, or its fields were changed)."""
        with self.review_queue.mutex:
            waiting = any(queued is record for queued in self.review_queue.queue)
            if not waiting or not record.lookup_failed or record.label != label:
                return
            record.take_reading(reading)
            if not record.warnings:
                others = [queued for queued in self.review_queue.queue if queued is not record]
                self.review_queue.queue.clear()
                self.review_queue.queue.extend(others)
        if not record.warnings:
            record.review_pending = False
            self.review_completed += 1
        self._debug_log_record(record, f"{record.path.name} LOOKED UP AGAIN")
        self.upsert_result_row(record)

    def _show_result(self, record, duration):
        if not self.photos_read:
            self.progress.stop()
            self.progress.configure(mode="determinate")
        self.photos_read += 1
        self.read_durations.append(duration)
        self.progress.configure(value=self.photos_read)
        self.upsert_result_row(record)
        self._show_next_step()

    def upsert_result_row(self, record):
        self.results.show(record)

    def _processing_finished(self):
        self.processing = False
        self.progress.stop()
        self.status.set(ROW_HINT)
        self._export_when_done()

    def _processing_failed(self, error):
        self.processing = False
        self.progress.stop()
        tell(self.root, "Kunne ikke behandle billederne", str(error))
        self.records = [record for record in self.records if record is not None]
        self._export_when_done()

    # ---- What to do next ----------------------------------------------------

    def _where_we_are(self):
        done = [record for record in self.records if record is not None]
        # Photos are read several at a time, so each takes its share of the time
        workers = max(1, min(OCR_WORKERS, len(self.files)))
        durations = self.read_durations
        return Batch(
            photos=len(self.files),
            read=self.photos_read,
            reading=self.processing,
            seconds_per_photo=sum(durations) / len(durations) / workers if durations else None,
            waiting=self.review_total - self.review_completed,
            skipped=sum(bool(record.warnings) and not record.review_pending for record in done),
            rereading=self.rereading,
            saves_excel=self.settings["save_excel"],
            saved_as=self.export_path.name if self.exported else "",
            saved_in=str(self.export_path.parent) if self.exported else "",
            failure=self.export_failure,
        )

    def can(self, action):
        """Whether the main window offers this now (see next_step.NextStep.actions)."""
        step = self.shown_step
        return self.screen is self.work_frame and step is not None and action in step.actions

    def _show_next_step(self):
        """Keep the panel at the top in step with the batch."""
        batch = self._where_we_are()
        step = next_step(batch)
        if step == self.shown_step:
            return
        self.shown_step = step
        self.step_title.configure(text=step.title, foreground=getattr(palette(self.root), step.tone))
        self.step_detail.configure(text=step.detail)
        self.review_button.configure(text=f"Gennemse labels ({batch.waiting})")
        for button in self.step_buttons.values():
            button.pack_forget()
        for position, action in enumerate(step.actions):
            style = "TButton" if position else accent_button_style()
            self.step_buttons[action].configure(style=f"Panel.{style}")
            self.step_buttons[action].pack(side="left", padx=(8 if position else 0, 0))
        if batch.reading:
            self.progress.grid()
        else:
            self.progress.grid_remove()

    def _poll(self):
        """Runs every 200 ms for the app's whole lifetime: labels waiting for
        review are counted from several places and threads, so the windows are
        kept in step from here. It never opens the review window by itself -
        that only happens when the button is pressed (open_review). Wrapped in
        try/finally so one error can't stop it for the rest of the session."""
        try:
            if self.screen is self.work_frame:
                self._show_next_step()
            elif self.settings["appearance"] == "system":
                self._follow_the_computer()
            if self.review_window is not None and self.review_window.record is not None:
                self.review_window.update_review_count()
        finally:
            self.root.after(200, self._poll)

    def _follow_the_computer(self):
        """The computer's look was switched, perhaps by itself in the evening.
        Not while a batch is worked on: its windows keep the look they have."""
        if self.theme_applied and (look("system") == "dark") != (palette(self.root) is DARK):
            apply_theme(self.root, "system")

    # ---- Review -------------------------------------------------------------

    def review_window_in_front(self):
        """The review window the user is working in, if any."""
        focus = self.root.focus_get()
        for review in (self.review_window, *self.open_standalone_windows.values()):
            if review is not None and focus is not None and focus.winfo_toplevel() is review.window:
                return review
        return None

    def open_review(self):
        """ "Gennemse labels": show the review window - on the item it was
        closed on, if any, otherwise on the next one in the queue."""
        if self.review_window is not None and self.review_window.record is not None:
            self.review_window.show()
            return
        record = self._pop_next_review_record()
        if record is None:
            self.status.set("Ingen labels venter lige nu – de dukker op, når de er læst.")
            return
        try:
            if self.review_window is None:
                self.review_window = ReviewWindow(self, record)
            else:
                self.review_window.load_record(record)
            self.review_window.show()
        except Exception:
            # Don't let a record vanish from the queue just because showing
            # it blew up - put it back so the button can try again, instead
            # of leaving review_total stuck one ahead of review_completed.
            self.review_queue.put(record)
            raise

    def _pop_next_review_record(self):
        try:
            return self.review_queue.get_nowait()
        except queue.Empty:
            return None

    def _advance_review_window(self):
        """Move the (persistent) review window on to the next queued item in
        place, instead of hiding it and waiting for the next poll to open a
        new one - keeps back-to-back reviews from flickering."""
        if self.review_window is None:
            return
        record = self._pop_next_review_record()
        if record is None:
            self.review_window.hide()
            return
        try:
            self.review_window.load_record(record)
        except Exception:
            # As in open_review: the record goes back in the queue
            self.review_queue.put(record)
            raise

    def _open_review_for(self, record):
        """Show the batch review on this waiting record (a double-clicked
        row) rather than on whichever one is next. The record that was open
        goes back to the front of the queue, so it comes up again next."""
        window = self.review_window
        if window is not None and window.record is record:
            window.show()
            return
        with self.review_queue.mutex:
            waiting = any(queued is record for queued in self.review_queue.queue)
        if not waiting:
            # Neither open nor queued: its "Prøv igen" is still reading it
            # (see retry_review); _retry_finished queues it again if needed.
            self.status.set("Læser billedet igen i baggrunden – vent, til det er færdigt.")
            return
        if (
            window is not None
            and window.fields_changed()
            and not ask(
                window.window,
                "Skift label?",
                "Dine rettelser på den label, der er åben nu, bliver ikke gemt.",
                "Skift label",
            )
        ):
            window.show()
            return
        with self.review_queue.mutex:
            others = [queued for queued in self.review_queue.queue if queued is not record]
            if window is not None and window.record is not None:
                others.insert(0, window.record)
            self.review_queue.queue.clear()
            self.review_queue.queue.extend(others)
        if window is None:
            self.review_window = ReviewWindow(self, record)
        else:
            window.load_record(record)
        self.review_window.show()

    def open_record(self, row):
        """A row was double-clicked: open its label for editing, so a mistake
        spotted after the fact doesn't require re-running anything. A label
        still waiting for review opens in the batch review instead of a
        second editor, which would let both resolve it and count it twice."""
        record = next((r for r in self.records if r is not None and str(r.path) == row), None)
        if record is None:
            return  # not read yet
        if record.review_pending:
            self._open_review_for(record)
            return
        existing = self.open_standalone_windows.get(id(record))
        if existing is None:
            self.open_standalone_windows[id(record)] = ReviewWindow(self, record, standalone=True)
        elif existing.window.winfo_exists():
            existing.show()
        else:
            # Its "Læs billedet igen" closed the editor and is still running
            # in the background (see _retry_finished) - the record isn't
            # settled yet; the row updates on its own once it is
            self.status.set("Læser billedet igen i baggrunden – vent, til det er færdigt.")

    def review_finished(self, record, updated_record):
        record.review_pending = False
        if updated_record is not None:
            debug_log("REVIEWED LABEL")
            debug_log(json.dumps(updated_record.editable_fields(), indent=2, ensure_ascii=False))
            self.upsert_result_row(updated_record)
        self.review_completed += 1
        self._advance_review_window()
        self._export_when_done()

    def retry_review(self, record, working_image, standalone=False):
        self.rereading += 1
        self.status.set("Læser billedet igen i baggrunden…")
        self._show_next_step()
        # A retry launched from a standalone-reopened record (see
        # open_record) must never touch the live review popup - that record
        # isn't in review_queue/review_total's bookkeeping, so
        # advancing/hiding the shared window here would yank it out from
        # under an unrelated, actually-in-progress batch review.
        if not standalone:
            self._advance_review_window()
        threading.Thread(
            target=self._retry_review_in_background,
            args=(record, working_image),
            daemon=True,
        ).start()

    def _retry_review_in_background(self, record, working_image):
        """Run the OCR again on a worker thread and hand the result to the
        main thread. The review counters (review_queue, review_total,
        review_pending) are only ever changed in _retry_finished, on the main
        thread, so two retries finishing at once can't race on them."""
        temporary_paths = []
        try:
            image_path = save_temporary_png(working_image, temporary_paths)
            forget_failure(self.price_cache, self.price_cache_lock)
            reading = extract_label(
                self.ocr_engine,
                image_path,
                self.http_session,
                self.price_cache,
                self.price_cache_lock,
                self.active_choices,
                self.settings["shop_lookup"],
                self.settings["stk_from_antal"],
            )
            record.take_reading(reading)
            record.working_image = working_image
            self._debug_log_record(record, f"{record.path.name} RETRY")
        except Exception as error:
            record.warnings = [("error", f"Billedet kunne ikke læses igen: {error}")]
        try:
            self.root.after(0, self._retry_finished, record, record.warnings)
        finally:
            remove_temporary_files(temporary_paths)

    def _retry_finished(self, record, warnings):
        """A rescan that still turns up warnings always goes back up for
        review - whether it started from the live review queue or a
        standalone-reopened row - rather than silently leaving a
        half-read label with no way back into the review flow. Records
        reopened standalone start out not counted in review_total (see
        open_record), so a fresh set of
        warnings here counts as newly pending rather than assuming it was
        already counted."""
        self.rereading -= 1
        self.upsert_result_row(record)
        was_pending = record.review_pending
        if warnings:
            record.review_pending = True
            if not was_pending:
                self.review_total += 1
            self.review_queue.put(record)
            self.status.set("Billedet er læst igen, men labelen skal stadig gennemses.")
        else:
            if was_pending:
                record.review_pending = False
                self.review_completed += 1
            self.status.set("Billedet er læst igen.")
        # Safe no-op if this retry didn't come from a standalone editor
        # (see open_record) - now that the
        # background OCR is done and the record dict is settled, it's safe
        # for a double-click to open a fresh editor on it again.
        self.open_standalone_windows.pop(id(record), None)
        self._export_when_done()

    # ---- Export -------------------------------------------------------------

    def _export_when_done(self):
        if not self.processing and self.review_completed >= self.review_total:
            self.auto_export_excel()
        self._show_next_step()

    def auto_export_excel(self):
        """Save the spreadsheet as soon as nothing is left to review - no
        dialog, no button - and again whenever a row changes afterwards
        (see open_record), so the saved file never goes out of date. Not at
        all while "Gem Excel-filen automatisk" is off: then the result is
        only copied (see _copy_result).

        The file name is picked once (unique_export_path never overwrites an
        existing file) and then reused, so later saves update the same file
        instead of creating "24-9 (1).xlsx", "24-9 (2).xlsx", ... It is
        saved in the folder chosen in the settings, or next to the ZIP file
        or the photos (see batch.export_directory)."""
        if not self.records:
            return
        self.copied = False  # what was copied may have changed since
        if not self.settings["save_excel"]:
            return
        try:
            if self.export_path is None:
                chosen = self.settings["export_folder"]
                folder = export_directory(self.export_dir, chosen)
                if chosen and folder != Path(chosen):
                    self.status.set(f"Mappen {chosen} findes ikke, så filen gemmes ved billederne.")
                self.export_path = unique_export_path(folder, self.source_folder_name)
            save_excel(self.export_path, self._rows())
        except PermissionError:
            # Once it has been saved, most often the file is open in Excel, which locks it
            self.export_failure = (
                f"{self.export_path.name} er åben i et andet program, fx Excel. Luk den, og tryk »Gem igen«."
                if self.exported
                else f"Der må ikke gemmes i {self.export_path.parent}. Kopiér resultatet i stedet."
            )
        except Exception as error:
            self.export_failure = str(error)
        else:
            first_save = not self.exported
            self.exported = True
            self.export_failure = ""
            if first_save and self.settings["open_excel"]:
                # Only the first time: a later save after an edit would reopen it
                self._open_excel()
        self._show_next_step()

    def _rows(self):
        return excel_rows(self.records, self.source_folder_name, self.settings["stk_from_antal"])

    def _open_excel(self):
        try:
            open_file(self.export_path)
        except OSError as error:
            debug_log(f"Could not open {self.export_path}: {error}")
            self.status.set("Excel-filen kunne ikke åbnes. Åbn den fra mappen.")

    def _copy_result(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(clipboard_text(self._rows()))
        self.root.update()
        self.copied = True
        # The answer is given on the button that was pressed
        self.copy_button.configure(text="✓ Kopieret")
        self.root.after(2500, lambda: self.copy_button.configure(text="Kopiér resultat"))
        self.status.set("Resultatet er kopieret uden kolonnenavne, link og billednavn.")

    def on_close(self):
        """Clean up any zip extraction temp dirs (see load_images_from_zip)
        before the window closes, so they don't pile up in the temp folder
        run after run."""
        for extract_dir in self.temp_extract_dirs:
            shutil.rmtree(extract_dir, ignore_errors=True)
        self.root.destroy()
