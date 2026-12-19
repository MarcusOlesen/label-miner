"""Driving the real app and drawing numbered callouts on its screenshots.

The window's page is photographed through WebView2's developer port, so the
pictures are sharp whatever the screen is, and the callouts are placed by
asking the page where things are. Windows only. ``annotate`` is the same as in
the Label Printer manual, so both manuals' pictures look alike.
"""

import base64
import io
import itertools
import json
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket
from PIL import Image, ImageDraw, ImageFont

ORANGE = (217, 98, 43)
WHITE = (255, 255, 255)
SCALE = 2  # the screenshots' pixels per pixel of the page
PORTS = itertools.count(9460)  # one per window


class AppWindow:
    """The app, started with ``command`` and its own empty settings folder."""

    def __init__(self, command, size, **settings):
        self.folder = tempfile.TemporaryDirectory(prefix="label_miner_manual_", ignore_cleanup_errors=True)
        settings_file = Path(self.folder.name) / "Label Miner" / "settings.json"
        settings_file.parent.mkdir()
        settings_file.write_text(json.dumps(settings), encoding="utf-8")
        port = next(PORTS)
        arguments = f"--remote-debugging-port={port} --remote-allow-origins=*"
        self.process = subprocess.Popen(
            [str(part) for part in command],
            env={
                **os.environ,
                "APPDATA": self.folder.name,
                "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": arguments,
            },
        )
        self.messages = 0
        self.socket = websocket.create_connection(self._page(port), timeout=30)
        light = [{"name": "prefers-color-scheme", "value": "light"}]
        self.send("Emulation.setEmulatedMedia", features=light)
        self.resize(*size)
        self.wait("document.querySelector('.window')")

    def _page(self, port):
        end = time.time() + 60
        while time.time() < end and self.process.poll() is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1) as answer:
                    for page in json.load(answer):
                        if page["type"] == "page" and "127.0.0.1" in page["url"]:
                            return page["webSocketDebuggerUrl"]
            except OSError:
                pass
            time.sleep(0.2)
        raise RuntimeError("the app didn't start")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.socket.close()
        self.process.kill()
        self.process.wait()
        self.folder.cleanup()

    def send(self, method, **params):
        self.messages += 1
        self.socket.send(json.dumps({"id": self.messages, "method": method, "params": params}))
        while True:
            answer = json.loads(self.socket.recv())
            if answer.get("id") == self.messages:
                return answer["result"]

    def js(self, code):
        answer = self.send("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in answer:
            raise RuntimeError(f"{code}: {answer['exceptionDetails']}")
        return answer["result"].get("value")

    def wait(self, condition, seconds=40):
        end = time.time() + seconds
        while not self.js(f"!!({condition})"):
            if time.time() > end:
                raise TimeoutError(condition)
            time.sleep(0.05)

    def resize(self, width, height):
        self.send(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=height,
            deviceScaleFactor=SCALE,
            mobile=False,
        )

    def rect(self, selector, text=False):
        """Where an element is on the page, or only the ``text`` in it."""
        find = f"document.querySelector({json.dumps(selector)})"
        self.wait(find, 20)
        of = f"(r => (r.selectNodeContents({find}), r))(document.createRange())" if text else find
        return self.js(
            f"(() => {{ const r = {of}.getBoundingClientRect();"
            "return [r.left, r.top, r.right, r.bottom]; })()"
        )

    def box(self, selector, pad=4, text=False):
        """Where an element is on a screenshot, with some space around it."""
        left, top, right, bottom = self.rect(selector, text)
        return tuple(round(v * SCALE) for v in (left - pad, top - pad, right + pad, bottom + pad))

    def _mouse(self, kind, x, y):
        self.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", buttons=1, clickCount=1)

    def click(self, selector):
        left, top, right, bottom = self.rect(selector)
        for kind in ("mousePressed", "mouseReleased"):
            self._mouse(kind, (left + right) / 2, (top + bottom) / 2)
        self.send("Input.dispatchMouseEvent", type="mouseMoved", x=1, y=1)  # no hover on the picture
        time.sleep(0.2)

    def drag(self, start, end):
        self._mouse("mousePressed", *start)
        self._mouse("mouseMoved", *end)
        self._mouse("mouseReleased", *end)

    def write(self, selector, text):
        self.js(
            f"(() => {{ const e = document.querySelector({json.dumps(selector)});e.focus(); e.select(); }})()"
        )
        self.send("Input.insertText", text=text)

    def shot(self):
        """The window as it is now, once its pictures are there."""
        self.wait(
            "[...document.images].every((image) => !image.src || image.loading === 'lazy' || image.complete)"
        )
        time.sleep(0.4)
        return Image.open(io.BytesIO(base64.b64decode(self.send("Page.captureScreenshot")["data"]))).convert(
            "RGB"
        )


# --------------------------------------------------------------------------
# Callouts
# --------------------------------------------------------------------------


def _font(size, bold=True):
    for name in ("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def annotate(img, circles=(), boxes=(), arrows=(), scale=1.0):
    """circles: [(number, (x, y))]; boxes: [(x0, y0, x1, y1)];
    arrows: [((x0, y0), (x1, y1))] pointer lines from a circle to its target.
    All in image pixels."""
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    width = max(3, round(3 * scale))
    for x0, y0, x1, y1 in boxes:
        d.rounded_rectangle((x0, y0, x1, y1), radius=round(6 * scale), outline=ORANGE, width=width)
    for (x0, y0), (x1, y1) in arrows:
        d.line((x0, y0, x1, y1), fill=ORANGE, width=width)
        dot = round(5 * scale)
        d.ellipse((x1 - dot, y1 - dot, x1 + dot, y1 + dot), fill=ORANGE)
    r = round(17 * scale)
    f = _font(round(20 * scale))
    for number, (x, y) in circles:
        d.ellipse((x - r - 2, y - r - 2, x + r + 2, y + r + 2), fill=WHITE)
        d.ellipse((x - r, y - r, x + r, y + r), fill=ORANGE)
        d.text((x, y + 1), str(number), font=f, fill=WHITE, anchor="mm")
    return img
