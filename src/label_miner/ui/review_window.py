"""The window for checking labels that couldn't be approved automatically."""

import threading
import tkinter as tk
import webbrowser
from tkinter import ttk
from urllib.parse import quote

from ..config import SHOP_URL
from ..parsing import PART_SUFFIX_RE, VALID_STANDS, WHITESPACE_RE, item_part, part_note
from ..pipeline import with_remembered_choice
from ..review import review_question
from ..shop import SHOP_WARNING_CATEGORIES, forget_failure, format_combined_price, look_up_product
from ..system import IS_MAC
from .dialogs import ask, choose, tell
from .photo_view import PhotoView
from .product_cards import ProductCards
from .theme import (
    FONT_BODY,
    FONT_HEADING,
    FONT_SMALL,
    FilledButton,
    center_window,
    open_manual,
    palette,
    set_window_icon,
    style_title_bar,
    ui_scale,
    wrap_to_width,
)


class ReviewWindow:
    """The window the user checks a label in when it couldn't be approved
    automatically. Built to be hard to get wrong:

    - one plain question at the top says what to check (review_question),
      and the fields it concerns are marked
    - webshop suggestions are picture cards, not buttons that look like
      text fields, and picking one only fills in the fields - nothing is
      saved until "Godkend"
    - the fields are always in view above "Godkend", however many
      suggestions there are: what is approved is what can be seen
    - "Godkend" is the only green button; "Læs billedet igen" sits under
      the photo with the other photo tools, so it can't be mistaken for it
    - leaving with unsaved edits asks first
    """

    PANEL_WIDTH = 500  # the right side's; the photo gets the rest
    # The webshop's "too many searches" message names this button (see shop._get_json)
    SEARCH_BUTTON_TEXT = "Søg på hjemmesiden igen"

    def __init__(self, app, record, standalone=False):
        """standalone=True is open_record's path back into an
        already-processed record: same window/UI, but confirm/skip/_retry
        never touch review_completed/review_total/review_queue (see those
        methods below) - only the live batch-review flow (the queue-driven
        popup tracked as app.review_window) owns that bookkeeping."""
        self.app = app
        self.standalone = standalone
        self.record = None
        self.window = tk.Toplevel(app.root)
        self.window.title("Rediger label" if standalone else "Gennemse labels")
        center_window(self.window, 1200, 800, 1080, 640)
        # ✕ on the batch review just closes the window - the item stays
        # where it was (edits included) and "Gennemse labels" on the main
        # window brings it back. On a reopened row it means "Luk".
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        set_window_icon(self.window)
        style_title_bar(self.window)
        self.colors = palette(self.window)
        self.window.configure(background=self.colors.background)

        self.window.columnconfigure(0, weight=1)
        self.window.columnconfigure(1, minsize=round(self.PANEL_WIDTH * ui_scale(self.window)))
        self.window.rowconfigure(0, weight=1)
        self.photo = PhotoView(self.window, on_reread=self._retry)
        self.photo.grid(row=0, column=0, sticky="nsew")

        # Right: the question and the choices, the fields, the verdict. Only
        # the first two scroll (see _fit_content)
        self.panel = ttk.Frame(self.window, padding=(8, 16, 20, 16))
        self.panel.grid(row=0, column=1, sticky="nsew")
        self.panel.columnconfigure(0, weight=1)
        self.wrapping_labels = []
        self._build_header()
        self._build_content()
        self._build_fields()
        self.panel.rowconfigure(5, weight=1)  # any room left over is above the buttons
        self._build_verdict()
        for widget in (self.panel, *self.panel.grid_slaves()):
            widget.bind("<Configure>", lambda event: self._fit_content(), add="+")
        # Approving without letting go of the keyboard
        self.window.bind("<Command-Return>" if IS_MAC else "<Control-Return>", lambda event: self.confirm())

        # What was filled in by the program, and when: see load_record,
        # select_candidate and _apply_price_refresh
        self.selected_candidate = None
        self.loaded_fields = {}
        self.preselected_fields = None
        self.label_name_at_choice = ""
        # The label's number when a card was picked, and what it was corrected to
        self.label_number_at_choice = ""
        self.corrected_number = ""
        # The price the program itself put in the price field (from the
        # record, a card or a search): a search may replace that, but never
        # a price the user typed (see _set_price)
        self.auto_price = ""
        # Name and price as they were before a card was picked (see select_candidate)
        self.before_choice = {}
        # The last search's answer (a ShopResult): its link is saved with
        # the fields on "Godkend" - None until a search has answered
        self.searched = None
        self.price_refresh_in_progress = False

        self.load_record(record)

    def _build_header(self):
        header = ttk.Frame(self.panel)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.columnconfigure(1, weight=1)
        ttk.Label(
            header, text="Rediger label" if self.standalone else "Gennemse label", style="Title.TLabel"
        ).grid(row=0, column=0, sticky="w")
        # The place in the batch's queue - meaningless for a record reopened
        # after the fact
        self.review_count = tk.StringVar(self.window)
        ttk.Label(header, textvariable=self.review_count, style="Muted.TLabel").grid(
            row=0, column=1, sticky="sw", padx=(10, 0), pady=(0, 4)
        )
        ttk.Button(header, text="?  Hjælp", command=lambda: open_manual(self.window)).grid(
            row=0, column=2, sticky="e"
        )

    def _build_content(self):
        """The question and the suggestions, which scroll when there isn't
        room for them all."""
        area = ttk.Frame(self.panel)
        area.grid(row=1, column=0, sticky="ew")
        area.columnconfigure(0, weight=1)
        self.content_canvas = tk.Canvas(
            area, highlightthickness=0, background=self.colors.background, height=100
        )
        self.content_canvas.grid(row=0, column=0, sticky="ew")
        self.content_scrollbar = ttk.Scrollbar(area, orient="vertical", command=self.content_canvas.yview)
        self.content_scrollbar.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.content_canvas.configure(yscrollcommand=self.content_scrollbar.set)
        self.content = ttk.Frame(self.content_canvas)
        self.content.columnconfigure(0, weight=1)
        self.content_window = self.content_canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", lambda event: self._fit_content())
        self.content_canvas.bind("<Configure>", self._on_content_resize)
        # The wheel scrolls it while the mouse is over it, whichever widget is under the mouse
        self.content_canvas.bind(
            "<Enter>",
            lambda event: self.content_canvas.bind_all("<MouseWheel>", self._on_content_mousewheel),
        )
        self.content_canvas.bind("<Leave>", lambda event: self.content_canvas.unbind_all("<MouseWheel>"))

        # The question: the first thing the eye lands on, with a bar down its
        # side in the colour of how serious it is
        colors = self.colors
        self.question_frame = tk.Frame(self.content, background=colors.card)
        self.question_frame.grid(row=0, column=0, sticky="ew")
        self.question_frame.columnconfigure(1, weight=1)
        self.question_bar = tk.Frame(self.question_frame, width=round(5 * ui_scale(self.window)))
        self.question_bar.grid(row=0, column=0, rowspan=3, sticky="ns")
        self.question_title = tk.Label(self.question_frame, font=FONT_HEADING)
        self.question_detail = tk.Label(self.question_frame, font=FONT_BODY, foreground=colors.text)
        self.question_others = tk.Label(self.question_frame, font=FONT_SMALL, foreground=colors.muted)
        for row, (label, pady) in enumerate(
            (
                (self.question_title, (10, 0)),
                (self.question_detail, (2, 10)),
                (self.question_others, (0, 10)),
            )
        ):
            label.configure(background=colors.card, justify="left", anchor="w")
            label.grid(row=row, column=1, sticky="ew", padx=12, pady=pady)
            self.wrapping_labels.append(label)

        self.cards = ProductCards(
            self.content, self.select_candidate, self.app.http_session, self.app.thumbnail_cache
        )
        self.cards.grid(row=1, column=0, sticky="ew", pady=(16, 0))

    def _build_fields(self):
        """The fields in the order they are printed on the label, the short
        ones side by side - so all of them are in view at once."""
        box = ttk.Frame(self.panel)
        box.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        for column in range(6):
            box.columnconfigure(column, weight=1, uniform="fields")
        self.entries = {}
        self.entry_labels = {}
        # One free-text price field rather than a price + compare-at price
        # pair: the export has a single comments column for it, and a
        # discount is already written as "1234 kr (4321 kr)"
        # (see shop.format_combined_price). Antal is printed only on the new
        # label design; it is STK in the export (see batch.pieces).
        for key, text, row, column, span in (
            ("mk_varenummer", "MK Varenummer", 0, 0, 3),
            ("mk_ordrenr", "MK ordrenr", 0, 3, 3),
            ("varenavn", "Varenavn", 1, 0, 6),
            ("stand", "Stand", 2, 0, 1),
            ("antal", "Antal", 2, 1, 1),
            ("price", "Pris / kommentar", 2, 2, 4),
        ):
            last = column + span == 6
            label = ttk.Label(box, text=text)
            label.grid(row=row * 2, column=column, columnspan=span, sticky="w", pady=(0, 2))
            entry = ttk.Entry(box, width=4)  # the columns decide how wide it is
            entry.grid(
                row=row * 2 + 1,
                column=column,
                columnspan=span,
                sticky="ew",
                padx=(0, 0 if last else 8),
                pady=(0, 10),
            )
            self.entries[key] = entry
            self.entry_labels[key] = (label, text)

        # Both about the product on the webshop: look again with what the
        # fields say now (without reading the photo again), or see it there
        shop = ttk.Frame(self.panel)
        shop.grid(row=3, column=0, sticky="ew")
        self.price_refresh_button = ttk.Button(
            shop, text=self.SEARCH_BUTTON_TEXT, command=self._refresh_price
        )
        self.price_refresh_button.pack(side="left")
        self.website_button = ttk.Button(shop, text="Åbn hjemmeside", command=self._open_website)
        self.website_button.pack(side="left", padx=(8, 0))
        # Wrapped, on its own line: a failed search explains itself in a sentence or two
        self.price_refresh_status = ttk.Label(self.panel, style="Muted.TLabel")
        self.price_refresh_status.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        wrap_to_width(self.price_refresh_status)

    def _build_verdict(self):
        buttons = ttk.Frame(self.panel)
        buttons.grid(row=6, column=0, sticky="ew", pady=(14, 0))
        buttons.columnconfigure(0, weight=1)
        self.approve_button = FilledButton(
            buttons,
            "✓  Gem ændringer" if self.standalone else "✓  Godkend og næste",
            self.confirm,
            self.colors.approve,
            self.colors.approve_hover,
            self.colors.approve_pressed,
        )
        self.approve_button.grid(row=0, column=0, sticky="nsew")
        self.skip_button = ttk.Button(
            buttons, text="Luk" if self.standalone else "Spring over", command=self.skip
        )
        self.skip_button.grid(row=0, column=1, sticky="ns", padx=(8, 0))

    def _fit_content(self):
        """Give the question and the suggestions the height they need, as long
        as everything below them stays in view; more than that scrolls."""
        canvas = self.content_canvas
        canvas.configure(scrollregion=(0, 0, 1, self.content.winfo_reqheight()))
        wanted = self.content.winfo_reqheight()
        # Row by row: the panel's own total is late to follow a change of the
        # canvas, and a height worked out from that is wrong until the next one
        others = sum(int(str(side)) for side in self.panel.cget("padding")[1::2]) + sum(
            row.winfo_reqheight() + self._space_around(row)
            for row in self.panel.grid_slaves()
            if row is not canvas.master
        )
        height = max(min(wanted, self.panel.winfo_height() - others), 80)
        if self.panel.winfo_height() > 1 and height != int(canvas.cget("height")):
            canvas.configure(height=height)
        if wanted > height:
            self.content_scrollbar.grid()
        else:
            self.content_scrollbar.grid_remove()
            canvas.yview_moveto(0)

    @staticmethod
    def _space_around(row):
        """The empty space above and below a row (grid's pady)."""
        pady = row.grid_info()["pady"]
        return sum(pady) if isinstance(pady, tuple) else 2 * int(pady)

    def _on_content_resize(self, event):
        self.content_canvas.itemconfigure(self.content_window, width=event.width)
        for label in self.wrapping_labels:
            label.configure(wraplength=max(event.width - 40, 200))

    def _on_content_mousewheel(self, event):
        if self.content_scrollbar.winfo_ismapped():
            # One notch of a wheel is 120 on Windows and 1 on a Mac
            self.content_canvas.yview_scroll(round(-event.delta / (1 if IS_MAC else 120)), "units")

    # ---- The fields ---------------------------------------------------------

    def _antal_counts(self):
        """Whether the label's Antal is used: only with "Brug labelens Antal
        som STK" on - otherwise every photo is one piece, and the field would
        only be one more thing to check."""
        return bool(self.app.settings.get("stk_from_antal"))

    def _show_antal_field(self):
        """The Antal field only while it counts (see _antal_counts): the price
        gets its place otherwise. Hidden, it keeps the value read from the
        label, unchanged."""
        counts = self._antal_counts()
        for widget in (self.entry_labels["antal"][0], self.entries["antal"]):
            if counts:
                widget.grid()
            else:
                widget.grid_remove()
        for widget in (self.entry_labels["price"][0], self.entries["price"]):
            widget.grid_configure(column=2 if counts else 1, columnspan=4 if counts else 5)

    def _mark_fields(self, fields):
        """Flag the entry fields the current question is about."""
        for key, (label, text) in self.entry_labels.items():
            if key in fields:
                label.configure(text=f"⚠ {text}", style="Warning.TLabel")
            else:
                label.configure(text=text, style="TLabel")

    def read_fields(self):
        """The fields as typed, each on one line: a line break or tab pasted
        into a field (copied from the webshop's page, say) becomes a space."""
        values = {}
        for key, widget in self.entries.items():
            text = widget.get("1.0", tk.END) if isinstance(widget, tk.Text) else widget.get()
            values[key] = WHITESPACE_RE.sub(" ", text).strip()
        return values

    def fields_changed(self):
        """Whether the user changed anything - a pre-selected remembered
        choice (see load_record) is not a change of theirs."""
        if self.record is None:
            return False
        return self.read_fields() != (self.preselected_fields or self.loaded_fields)

    def _fill(self, key, value):
        self.entries[key].delete(0, tk.END)
        self.entries[key].insert(0, value)

    def _set_price(self, price):
        """Put a price the program found in the price field (see auto_price)."""
        self._fill("price", price)
        self.auto_price = price.strip()

    # ---- The question and the suggestions -----------------------------------

    def _show_question(self, warnings):
        question = review_question(warnings, self.record.label.part if self.record is not None else "")
        if question is None:
            question = {
                "title": "Ingen problemer fundet",
                "detail": "Ret felterne, hvis noget er forkert.",
                "others": [],
                "fields": [],
                "severity": "ok",
            }
        color = getattr(self.colors, question["severity"])
        self.question_bar.configure(background=color)
        self.question_title.configure(text=question["title"], foreground=color)
        self.question_detail.configure(text=question["detail"])
        if question["others"]:
            self.question_others.configure(text="Også: " + " · ".join(question["others"]))
            self.question_others.grid()
        else:
            self.question_others.grid_remove()
        self._mark_fields(question["fields"])
        return question["fields"]

    @property
    def candidates(self):
        return self.cards.candidates

    def _show_candidates(self, candidates):
        """The webshop's suggestions. Clicking one picks it (see
        select_candidate)."""
        self.selected_candidate = None
        self.corrected_number = ""
        self.cards.show(candidates, is_part=bool(self.record and self.record.label.part))
        if self.candidates:
            self.cards.grid()
        else:
            self.cards.grid_remove()

    def select_candidate(self, index):
        """A card was clicked: fill the name and price fields from it and
        mark it chosen - or, if it was already chosen, undo that and put
        back what the fields said before. Nothing is written to the record until
        "Godkend" (see confirm) - skipping after picking leaves the record
        as it was. A part of an item (1/2 etc.) never gets a price, not even
        here: its comment field keeps the "OBS: delvis vare" note."""
        candidate = self.candidates[index]
        if candidate is self.selected_candidate:
            self.selected_candidate = None
            self._fill("varenavn", self.before_choice.get("varenavn", ""))
            self._correct_number("")
            self._set_price(self.before_choice.get("price", ""))
            self.auto_price = self.before_choice.get("auto_price", "")
        else:
            # Checked before the name is replaced: the part marker may only
            # be in the label's name ("2/2 Vega ..."), never in the shop's
            fields = self.read_fields()
            # The label's own name, before the shop's replaces it: what a
            # remembered choice is kept under (see confirm)
            if self.selected_candidate is None:
                self.label_name_at_choice = fields["varenavn"]
                self.label_number_at_choice = fields["mk_varenummer"]
                self.before_choice = {
                    "varenavn": fields["varenavn"],
                    "price": fields["price"],
                    "auto_price": self.auto_price,
                }
            self._correct_number(candidate.right_number)
            part = item_part(fields["mk_varenummer"], fields["varenavn"]) or (
                self.record.label.part if self.record is not None else ""
            )
            self._fill("varenavn", candidate.name)
            if part:
                self._set_price(part_note(part))
            else:
                self._set_price(format_combined_price(candidate.price, candidate.compare_price))
            self.selected_candidate = candidate
        self.cards.mark(self.selected_candidate)

    def _correct_number(self, right_number):
        """Put a picked product's number in the number field when the label's
        is mistyped (see Candidate.right_number), keeping its part ("_1/2") -
        or the label's own number back, unless the user has changed it."""
        entry = self.entries["mk_varenummer"]
        if self.corrected_number and entry.get().strip() == self.corrected_number:
            entry.delete(0, tk.END)
            entry.insert(0, self.label_number_at_choice)
        self.corrected_number = ""
        if right_number and entry.get().strip() == self.label_number_at_choice:
            part = PART_SUFFIX_RE.search(self.label_number_at_choice)
            self.corrected_number = right_number + (part.group() if part else "")
            entry.delete(0, tk.END)
            entry.insert(0, self.corrected_number)

    # ---- Searching the webshop again ----------------------------------------

    def _refresh_price(self):
        """Re-run just the webshop lookup using whatever's currently typed
        in the fields - for fixing a typo without redoing OCR on the image."""
        if self.price_refresh_in_progress or self.record is None:
            return
        fields = self.read_fields()
        target_record = self.record
        self.price_refresh_in_progress = True
        self.price_refresh_button.configure(state="disabled", text="Søger…")
        self.price_refresh_status.configure(text="")
        threading.Thread(
            target=self._refresh_price_in_background,
            args=(target_record, fields),
            daemon=True,
        ).start()

    def _refresh_price_in_background(self, target_record, fields):
        forget_failure(self.app.price_cache, self.app.price_cache_lock)
        shop_result, shop_warnings = look_up_product(
            self.app.http_session,
            self.app.price_cache,
            self.app.price_cache_lock,
            fields["mk_varenummer"],
            fields["varenavn"],
            item_part(fields["mk_varenummer"], fields["varenavn"]),
        )
        if shop_warnings:
            shop_result.candidates = with_remembered_choice(
                self.app.http_session,
                self.app.price_cache,
                self.app.price_cache_lock,
                self.app.active_choices,
                fields["mk_varenummer"],
                fields["varenavn"],
                shop_result.candidates,
            )
        self.window.after(0, self._apply_price_refresh, target_record, fields, shop_result, shop_warnings)

    def _apply_price_refresh(self, target_record, fields, shop_result, shop_warnings):
        """Show a search's answer. Like picking a card, it only fills in
        the fields: the record is written on "Godkend" (see confirm), so
        skipping leaves it as it was - the searched number isn't in the
        record either, and its product's name and price must not end up
        next to the old number."""
        if self.record is not target_record:
            return  # the user moved on meanwhile; load_record reset the button
        self.price_refresh_in_progress = False
        self.price_refresh_button.configure(state="normal", text=self.SEARCH_BUTTON_TEXT)

        categories = {category for category, _ in shop_warnings}
        if "shop" in categories and not shop_result.varenavn:
            # The search itself failed (e.g. too many searches): what was
            # typed and what was found before stays as it is
            message = next(message for category, message in shop_warnings if category == "shop")
            self.price_refresh_status.configure(text=message, style="Warning.TLabel")
            return

        part = item_part(fields["mk_varenummer"], fields["varenavn"]) or target_record.label.part
        price = (
            part_note(part) if part else format_combined_price(shop_result.price, shop_result.compare_price)
        )
        if shop_result.varenavn:
            self._fill("varenavn", shop_result.varenavn)
            self._set_price(price)
        elif self.entries["price"].get().strip() == self.auto_price:
            # No certain product: the typed name stays, and so does a price
            # the user typed - but not the previous product's price
            self._set_price(price)
        self.searched = shop_result
        label_warnings = [w for w in target_record.warnings if w[0] not in SHOP_WARNING_CATEGORIES]
        self._show_question(label_warnings + shop_warnings)
        self._show_candidates(shop_result.candidates)
        if "shop" in categories:  # found, but e.g. without a price
            message = next(message for category, message in shop_warnings if category == "shop")
            self.price_refresh_status.configure(text=message, style="Warning.TLabel")
        elif "by_number" in categories:
            self.price_refresh_status.configure(
                text="Udfyldt ud fra nummeret – tjek, at det er den rigtige vare.", style="Warning.TLabel"
            )
        elif shop_warnings:
            self.price_refresh_status.configure(
                text="Ingen vare passer præcist – vælg en herover, eller ret felterne.",
                style="Warning.TLabel",
            )
        else:
            self.price_refresh_status.configure(text="Pris opdateret.", style="Ok.TLabel")

    def _open_website(self):
        # `url` is set as soon as a product was found at all - matched
        # exactly or not - so this only falls back to a text search when
        # nothing was found on the shop, and does so using the varenavn
        # (the OCR'd/human-corrected name), not the MK-varenummer.
        url = self.selected_candidate.url if self.selected_candidate is not None else ""
        url = url or self.record.url
        if not url:
            label = self.record.label
            search_value = label.varenavn or label.mk_varenummer or label.mk_ordrenr
            url = f"{SHOP_URL}/search?q={quote(search_value)}" if search_value else SHOP_URL
        webbrowser.open(url)

    # ---- Moving through the batch -------------------------------------------

    def load_record(self, record):
        """Populate the (already-built) window with a new record in place,
        instead of destroying/recreating the window for each review item."""
        self.record = record

        # Reset any in-flight-refresh visuals from whatever record was open
        # before - a late result for that old record is a no-op anyway
        # (see _apply_price_refresh's identity check), but the button/status
        # itself needs to reflect *this* record's idle state regardless.
        self.price_refresh_in_progress = False
        self.price_refresh_button.configure(state="normal", text=self.SEARCH_BUTTON_TEXT)
        self.price_refresh_status.configure(text="")
        self.searched = None
        self.before_choice = {}

        for key, value in record.editable_fields().items():
            if key in self.entries:
                self._fill(key, value)
        self._show_antal_field()
        self.loaded_fields = self.read_fields()
        self.auto_price = self.loaded_fields["price"]

        attention = self._show_question(record.warnings)
        self._show_candidates(record.candidates)
        # A remembered choice (see choices.py), or the one product with the
        # label's whole name, is selected already - one click on "Godkend", or
        # another card to pick something else
        self.preselected_fields = None
        self.label_name_at_choice = self.label_number_at_choice = self.corrected_number = ""
        if self.candidates and (self.candidates[0].chosen_before or self.candidates[0].likely):
            self.select_candidate(0)
            self.preselected_fields = self.read_fields()

        self.window.deiconify()
        self.window.lift()
        self.content_canvas.yview_moveto(0)
        if attention:
            entry = self.entries[attention[0]]
            entry.focus_set()
            entry.icursor(tk.END)
        self.photo.load(record)
        self.update_review_count()

    def hide(self):
        self.record = None
        self.window.withdraw()

    def close(self):
        """✕, see __init__."""
        if self.standalone:
            self.skip()
        else:
            self.close_window()

    def close_window(self):
        """✕ on the batch review: hide, but keep the current item and any
        typed edits, to continue later via "Gennemse labels"."""
        self.window.withdraw()

    def show(self):
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def update_review_count(self):
        if not self.standalone:
            current = min(self.app.review_completed + 1, self.app.review_total)
            self.review_count.set(f"{current} af {self.app.review_total}")

    def confirm(self):
        """Save the fields (and a picked suggestion's link) and move on.
        Asks first when the answer still looks unfinished."""
        if self.record is None:
            return
        fields = self.read_fields()
        fields["stand"] = fields["stand"].upper()
        if fields["stand"] not in VALID_STANDS and not ask(
            self.window,
            "Tjek STAND",
            (f"STAND står som »{fields['stand']}«." if fields["stand"] else "Der står ingen STAND.")
            + " Den skal normalt være A, B eller C.",
            "Godkend alligevel",
        ):
            return
        if self._antal_counts() and fields["antal"] and not fields["antal"].isdigit():
            tell(self.window, "Tjek Antal", "Antal skal være et tal, fx 2 – eller tomt.")
            return
        is_part = bool(item_part(fields["mk_varenummer"], fields["varenavn"]) or self.record.label.part)
        if (
            self.candidates
            and self.selected_candidate is None
            and not fields["price"]
            and not is_part
            and not ask(
                self.window,
                "Ingen vare valgt",
                "Du har ikke valgt en vare fra hjemmesiden, så der er ingen pris.",
                "Godkend alligevel",
            )
        ):
            return
        self.record.update_fields(fields)
        if self.selected_candidate is not None:
            self.record.url = self.selected_candidate.url
            self.app.remember_choice(
                self._label_number(fields), self.label_name_at_choice, self.selected_candidate
            )
        elif self.searched is not None:
            # The link of the product "Søg på hjemmesiden igen" found for these fields
            self.record.url = self.searched.url
            self.record.compare_price = self.searched.compare_price
        self.record.candidates = []
        self.record.warnings = []
        record = self.record
        self.record = None
        if self.standalone:
            self.app.upsert_result_row(record)
            # A standalone edit doesn't go through review_finished, which
            # is what would otherwise trigger a re-export - so if a file's already been
            # saved once, refresh it here under the same name rather than
            # leaving the correction out of it.
            if self.app.exported:
                self.app.auto_export_excel()
            self.app.open_standalone_windows.pop(id(record), None)
            self.window.destroy()
            return
        self.app.review_finished(record, record)

    def _label_number(self, fields):
        """The number as it is on the label, not as a picked product corrected
        it: the next label with the same mistake is found by that."""
        if self.corrected_number and fields["mk_varenummer"] == self.corrected_number:
            return self.label_number_at_choice
        return fields["mk_varenummer"]

    def _retry(self):
        if self.record is None:
            return
        if self.fields_changed() and not ask(
            self.window,
            "Læs billedet igen?",
            "Dine rettelser i felterne bliver overskrevet, når billedet læses igen.",
            "Læs billedet igen",
        ):
            return
        record = self.record
        working_image = self.photo.edited_image().copy()
        self.record = None
        standalone = self.standalone
        if standalone:
            # Fire-and-forget, same as the live-queue path below: OCR
            # keeps running in the background and the row updates in
            # place once it's done (see retry_review) -
            # there's no "next item" to move on to here, so just close.
            self.window.destroy()
        self.app.retry_review(record, working_image, standalone=standalone)

    def skip(self):
        """Move on without saving - but never silently throw away edits:
        if any field was changed, ask whether to keep them."""
        if self.fields_changed():
            answer = choose(
                self.window,
                "Gem ændringerne?",
                "Du har rettet i felterne. Gemmer du ikke, går rettelserne tabt.",
                ("Gem", "Gem ikke"),
            )
            if answer is None:
                return
            if answer == 0:
                self.confirm()
                return
        record = self.record
        self.record = None
        if self.standalone:
            self.app.open_standalone_windows.pop(id(record), None)
            self.window.destroy()
            return
        self.app.review_finished(record, None)
