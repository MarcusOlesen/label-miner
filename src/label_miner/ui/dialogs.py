"""Questions and messages, in the app's own look and with buttons that say what
they do: the system's own say "Yes" and "No" - on a Mac always in English."""

import contextlib
import tkinter as tk
from tkinter import ttk

from ..system import IS_MAC
from .theme import accent_button_style, palette, set_window_icon, style_title_bar, ui_scale

CANCEL = "Annuller"
TEXT_WIDTH = 400  # px the text wraps at
BUTTON_GAP = 8


def ask(parent, title, text, action) -> bool:
    """Go ahead with ``action`` (the button's text), although something may be
    lost or wrong by it?"""
    return choose(parent, title, text, (action,), risky=True) is not None


def tell(parent, title, text) -> None:
    """Something the user has to know, with nothing to choose."""
    choose(parent, title, text, ("OK",), cancel="")


def choose(parent, title, text, options, risky=False, cancel=CANCEL) -> int | None:
    """Ask over the ``parent`` window, and wait for the answer: the number of
    the button pressed, or None for the cancel button, Esc and ✕.

    Enter presses the first option, which stands out. When that is ``risky``
    none stands out, and Enter cancels: it may have been meant for the window
    behind."""
    answer = None
    had_focus = parent.focus_get()
    window = tk.Toplevel(parent, background=palette(parent).background)
    window.withdraw()  # until it is in its place
    window.title("Label Miner")
    window.resizable(False, False)
    window.transient(parent)
    set_window_icon(window)

    body = ttk.Frame(window, padding=24)
    body.pack(fill="both", expand=True)
    width = round(TEXT_WIDTH * ui_scale(window))
    ttk.Label(body, text=title, style="Heading.TLabel", wraplength=width).pack(anchor="w")
    ttk.Label(body, text=text, wraplength=width).pack(anchor="w", pady=(8, 24))

    def finish(value):
        nonlocal answer
        answer = value
        window.destroy()

    row = ttk.Frame(body)
    row.pack(anchor="e")
    buttons = []
    for value, label in [*enumerate(options), *([(None, cancel)] if cancel else [])]:
        button = ttk.Button(
            row,
            text=label,
            command=lambda value=value: finish(value),
            style=accent_button_style() if value == 0 and not risky else "TButton",
        )
        button.bind("<Return>", lambda event, button=button: button.invoke())
        buttons.append(button)
    # Windows has the main button first and "cancel" last; a Mac the other way round
    for position, button in enumerate(reversed(buttons) if IS_MAC else buttons):
        button.grid(row=0, column=position, padx=(BUTTON_GAP if position else 0, 0))
        button.lift()  # Tab follows the order they are seen in

    window.bind("<Escape>", lambda event: finish(None))
    window.protocol("WM_DELETE_WINDOW", lambda: finish(None))
    style_title_bar(window)
    _place_over(window, parent)
    window.deiconify()
    window.lift()
    if IS_MAC:
        style_title_bar(window)  # there has been no title bar to change until now
    (buttons[-1] if risky else buttons[0]).focus_force()
    with contextlib.suppress(tk.TclError):  # it isn't on the screen, e.g. while the program is hidden
        window.grab_set()
    parent.wait_window(window)
    with contextlib.suppress(tk.TclError, AttributeError):  # the program may be closed by now
        had_focus.focus_force()
    return answer


def _place_over(window, parent):
    """In the middle of the parent, a little above, and all of it on the screen."""
    window.update_idletasks()
    width, height = window.winfo_reqwidth(), window.winfo_reqheight()
    x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - height) // 3
    x = max(min(x, parent.winfo_screenwidth() - width), 0)
    y = max(min(y, parent.winfo_screenheight() - height), 0)
    window.geometry(f"+{x}+{y}")
