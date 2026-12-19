"""What differs between Windows and the Mac - everything else is the same code.

(Linux works too, for development: it takes the Mac's way of doing things,
apart from the fonts.)
"""

import contextlib
import os
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

# The system's own font, and the size (points) its programs use for text: a
# point is 1/72" on a Mac's screen and 1/96" on Windows, hence the difference.
if IS_WINDOWS:
    FONT_FAMILY, BASE_FONT_SIZE = "Segoe UI", 10
elif IS_MAC:
    FONT_FAMILY, BASE_FONT_SIZE = ".AppleSystemUIFont", 13
else:
    FONT_FAMILY, BASE_FONT_SIZE = "DejaVu Sans", 10


def use_sharp_text() -> None:
    """Draw at the screen's own resolution. Without this Windows enlarges the
    finished picture on a laptop set to 125 or 150 %, which is blurry. Must be
    called before the first window is made."""
    if IS_WINDOWS:
        import ctypes

        with contextlib.suppress(OSError, AttributeError):
            ctypes.windll.shcore.SetProcessDpiAwareness(1)


def is_dark() -> bool:
    """Whether the computer is set to a dark look. If that can't be told, yes:
    the look the app had before it followed the computer."""
    if IS_MAC:
        from . import mac

        return mac.is_dark()
    if IS_WINDOWS:
        import winreg

        path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return not winreg.QueryValueEx(key, "AppsUseLightTheme")[0]
    return True


def work_area() -> tuple[int, int] | None:
    """The main screen without the taskbar, or the Mac's menu bar and Dock, in
    the units windows are sized in: on a laptop set to 150 % there is room for
    1280 x 672, not 1920 x 1008. None if it can't be told."""
    with contextlib.suppress(Exception):
        if IS_MAC:
            from AppKit import NSScreen

            size = NSScreen.mainScreen().visibleFrame().size
            return int(size.width), int(size.height)
        if IS_WINDOWS:
            import ctypes
            from ctypes import wintypes

            SPI_GETWORKAREA = 48
            area = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(area), 0):
                # 96, and the area already divided, as long as the program
                # hasn't said that it scales by itself
                scale = ctypes.windll.user32.GetDpiForSystem() / 96
                return int((area.right - area.left) / scale), int((area.bottom - area.top) / scale)
    return None


def show_appearance(window, appearance: str) -> None:
    """Give a pywebview window's frame - on a Mac, everything the system draws
    for the app - the look of the setting "appearance"; "system" follows the
    computer again."""
    if IS_MAC:
        from AppKit import NSAppearance, NSApplication
        from PyObjCTools import AppHelper

        name = {"dark": "NSAppearanceNameDarkAqua", "light": "NSAppearanceNameAqua"}.get(appearance)
        look = NSAppearance.appearanceNamed_(name) if name else None
        AppHelper.callAfter(NSApplication.sharedApplication().setAppearance_, look)
    elif IS_WINDOWS:
        # pywebview asks this each time the computer's look changes
        form = window.native
        form.is_dark_theme = lambda: is_dark() if appearance == "system" else appearance == "dark"
        form.update_title_bar_theme()


def translate_menus() -> None:
    """Give the items a Mac puts in the menu bar itself Danish names."""
    if IS_MAC:
        from . import mac

        mac.translate_menus()


def set_title_bar(window, dark: bool) -> None:
    """Make a Tk window's title bar dark or light, like the window under it,
    whatever the system's own look is. Older systems just keep theirs."""
    window.update_idletasks()  # a new window has no title bar to change before this
    if IS_MAC:
        with contextlib.suppress(Exception):  # tk.TclError; needs Tk 8.6.14
            window.tk.call(
                "::tk::unsupported::MacWindowStyle", "appearance", window, "darkaqua" if dark else "aqua"
            )
    elif IS_WINDOWS:
        import ctypes

        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        value = ctypes.c_int(dark)
        with contextlib.suppress(OSError, AttributeError):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(int(window.wm_frame(), 16)),
                DWMWA_USE_IMMERSIVE_DARK_MODE,
                ctypes.byref(value),
                ctypes.sizeof(value),
            )


def open_file(path: Path) -> None:
    """Open a file in the program the user has chosen for it. Raises OSError
    if that isn't possible."""
    if IS_WINDOWS:
        os.startfile(path)
        return
    result = subprocess.run(["open" if IS_MAC else "xdg-open", str(path)], capture_output=True, text=True)
    if result.returncode:
        raise OSError(result.stderr.strip() or f"could not open {path}")


def show_in_folder(path: Path) -> None:
    """Show a file where it is, in Explorer or Finder."""
    if IS_WINDOWS:
        subprocess.Popen(f'explorer /select,"{path}"')
    elif IS_MAC:
        subprocess.run(["open", "-R", str(path)])
    else:
        open_file(path.parent)


def data_dir() -> Path:
    """The folder for the app's settings and remembered choices: it survives
    updates, and isn't cleaned away like the temp folder."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Label Miner"
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / "Label Miner"
    return Path.home() / ".config" / "label-miner"


def process_is_running(pid: int) -> bool:
    """True if a process with this id exists. A reused id counts as running."""
    if not IS_WINDOWS:
        try:
            os.kill(pid, 0)  # signal 0 only checks
        except ProcessLookupError:
            return False
        except PermissionError:
            pass  # it exists, but is another user's
        return True

    import ctypes

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        exit_code = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return True
        return exit_code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)
