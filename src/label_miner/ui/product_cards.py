"""The webshop's suggestions in the review window, as cards to pick from: the
product's photo, name and price, and how it was found."""

import io
import threading
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from ..util import debug_log
from .next_step import count_of
from .theme import FONT_BODY, FONT_HEADING, FONT_STRONG, palette, ui_scale


def card_details(candidate, is_part) -> str:
    """The line under the product's name."""
    details = ["delvis vare – ingen pris" if is_part else candidate.price or "ingen pris"]
    if candidate.chosen_before:
        details.append(f"valgt før ({count_of(candidate.chosen_before, 'gang', 'gange')})")
    elif candidate.found_by:
        details.append(f"fundet via {candidate.found_by}")
    if candidate.right_number:
        details.append(f"nr. {candidate.right_number}")
    return "   ·   ".join(details)


class ProductCards(ttk.Frame):
    """``on_pick(index)`` is called when a card is clicked (or chosen with Tab
    and space); mark() shows which one is picked. ``session`` and ``images``
    (a cache by URL) are for the product photos."""

    THUMBNAIL_SIZE = 56

    def __init__(self, parent, on_pick, session, images):
        super().__init__(parent)
        self.on_pick = on_pick
        self.session = session
        self.images = images
        self.colors = palette(self)
        self.size = round(self.THUMBNAIL_SIZE * ui_scale(self))
        self.blank = tk.PhotoImage(master=self, width=self.size, height=self.size)
        self.candidates = []
        self.cards = []
        self.columnconfigure(0, weight=1)
        ttk.Label(self, text="Hvilken vare er det?", style="Strong.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(self, text="Klik på den, der passer til labelen.", style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(0, 8)
        )

    def show(self, candidates, is_part):
        """Show these products, none of them picked."""
        for card in self.cards:
            card["frame"].destroy()
        self.candidates = list(candidates)
        self.cards = [
            self._card(index, candidate, is_part) for index, candidate in enumerate(self.candidates)
        ]
        if self.candidates:
            threading.Thread(
                target=self._fetch_photos, args=(self.cards, self.candidates), daemon=True
            ).start()

    def _card(self, index, candidate, is_part):
        colors = self.colors
        frame = tk.Frame(
            self,
            background=colors.card,
            highlightthickness=2,
            highlightbackground=colors.card,
            highlightcolor=colors.accent,  # while chosen with Tab
            cursor="hand2",
            takefocus=1,
        )
        frame.grid(row=index + 2, column=0, sticky="ew", pady=(0, 6))
        frame.columnconfigure(1, weight=1)
        photo = tk.Label(frame, image=self.blank, background=colors.card)
        photo.grid(row=0, column=0, rowspan=2, padx=(6, 10), pady=6)
        name = tk.Label(frame, text=candidate.name, font=FONT_STRONG, foreground=colors.text)
        name.grid(row=0, column=1, sticky="sew", pady=(6, 0))
        details = tk.Label(
            frame, text=card_details(candidate, is_part), font=FONT_BODY, foreground=colors.muted
        )
        details.grid(row=1, column=1, sticky="new", pady=(0, 6))
        check = tk.Label(frame, text="", font=FONT_HEADING, foreground=colors.ok, width=2)
        check.grid(row=0, column=2, rowspan=2, padx=(0, 6))
        for label in (name, details):
            label.configure(justify="left", anchor="w")
            label.bind("<Configure>", lambda event: event.widget.configure(wraplength=event.width), add="+")

        parts = (frame, photo, name, details, check)

        def fill(color):
            for widget in parts:
                widget.configure(background=color)

        fill(colors.card)
        for widget in parts:
            widget.bind("<Button-1>", lambda event: self.on_pick(index))
        frame.bind("<Enter>", lambda event: fill(colors.card_hover))
        frame.bind("<Leave>", lambda event: fill(colors.card))
        for key in ("<space>", "<Return>"):
            frame.bind(key, lambda event: self.on_pick(index))
        return {"frame": frame, "photo": photo, "check": check}

    def mark(self, picked):
        """Show the card of this product as the picked one, or none (None)."""
        for card, candidate in zip(self.cards, self.candidates, strict=True):
            chosen = candidate is picked
            card["frame"].configure(highlightbackground=self.colors.ok if chosen else self.colors.card)
            card["check"].configure(text="✓" if chosen else "")

    def _fetch_photos(self, cards, candidates):
        """Background thread: download the shop's product photos. Cached, so
        the same product isn't fetched twice."""
        for card, candidate in zip(cards, candidates, strict=True):
            url = candidate.image
            if not url:
                continue
            image = self.images.get(url)
            if image is None:
                try:
                    separator = "&" if "?" in url else "?"
                    response = self.session.get(
                        f"{url}{separator}width=200", headers={"User-Agent": "Mozilla/5.0"}, timeout=10
                    )
                    response.raise_for_status()
                    image = Image.open(io.BytesIO(response.content)).convert("RGB")
                    image.thumbnail((self.size, self.size), Image.Resampling.LANCZOS)
                    self.images[url] = image
                except Exception as error:
                    debug_log(f"Kunne ikke hente produktbillede {url}: {error}")
                    continue
            try:
                self.after(0, self._show_photo, cards, card, image)
            except (RuntimeError, tk.TclError):
                return  # window closed meanwhile

    def _show_photo(self, cards, card, image):
        if self.cards is not cards:
            return  # other products are shown by now
        # Tk only shows it while a reference exists
        card["image"] = ImageTk.PhotoImage(image, master=self)
        card["photo"].configure(image=card["image"], width=self.size, height=self.size)
