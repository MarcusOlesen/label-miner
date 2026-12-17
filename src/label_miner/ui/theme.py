"""Look and feel shared by the windows, plus window-level helpers."""

import contextlib
import sys
import tkinter as tk
import traceback
from dataclasses import dataclass
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

try:
    import sv_ttk
except ImportError:  # optional: the dark theme
    sv_ttk = None

from ..config import MANUAL_NAME
from ..system import BASE_FONT_SIZE, FONT_FAMILY, IS_MAC, is_dark, open_file, set_title_bar
from ..util import REPO_ROOT, debug_log, resource_path

# ---- Fonts and colours ------------------------------------------------------


def _font(step, *weight):
    return (FONT_FAMILY, BASE_FONT_SIZE + step, *weight)


# The app's only text sizes. Importance is shown with weight and colour first,
# and with size only for titles.
FONT_BODY = _font(0)
FONT_STRONG = _font(0, "bold")
FONT_SMALL = _font(-1)
FONT_SECTION = _font(-1, "bold")
FONT_HEADING = _font(3, "bold")
FONT_TITLE = _font(7, "bold")
FONT_DISPLAY = _font(12, "bold")


@dataclass(frozen=True)
class Palette:
    """The colours of one look. Every text colour can be read (a contrast of
    at least 4.5:1) on both the background and a card; tests/test_theme.py
    checks it."""

    background: str
    card: str  # a panel or product card, standing out from the background
    card_hover: str
    text: str
    muted: str  # secondary text
    ok: str
    warning: str
    error: str
    accent: str
    # The "approve" button, with white text: the only green, filled button, so
    # it can't be mistaken for anything else
    approve: str = "#238636"
    approve_hover: str = "#1c6e2c"
    approve_pressed: str = "#155724"


DARK = Palette(
    background="#1c1c1c",  # sv-ttk's own, like the light one's
    card="#2a2a2a",
    card_hover="#353535",
    text="#fafafa",
    muted="#a3a9b0",
    ok="#4cc05d",
    warning="#e0a82e",
    error="#ff7b72",
    accent="#57c8ff",
)
LIGHT = Palette(
    background="#fafafa",
    card="#eeeeee",
    card_hover="#e2e2e2",
    text="#1c1c1c",
    muted="#5a6068",
    ok="#1a7431",
    warning="#855400",
    error="#b3261e",
    accent="#005fb8",
)


def palette(widget):
    """The colours of the look that is on now."""
    return LIGHT if ttk.Style(widget).theme_use() == "sun-valley-light" else DARK


def ui_scale(widget):
    """How much larger than usual the screen draws things: 1.25 on a Windows
    laptop set to 125 %. For the few sizes given in pixels; text follows by
    itself. A Mac does all of it by itself."""
    return 1.0 if IS_MAC else max(widget.winfo_fpixels("1i") / 96, 1.0)


def accent_button_style():
    """Style name for the app's one 'primary action' button: sv-ttk's
    Accent.TButton, or a plain button without sv-ttk."""
    return "Accent.TButton" if sv_ttk is not None else "TButton"


def switch_style():
    """Style name for an on/off setting: sv-ttk's toggle switch, or a plain
    checkbox without sv-ttk."""
    return "Switch.TCheckbutton" if sv_ttk is not None else "TCheckbutton"


def look(appearance):
    """The look the setting "appearance" means right now: "dark" or "light"."""
    if appearance == "system":
        return "dark" if is_dark() else "light"
    return appearance


def _make_real(widget):
    """Widgets that have never been shown aren't made by the system until they
    are. On a Mac those don't hear that the theme changes, and would come up
    in the old look; asking for their id makes them."""
    if not isinstance(widget, tk.Menu):
        widget.winfo_id()
    for child in widget.winfo_children():
        _make_real(child)


