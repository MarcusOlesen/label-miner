"""The Mac's menu bar: where a Mac user looks for what a program can do, and
for its keyboard shortcuts. Without one, Tk shows its own, made for developers.

Windows has none, as the windows have buttons for all of it.
"""

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass

from ..system import IS_MAC, translate_menus
from .theme import open_manual

KEY = "Command" if IS_MAC else "Control"


@dataclass
class Command:
    """One line in a menu. It is greyed out while it isn't ``available``."""

    text: str
    run: Callable[[], object]
    available: Callable[[], bool] = lambda: True
    key: str = ""  # with KEY held down, e.g. "o"
    binds: bool = True  # False when the windows react to the key already


class MenuBar:
    """The menus of ``app`` (a LabelMinerApp), shown for all its windows."""

    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.bar = tk.Menu(self.root)
        self.commands = {}  # text -> Command
        field, label = self._in_a_field, self._has_label
        # Tk adds the system's own items to the three menus with a name
        self._menu("Label Miner", [Command("Om Label Miner", self._about)], name="apple")
        self._menu(
            "Arkiv",
            [
                Command("Vælg billeder eller ZIP-fil…", app.choose_photos, app.can_choose_photos, "o"),
                None,
                Command("Gennemse labels", app.open_review, lambda: app.can("review")),
                Command("Åbn Excel-filen", app.open_button.invoke, lambda: app.can("open")),
                Command("Gem igen", app.save_button.invoke, lambda: app.can("save"), "s"),
                None,
                Command("Luk vindue", lambda: self._review().close(), lambda: bool(self._review()), "w"),
            ],
        )
        self._menu(
            "Rediger",
            [
                Command("Klip", lambda: self._edit("Cut"), field, "x", binds=False),
                Command("Kopiér", lambda: self._edit("Copy"), field, "c", binds=False),
                Command("Sæt ind", lambda: self._edit("Paste"), field, "v", binds=False),
                Command("Markér alt", lambda: self._edit("SelectAll"), field, "a", binds=False),
                None,
                Command("Kopiér resultat", app.copy_button.invoke, lambda: app.can("copy"), "Shift-C"),
            ],
        )
        self._menu(
            "Label",
            [
                Command("Godkend", lambda: self._review().confirm(), label, "Return", binds=False),
                Command("Spring over", lambda: self._review().skip(), label),
                None,
                Command("Drej til venstre", lambda: self._review().photo.turn_left.invoke(), label),
                Command("Drej til højre", lambda: self._review().photo.turn_right.invoke(), label),
                Command("Læs billedet igen", lambda: self._review().photo.reread_button.invoke(), label, "r"),
            ],
        )
        self._menu("Vindue", [], name="window")
        self._menu("Hjælp", [], name="help")
        self.root.configure(menu=self.bar)
        if IS_MAC:
            self.root.createcommand("::tk::mac::ShowPreferences", self._settings)
            self.root.createcommand("::tk::mac::ShowHelp", lambda: open_manual(self.root))

    def _menu(self, title, commands, name=None):
        menu = tk.Menu(self.bar, name=name, tearoff=False)
        self.bar.add_cascade(label=title, menu=menu)
        for command in commands:
            if command is None:
                menu.add_separator()
                continue
            self.commands[command.text] = command
            run = lambda event=None, command=command: self._run(command)  # noqa: E731
            keys = f"{KEY}-{command.key}" if command.key else ""
            menu.add_command(label=command.text, command=run, accelerator=keys)
            if keys and command.binds:
                self.root.bind_all(f"<{keys}>", run)
        menu.configure(postcommand=lambda: self.refresh(menu, commands))

    def refresh(self, menu, commands):
        """Just before the menu is shown: grey out what can't be done now."""
        for index, command in enumerate(commands):
            if command is not None:
                menu.entryconfigure(index, state="normal" if self._available(command) else "disabled")
        translate_menus()

    def _available(self, command):
        # While a question waits for its answer the windows are blocked, but
        # the menu bar isn't
        return self.root.grab_current() is None and command.available()

    def _run(self, command):
        if self._available(command):
            command.run()

    # ---- What the commands need, when the app has no function for it --------

    def _about(self):
        if IS_MAC:
            self.root.tk.call("::tk::mac::standardAboutPanel")

    def _settings(self):
        if self.root.grab_current() is None:
            self.app.show_settings()

    def _review(self):
        return self.app.review_window_in_front()

    def _has_label(self):
        review = self._review()
        return review is not None and review.record is not None

    def _in_a_field(self):
        return isinstance(self.root.focus_get(), (tk.Entry, tk.Text))  # a ttk.Entry is a tk.Entry too

    def _edit(self, what):
        self.root.focus_get().event_generate(f"<<{what}>>")
