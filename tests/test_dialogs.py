"""The questions, answered like a user would: with the mouse and the keyboard."""

import sys
import tkinter as tk
from tkinter import ttk

import pytest

from label_miner.ui import dialogs

pytestmark = pytest.mark.gui


@pytest.fixture(scope="module")
def root():
    try:
        root = tk.Tk()
    except tk.TclError as error:  # no display
        pytest.skip(f"no display: {error}")
    root.update()
    yield root
    root.destroy()


def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)


def answered(root, act, **kwargs):
    """The answer to "Gem?" when the user does ``act(window, buttons)``."""

    def user():
        (window,) = [child for child in root.winfo_children() if isinstance(child, tk.Toplevel)]
        buttons = {w.cget("text"): w for w in children(window) if isinstance(w, ttk.Button)}
        act(window, buttons)

    root.after(100, user)
    return dialogs.choose(root, "Gem?", "Du har rettet noget.", ("Gem", "Gem ikke"), **kwargs)


def test_every_button_has_its_answer(root):
    assert answered(root, lambda window, buttons: buttons["Gem"].invoke()) == 0
    assert answered(root, lambda window, buttons: buttons["Gem ikke"].invoke()) == 1
    assert answered(root, lambda window, buttons: buttons["Annuller"].invoke()) is None


def test_enter_presses_the_main_button_but_never_a_risky_one(root):
    def enter(window, buttons):
        window.focus_get().event_generate("<Return>")

    assert answered(root, enter) == 0
    assert answered(root, enter, risky=True) is None


def test_escape_cancels(root):
    assert answered(root, lambda window, buttons: window.event_generate("<Escape>")) is None


def test_the_buttons_are_in_the_systems_order(root):
    seen = []

    def look(window, buttons):
        seen.extend(sorted(buttons, key=lambda text: buttons[text].winfo_x()))
        window.destroy()

    assert answered(root, look) is None  # also when the window just disappears
    wanted = ["Gem", "Gem ikke", "Annuller"]
    assert seen == (wanted[::-1] if sys.platform == "darwin" else wanted)