def apply_theme(root, appearance="dark"):
    """Apply the sv-ttk theme, dark or light (see look), and the app's own
    styles on top of it. Returns True if sv-ttk is installed. Can be
    called again to switch between dark and light: widgets made with these
    styles follow by themselves.

    Text styles: Display, Title, Heading, Strong, Muted, Section, Ok, Warning
    and Error.TLabel, and the same on a panel as Panel.Muted.TLabel etc."""
    if sv_ttk is not None:
        # The theme would also call this, which writes its two colours into
        # every widget there is - over the styles' own
        root.tk.call("proc", "tk_setPalette", "args", "")
        _make_real(root)
        sv_ttk.set_theme(look(appearance), root)
        # Its fonts are Windows 11's, in pixels: smaller the sharper the screen
        for name, font in (("Body", FONT_BODY), ("BodyStrong", FONT_STRONG), ("Caption", FONT_SMALL)):
            root.tk.call("font", "configure", f"SunValley{name}Font", "-family", font[0], "-size", font[1])

    style = ttk.Style(root)
    colors = palette(root)
    root.configure(background=colors.background)
    style_title_bar(root)
    style.configure(".", font=FONT_BODY)
    root.option_add("*TEntry.font", FONT_BODY)  # an entry doesn't take its font from the style

    for name, font, color in (
        ("Display", FONT_DISPLAY, colors.text),
        ("Title", FONT_TITLE, colors.text),
        ("Heading", FONT_HEADING, colors.text),
        ("Strong", FONT_STRONG, colors.text),
        ("Muted", FONT_BODY, colors.muted),
        ("Section", FONT_SECTION, colors.muted),
        ("Ok", FONT_BODY, colors.ok),
        ("Warning", FONT_BODY, colors.warning),
        ("Error", FONT_BODY, colors.error),
    ):
        style.configure(f"{name}.TLabel", font=font, foreground=color)
        style.configure(f"Panel.{name}.TLabel", font=font, foreground=color, background=colors.card)
    style.configure("Panel.TFrame", background=colors.card)
    for button in ("TButton", "Accent.TButton"):
        style.configure(f"Panel.{button}", background=colors.card)
    style.configure("Big." + accent_button_style(), font=FONT_HEADING, padding=(28, 16))

    line_height = tkfont.Font(root, font=FONT_BODY).metrics("linespace")
    style.configure("Treeview", font=FONT_BODY, rowheight=max(round(line_height * 1.8), 28))
    style.configure("Treeview.Heading", font=FONT_SECTION)
    # The result list's first column is an icon and a word, without the room
    # a tree leaves for its +/- signs
    icon_and_word = [
        ("Treeitem.image", {"side": "left", "sticky": ""}),
        ("Treeitem.text", {"side": "left", "sticky": ""}),
    ]
    style.layout(
        "Results.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": icon_and_word})]
    )
    style.configure("Results.Treeview.Item", padding=(8, 0, 0, 0))
    style.configure("Results.Treeview.Cell", padding=(8, 0))
    style.configure("Results.Treeview.Heading", padding=(8, 0))
    return sv_ttk is not None


# ---- Windows ----------------------------------------------------------------


def open_manual(parent=None):
    """Open the PDF manual: next to the program when installed, in docs/ when
    run from source."""
    for folder in (Path(sys.executable).parent, resource_path(MANUAL_NAME).parent, REPO_ROOT / "docs"):
        manual = folder / MANUAL_NAME
        if manual.exists():
            open_file(manual)
            return
    messagebox.showinfo("Label Miner", f"Vejledningen ({MANUAL_NAME}) blev ikke fundet.", parent=parent)


def set_window_icon(window):
    icon_path = resource_path("label_miner.ico")
    if IS_MAC or not icon_path.exists():
        return  # on a Mac, the program's own icon is used
    with contextlib.suppress(tk.TclError):  # .ico icons aren't supported everywhere (e.g. Linux)
        window.iconbitmap(str(icon_path))


def style_title_bar(window):
    """The title bar in the look that is on now."""
    set_title_bar(window, dark=palette(window) is DARK)


