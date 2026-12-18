"""The main window's list of photos: one row each, in the order they were
chosen, with what was read from the label in columns."""

import tkinter as tk
from tkinter import ttk

from .theme import palette, status_icon, ui_scale

STATUSES = {"waiting": "Venter", "ok": "OK", "warning": "Gennemse", "error": "Fejl"}


def record_status(record) -> str:
    """ "ok", "warning" or "error": whether a label still needs checking."""
    if not record.warnings:
        return "ok"
    return "error" if any(warning.category == "error" for warning in record.warnings) else "warning"


def record_columns(record) -> tuple[str, str, str, str]:
    """Name, number, stand and price as shown in the list. Without a name
    or number, whatever could be read stands in for the name."""
    label = record.label
    name = label.varenavn
    if not name and not label.mk_varenummer:
        text = " ".join(record.raw_text.split())
        name = (text[:80] + "…" if len(text) > 80 else text) or "Ingen tekst genkendt"
    return name, label.mk_varenummer, label.stand, record.price


class ResultsList(ttk.Frame):
    """``on_open(path)`` is called when a row is double-clicked, or Enter is
    pressed on it."""

    def __init__(self, parent, on_open):
        super().__init__(parent)
        self.on_open = on_open
        self.icons = {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        scale = ui_scale(self)
        self.tree = ttk.Treeview(
            self,
            columns=("name", "number", "stand", "price", "file"),
            selectmode="browse",
            style="Results.Treeview",
        )
        for column, title, width, anchor in (
            ("#0", "Status", 112, "w"),
            ("name", "Varenavn", 320, "w"),
            ("number", "MK varenr.", 112, "w"),
            ("stand", "Stand", 64, "center"),
            ("price", "Pris", 160, "e"),
            ("file", "Billede", 124, "w"),
        ):
            self.tree.heading(column, text=title, anchor=anchor)
            self.tree.column(
                column,
                width=round(width * scale),
                minwidth=round(min(width, 160) * scale),
                anchor=anchor,
                stretch=column == "name",
            )
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<Double-1>", self._double_clicked)
        self.tree.bind("<Return>", lambda event: self._open(self.tree.focus()))

    def start(self, paths):
        """A new batch: every photo has its row from the start, so the list
        doesn't move about while they are read in whichever order."""
        self.icons = {kind: status_icon(self, kind) for kind in STATUSES}
        self.tree.tag_configure("waiting", foreground=palette(self).muted)
        self.tree.delete(*self.tree.get_children())
        for path in paths:
            if not self.tree.exists(str(path)):
                self._set_row(str(path), "waiting", ("", "", "", "", path.name))

    def show(self, record):
        """Show what was read from a photo, or what it was changed to."""
        self._set_row(str(record.path), record_status(record), (*record_columns(record), record.path.name))

    def _set_row(self, row, status, values):
        options = {"text": STATUSES[status], "image": self.icons[status], "values": values, "tags": (status,)}
        # Never scrolled to: the list must not move away from the row being read
        if self.tree.exists(row):
            self.tree.item(row, **options)
        else:
            self.tree.insert("", tk.END, iid=row, **options)

    def _double_clicked(self, event):
        self._open(self.tree.identify_row(event.y))

    def _open(self, row):
        if row:
            self.on_open(row)
