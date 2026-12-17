"""The few things Tk can't do on a Mac: asking the system for its look, and
naming the system's own menu items. They are done by calling the system
directly, through Objective-C. Only imported on a Mac (see system.py)."""

import ctypes
from ctypes import c_char_p, c_long, c_void_p

_objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
_objc.objc_getClass.restype = c_void_p
_objc.objc_getClass.argtypes = [c_char_p]
_objc.sel_registerName.restype = c_void_p
_objc.sel_registerName.argtypes = [c_char_p]

# What Tk calls the items it puts in the menu bar itself, always in English
DANISH = {
    "Preferences…": "Indstillinger…",
    "Settings…": "Indstillinger…",
    "Services": "Tjenester",
    "Hide Others": "Skjul andre",
    "Show All": "Vis alle",
    "Quit and Keep Windows": "Slut og behold vinduer",
    "Minimize": "Minimer",
    "Minimize All": "Minimer alle",
    "Show Previous Tab": "Vis forrige fane",
    "Show Next Tab": "Vis næste fane",
    "Move Tab To New Window": "Flyt fane til nyt vindue",
    "Merge All Windows": "Saml alle vinduer",
    "Bring All to Front": "Anbring alle forrest",
}


def _send(target, message, *args, returns=c_void_p, takes=()):
    """Objective-C's ``[target message: args]``."""
    method = ctypes.CFUNCTYPE(returns, c_void_p, c_void_p, *takes)(("objc_msgSend", _objc))
    return method(target, _objc.sel_registerName(message.encode()), *args)


def _text(string) -> str:
    return (_send(string, "UTF8String", returns=c_char_p) or b"").decode() if string else ""


def _app():
    return _send(_objc.objc_getClass(b"NSApplication"), "sharedApplication")


def is_dark() -> bool:
    """Whether the Mac has the dark look now, also when it is set to "Auto"."""
    return "Dark" in _text(_send(_send(_app(), "effectiveAppearance"), "name"))


def danish_title(title: str) -> str:
    """An item's name in Danish, if it is one of the system's own."""
    if title in DANISH:
        return DANISH[title]
    if title.startswith("Hide "):
        return "Skjul " + title.removeprefix("Hide ")
    if title.startswith("Quit "):
        return "Slut " + title.removeprefix("Quit ")
    if title.endswith(" Help"):
        return "Vejledning til " + title.removesuffix(" Help")
    return title


def _items(menu):
    if menu:
        for index in range(_send(menu, "numberOfItems", returns=c_long)):
            yield _send(menu, "itemAtIndex:", index, takes=(c_long,))


def _menus():
    return [_send(item, "submenu") for item in _items(_send(_app(), "mainMenu"))]


def translate_menus() -> None:
    for menu in _menus():
        for item in _items(menu):
            title = _text(_send(item, "title"))
            danish = danish_title(title)
            if danish != title:
                string = _send(
                    _objc.objc_getClass(b"NSString"),
                    "stringWithUTF8String:",
                    danish.encode(),
                    takes=(c_char_p,),
                )
                _send(item, "setTitle:", string, returns=None, takes=(c_void_p,))


def menu_titles() -> list[list[str]]:
    """What every menu in the menu bar says (for the tests)."""
    return [[_text(_send(item, "title")) for item in _items(menu)] for menu in _menus()]
