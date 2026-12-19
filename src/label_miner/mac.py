"""Asking a Mac for its look, by calling the system directly, through
Objective-C. Only imported on a Mac (see system.py)."""

import ctypes
from ctypes import c_char_p, c_void_p

_objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
_objc.objc_getClass.restype = c_void_p
_objc.objc_getClass.argtypes = [c_char_p]
_objc.sel_registerName.restype = c_void_p
_objc.sel_registerName.argtypes = [c_char_p]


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
