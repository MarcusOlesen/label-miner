"""The window the app had before (Tkinter): ``python -m label_miner.ui``. Kept
to compare with while the new one is tried out."""

import tkinter as tk

from ..settings import load_settings
from ..system import use_sharp_text
from .app import LabelMinerApp
from .theme import apply_theme, install_error_reporting

try:
    from tkinterdnd2 import TkinterDnD
except ImportError:  # optional: drag and drop
    TkinterDnD = None


def main() -> None:
    use_sharp_text()
    root = TkinterDnD.Tk() if TkinterDnD is not None else tk.Tk()
    install_error_reporting(root)
    theme_applied = apply_theme(root, load_settings()["appearance"])
    app = LabelMinerApp(root, theme_applied=theme_applied)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
