"""What the page loads: its own files and the photos, as JPEG. Served to this
computer only (pywebview runs it on 127.0.0.1), and the photos only to someone
who knows this run's secret, which the page is given over the bridge."""

import secrets
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs

from ..photo_edit import preview_jpeg

STATIC = Path(__file__).parent / "static"
# Not from mimetypes: on Windows it asks the registry, where another program
# may have said that .js is plain text - and then the page doesn't run
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8",
}
# 'unsafe-eval' is for pywebview, which runs its own code in the page with eval
POLICY = (
    "default-src 'none'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
    "font-src 'self'; img-src 'self' data: https://cdn.shopify.com; connect-src 'self'"
)
THUMBNAIL_SIDE = 320
PREVIEWS_KEPT = 6  # about 0.5 MB each


class Server:
    """A WSGI app. ``shown_photo(batch, number, from_original)`` gives a photo
    as a PIL image, or raises LookupError. ``theme()`` is "dark" or "light":
    the page is that from the first moment, so it doesn't flash."""

    def __init__(self, shown_photo: Callable, theme: Callable[[], str]):
        self.shown_photo = shown_photo
        self.theme = theme
        self.secret = secrets.token_urlsafe(24)
        self._previews: OrderedDict[str, bytes] = OrderedDict()
        self._lock = threading.Lock()
        # An iPhone photo takes half a second to decode; a screen full of them
        # at once would take the processor from the reading
        self._decoding = threading.Semaphore(2)

    def __call__(self, environ, start_response):
        status, headers, body = self._answer(environ)
        start_response(status, [*headers, ("Content-Length", str(len(body)))])
        return [body]

    def _answer(self, environ) -> tuple[str, list, bytes]:
        not_found = ("404 Not Found", [("Content-Type", "text/plain")], b"not found")
        # Another web page can't reach this one under a name of its own
        if environ.get("HTTP_HOST", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return not_found
        path = environ.get("PATH_INFO", "/").lstrip("/") or "index.html"
        if path.startswith("photo/"):
            try:
                data = self._photo(path, environ.get("QUERY_STRING", ""))
            except (LookupError, ValueError, OSError):
                return not_found
            # The address changes when the photo does
            headers = [("Content-Type", "image/jpeg"), ("Cache-Control", "private, max-age=86400")]
            return "200 OK", headers, data
        file = (STATIC / path).resolve()
        if not file.is_relative_to(STATIC.resolve()) or not file.is_file() or file.suffix not in TYPES:
            return not_found
        headers = [
            ("Content-Type", TYPES[file.suffix]),
            ("Cache-Control", "no-store"),
            ("Content-Security-Policy", POLICY),
            ("X-Content-Type-Options", "nosniff"),
        ]
        content = file.read_bytes()
        if path == "index.html":
            content = content.replace(b'data-theme="light"', f'data-theme="{self.theme()}"'.encode(), 1)
        return "200 OK", headers, content

    def _photo(self, path: str, query: str) -> bytes:
        """photo/<secret>/<batch>/<number>?small=1&original=1&v=<revision>"""
        _, secret, batch, number = path.split("/")
        if not secrets.compare_digest(secret.encode(), self.secret.encode()):
            raise LookupError
        key = f"{path}?{query}"
        with self._lock:
            if key in self._previews:
                self._previews.move_to_end(key)
                return self._previews[key]
        options = parse_qs(query)
        with self._decoding:
            image = self.shown_photo(int(batch), int(number), "original" in options)
            small = "small" in options
            data = preview_jpeg(image, THUMBNAIL_SIDE) if small else preview_jpeg(image)
        if not small:  # the page keeps the small ones itself
            with self._lock:
                self._previews[key] = data
                while len(self._previews) > PREVIEWS_KEPT:
                    self._previews.popitem(last=False)
        return data