def wrap_to_width(label):
    """Keep a label's text wrapped to the width its place gives it."""

    def wrap(event):
        # A tk.Label has borders inside its width; wrapped to all of it, the
        # end of a line is cut off
        edges = ("padx", "borderwidth", "highlightthickness")
        inside = 0 if isinstance(label, ttk.Label) else 2 * sum(int(str(label.cget(edge))) for edge in edges)
        label.configure(wraplength=max(event.width - inside, 1))

    label.bind("<Configure>", wrap, add="+")


def center_window(window, width, height, min_width, min_height):
    """Size the window and put it in the middle of the screen. The sizes are
    for an ordinary screen: larger where everything is (see ui_scale), but
    never larger than the screen itself."""
    scale = ui_scale(window)
    screen_width, screen_height = window.winfo_screenwidth(), window.winfo_screenheight()
    width = min(round(width * scale), screen_width - 60)
    height = min(round(height * scale), screen_height - 100)
    x = max((screen_width - width) // 2, 0)
    y = max((screen_height - height) // 2 - 20, 0)
    window.geometry(f"{width}x{height}+{x}+{y}")
    window.minsize(min(round(min_width * scale), width), min(round(min_height * scale), height))


def install_error_reporting(root):
    """Show errors from Tk callbacks in a dialog.

    Tkinter only prints a traceback when a callback (a button, a slider, a
    canvas event) raises - which nobody sees in the windowed .exe, where
    there is no console. The button would just seem to do nothing, and the
    window could be left half-updated. The error is also written to the
    debug log.
    """

    def report(exc, value, tb):
        debug_log("".join(traceback.format_exception(exc, value, tb)))
        with contextlib.suppress(Exception):  # the dialog itself must never raise
            messagebox.showerror(
                "Uventet fejl",
                f"Der opstod en uventet fejl:\n\n{value}",
                parent=root,
            )

    root.report_callback_exception = report


# ---- Icons and buttons ------------------------------------------------------


def icon_glyph(widget, fluent_code, fallback, size=15):
    """(text, font) for a Windows icon: the Segoe Fluent Icons glyph
    (Windows 11), the same code in Segoe MDL2 Assets (Windows 10), or the
    fallback character."""
    families = set(tkfont.families(widget))
    family = next((name for name in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if name in families), None)
    if family:
        return fluent_code, (family, size)
    # As characters they are smaller than as icons, the gear most of all
    larger = 12 if fallback == "⚙" else BASE_FONT_SIZE - 8
    return fallback, (FONT_FAMILY, size + larger)


class IconButton(tk.Label):
    """A clickable icon with no button around it, lighting up under the mouse
    (see icon_glyph). Without a command it only shows something, like the ?
    with a Tooltip. Tab reaches both kinds."""

    def __init__(self, parent, fluent_code, fallback, size, command=None):
        text, font = icon_glyph(parent, fluent_code, fallback, size)
        super().__init__(parent, text=text, font=font, cursor="hand2", padx=4, pady=2)
        self.configure(takefocus=1, highlightthickness=1)
        self.recolour()
        self.bind("<Enter>", lambda event: self.configure(foreground=palette(self).text), add="+")
        self.bind("<Leave>", lambda event: self.recolour(), add="+")
        # Plain Tk widgets don't follow the theme by themselves
        self.bind("<<ThemeChanged>>", lambda event: self.recolour(), add="+")
        if command is not None:
            self.bind("<Button-1>", lambda event: command(), add="+")
            self.bind("<space>", lambda event: command(), add="+")

    def recolour(self):
        colors = palette(self)
        self.configure(
            background=colors.background,
            foreground=colors.muted,
            highlightbackground=colors.background,
            highlightcolor=colors.text,
        )


class FilledButton(tk.Label):
    """A button in a colour of its own. Neither ttk's themes nor a Mac's
    buttons can be given one, so this is a label that works like a button:
    with the mouse, and with Tab and space."""

    def __init__(self, parent, text, command, color, hover_color, pressed_color):
        super().__init__(
            parent,
            text=text,
            font=FONT_HEADING,
            background=color,
            foreground="#ffffff",
            cursor="hand2",
            takefocus=1,
            highlightthickness=2,
            highlightbackground=color,
            highlightcolor=palette(parent).text,
            padx=12,
            pady=8,
        )
        self.command = command
        self.color, self.hover_color = color, hover_color
        self.bind("<Enter>", lambda event: self._fill(hover_color))
        self.bind("<Leave>", lambda event: self._fill(color))
        self.bind("<ButtonPress-1>", lambda event: self._fill(pressed_color))
        self.bind("<ButtonRelease-1>", self._released)
        self.bind("<space>", lambda event: self.command())

    def _fill(self, color):
        self.configure(background=color, highlightbackground=color)

    def _released(self, event):
        # Moving off the button before letting go cancels the click
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self._fill(self.hover_color if inside else self.color)
        if inside:
            self.command()


def status_icon(widget, kind, size=16):
    """The picture in front of a row's status ("ok", "warning", "error" or
    "waiting"): a filled circle with a check or an exclamation mark, or an
    empty ring for a photo not read yet. The shape tells them apart as well
    as the colour."""
    colors = palette(widget)
    detail = 8  # drawn this much larger, then scaled down: smooth edges
    size = round(size * ui_scale(widget))
    side = size * detail
    image = Image.new("RGBA", (side + 6 * detail, side))  # with a gap before the word
    draw = ImageDraw.Draw(image)

    def line(points, width):
        points = [(x * side, y * side) for x, y in points]
        draw.line(points, fill=colors.background, width=round(width * side), joint="curve")

    if kind == "waiting":
        draw.ellipse((detail, detail, side - detail, side - detail), outline=colors.muted, width=detail)
    else:
        draw.ellipse((0, 0, side - 1, side - 1), fill=getattr(colors, kind))
        if kind == "ok":
            line([(0.28, 0.52), (0.44, 0.67), (0.72, 0.35)], 0.11)
        else:
            line([(0.5, 0.22), (0.5, 0.58)], 0.12)
            draw.ellipse([value * side for value in (0.43, 0.67, 0.57, 0.81)], fill=colors.background)
    image = image.resize((image.width // detail, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(image, master=widget)


class Tooltip:
    """A small box of text shown while the mouse rests on a widget, or right
    away when it is clicked or reached with Tab."""

    DELAY = 300  # ms
    WIDTH = 340  # px the text wraps at

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        self.pending = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<Button-1>", self.show, add="+")
        widget.bind("<FocusIn>", self.show, add="+")
        widget.bind("<FocusOut>", self.hide, add="+")

    def _schedule(self, event=None):
        self._cancel()
        self.pending = self.widget.after(self.DELAY, self.show)

    def _cancel(self):
        if self.pending is not None:
            self.widget.after_cancel(self.pending)
            self.pending = None

    def show(self, event=None):
        self._cancel()
        if self.tip is not None:
            return
        colors = palette(self.widget)
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.attributes("-topmost", True)
        border = tk.Frame(tip, background=colors.muted, padx=1, pady=1)
        border.pack()
        tk.Label(
            border,
            text=self.text,
            font=FONT_BODY,
            background=colors.card,
            foreground=colors.text,
            justify="left",
            wraplength=round(self.WIDTH * ui_scale(tip)),
            padx=12,
            pady=10,
        ).pack()
        tip.update_idletasks()
        # Right of the widget, or left of it when that would leave the screen
        x = self.widget.winfo_rootx() + self.widget.winfo_width() + 8
        if x + tip.winfo_width() > self.widget.winfo_screenwidth():
            x = self.widget.winfo_rootx() - tip.winfo_width() - 8
        y = self.widget.winfo_rooty() - 4
        tip.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.tip = tip

    def hide(self, event=None):
        self._cancel()
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None
