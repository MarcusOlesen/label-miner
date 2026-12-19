"""What went wrong, in a small text file next to the settings (see
system.data_dir): label-miner.log. The installed program has no console, so
without it nothing is left to look at after an error.

It never leaves the computer. It names photos and says what failed; it doesn't
hold what the labels say.
"""

import sys
import threading
import time
import traceback
from pathlib import Path

from . import __version__
from .system import data_dir
from .util import debug_log

# When the file is this large it is kept as label-miner.old.log, and a new one begun
MAX_BYTES = 500_000

_lock = threading.Lock()


def log_path() -> Path:
    return data_dir() / "label-miner.log"


def log_error(what: str, error: BaseException | None = None, trace: bool = True) -> None:
    """Write down what failed. ``trace`` is where in the code; leave it out for
    what isn't the program's fault, such as a shop that doesn't answer. Never
    fails itself."""
    text = f"{what}: {error!r}" if error is not None else what
    if error is not None and trace:
        text += "\n" + "".join(traceback.format_exception(error)).rstrip()
    debug_log(text)
    path = log_path()
    try:
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > MAX_BYTES:
                path.replace(path.with_name("label-miner.old.log"))
            with path.open("a", encoding="utf-8", errors="replace") as file:
                file.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{__version__}] {text}\n")
    except OSError as failure:
        debug_log(f"Could not write {path}: {failure}")


def log_uncaught_errors() -> None:
    """Also the errors nothing in the program expected, on any thread."""

    def uncaught(kind, error, tb):
        log_error("Uncaught error", error)
        sys.__excepthook__(kind, error, tb)

    def uncaught_in_thread(args):
        if args.exc_value is not None:
            log_error(f"Uncaught error on {args.thread.name if args.thread else 'a thread'}", args.exc_value)
        threading.__excepthook__(args)

    sys.excepthook = uncaught
    threading.excepthook = uncaught_in_thread
