"""The user's settings, kept between runs in a small JSON file.

Windows: %APPDATA%\\Label Miner\\settings.json; on a Mac:
~/Library/Application Support/Label Miner (see system.data_dir). A missing or
damaged file, or one that can't be written, just means the defaults - the app
never fails over its settings.
"""

import json
from pathlib import Path

from .error_log import log_error
from .system import data_dir

DEFAULTS = {
    # STK = the label's Antal instead of one per photo (see batch.pieces)
    "stk_from_antal": False,
    # Look every label's product up on the webshop while the photos are read
    # (see shop.py); off, the review window's search still works
    "shop_lookup": True,
    # Save the export as an Excel file when nothing is left to review
    "save_excel": True,
    # The folder to save it in; "" = next to the ZIP file or the photos
    "export_folder": "",
    # Open the Excel file once it is saved
    "open_excel": False,
    # Remember the product picked for a label, and suggest it next time (see choices.py)
    "remember_choices": True,
    # "dark", "light" or "system": as the computer is set (see web.app.Api._theme)
    "appearance": "system",
    # Which of the two new looks the window has, while both are tried out:
    # "label" ("Label" in the settings) or "native" ("Classic")
    "look": "label",
}

# Settings that only take some values; anything else means the default
ALLOWED_VALUES = {"appearance": {"system", "dark", "light"}, "look": {"label", "native"}}


def settings_path() -> Path:
    return data_dir() / "settings.json"


def load_settings(path: Path | None = None) -> dict:
    """The saved settings over the defaults; unknown keys, values of the
    wrong type and values a setting doesn't take are ignored."""
    settings = dict(DEFAULTS)
    path = path or settings_path()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return settings
    except (OSError, ValueError) as error:
        log_error("Could not read settings", error, trace=False)
        return settings
    if isinstance(saved, dict):
        for key, default in DEFAULTS.items():
            value = saved.get(key)
            if isinstance(value, type(default)) and value in ALLOWED_VALUES.get(key, {value}):
                settings[key] = value
    return settings


def save_settings(settings: dict, path: Path | None = None) -> None:
    path = path or settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(settings, indent=1, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)  # never leaves a half-written file
    except OSError as error:
        log_error("Could not save settings", error, trace=False)
