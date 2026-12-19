"""The window's Python side (label_miner.web), without opening a window."""

import io
import json
import re
import shutil
import time

import pytest

pytest.importorskip("webview")

from PIL import Image

from harness import CachedOcrEngine, CachedSession
from label_miner.pipeline import LabelReader
from label_miner.records import EDITABLE_FIELDS
from label_miner.settings import DEFAULTS
from label_miner.shop import Shop
from label_miner.web import app as web_app
from label_miner.web.server import STATIC, Server

pytestmark = pytest.mark.usefixtures("own_settings")


@pytest.fixture
def own_settings(tmp_path, monkeypatch, fixtures):
    """Never the settings and choices of whoever runs the tests."""
    saved = []
    monkeypatch.setattr(web_app, "load_settings", lambda: dict(DEFAULTS))
    monkeypatch.setattr(web_app, "save_settings", saved.append)
    monkeypatch.setattr(web_app, "load_choices", dict)
    monkeypatch.setattr(web_app, "save_choices", lambda choices: None)
    monkeypatch.setattr("label_miner.session.save_choices", lambda choices: None)
    return saved


@pytest.fixture
def fixtures(request):
    return request.config.rootpath / "tests" / "fixtures"


class Window:
    """Takes the messages to the page instead of showing them."""

    def __init__(self):
        self.messages = []

    def run_js(self, code):
        kind, content = re.fullmatch(r"window\.labelMiner\?\.receive\((\"\w+\"), (.*)\)", code).groups()
        self.messages.append((json.loads(kind), json.loads(content)))

    def got(self, kind):
        return [content for name, content in self.messages if name == kind]


@pytest.fixture
def make_api(fixtures, tmp_path):
    started = []

    def make(*names, ready=True):
        folder = tmp_path / "levering"
        folder.mkdir()
        for name in names:
            shutil.copy(fixtures / "photos" / name, folder)
        reader = LabelReader(CachedOcrEngine(fixtures / "ocr"), Shop(CachedSession(fixtures / "shop")))
        api = web_app.Api([folder], lambda: reader)
        api._window = Window()
        started.append(api)
        if ready:
            api._load()
        return api

    yield make
    for api in started:
        api._closing = True
        if api._session:
            api._session.close()


def settle(api, test, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        batch = api._state()["batch"]
        if batch and test(batch):
            return batch
        time.sleep(0.02)
    raise AssertionError(f"still waiting: {api._state()}")


def finished_reading(batch):
    return not batch["reading"]


# ---- What the page is served ------------------------------------------------


def get(server, path, query="", host="127.0.0.1:4711"):
    answer = {}

    def start_response(status, headers):
        answer.update(status=int(status[:3]), headers=dict(headers))

    environ = {"PATH_INFO": path, "QUERY_STRING": query, "HTTP_HOST": host}
    answer["body"] = b"".join(server(environ, start_response))
    return answer


@pytest.fixture
def server():
    def shown_photo(batch, number, from_original):
        if (batch, number) != (1, 0):
            raise LookupError
        return Image.new("RGB", (3000, 1500), "white")

    return Server(shown_photo, lambda: "dark")


def test_serves_the_page_and_everything_it_asks_for(server):
    page = get(server, "/")
    assert page["status"] == 200
    assert page["headers"]["Content-Type"].startswith("text/html")
    wanted = re.findall(r'(?:href|src)="([\w./-]+)"', page["body"].decode())
    for script in STATIC.glob("*.js"):
        wanted += re.findall(r'from "\./([\w.-]+)"', script.read_text("utf-8"))
    for sheet in STATIC.glob("*.css"):
        wanted += re.findall(r'url\("([\w./-]+)"\)', sheet.read_text("utf-8"))
    assert "app.js" in wanted and any(name.endswith(".ttf") for name in wanted)
    for name in set(wanted):
        answer = get(server, f"/{name}")
        assert answer["status"] == 200, name
        if name.endswith(".js"):  # or the page doesn't run
            assert answer["headers"]["Content-Type"].startswith("text/javascript")


@pytest.mark.parametrize(
    "path", ["/../server.py", "/..\\server.py", "/fonts", "/nothing.js", "/C:/Windows/win.ini"]
)
def test_serves_nothing_else(server, path):
    assert get(server, path)["status"] == 404


def test_serves_this_computer_only(server):
    assert get(server, "/", host="example.com")["status"] == 404


def test_photos_need_the_secret(server):
    photo = get(server, f"/photo/{server.secret}/1/0", "v=1")
    assert Image.open(io.BytesIO(photo["body"])).format == "JPEG"
    small = get(server, f"/photo/{server.secret}/1/0", "v=1&small=1")
    assert len(small["body"]) < len(photo["body"])
    for path in ("guess/1/0", f"{server.secret}/2/0", f"{server.secret}/1/x", server.secret, "æ/1/0"):
        assert get(server, f"/photo/{path}")["status"] == 404


# ---- The page and Python agree ------------------------------------------------


def test_the_page_only_calls_what_is_there():
    called = set()
    for script in STATIC.glob("*.js"):
        called |= set(re.findall(r"\bapi\.(\w+)\(", script.read_text("utf-8")))
    assert "approve" in called
    assert [name for name in called if not callable(getattr(web_app.Api, name, None))] == []


def test_the_page_knows_every_message_and_command():
    source = (STATIC / "app.js").read_text("utf-8")
    python = (STATIC.parent / "app.py").read_text("utf-8")
    sent = set(re.findall(r'_send\("(\w+)"', python)) | {"ask_close"}
    messages = source.split("const messages = {")[1].split("\nwindow.labelMiner")[0]
    assert [name for name in sent if not re.search(rf"^  (async )?{name}\(", messages, re.M)] == []
    commands = source.split("const commands = {")[1].split("\n};")[0]
    in_the_menu = re.findall(r'command\("[^"]+", "(\w+)"\)', python)
    assert in_the_menu and [name for name in in_the_menu if f"  {name}:" not in commands] == []


def test_every_field_has_a_name_on_the_page():
    names = (STATIC / "label.js").read_text("utf-8").split("FIELD_NAMES = {")[1].split("}")[0]
    assert set(re.findall(r"(\w+):", names)) == set(EDITABLE_FIELDS)


# ---- A batch through the bridge -------------------------------------------------


def test_from_photos_to_excel(make_api, tmp_path):
    api = make_api("24-9/IMG_0302.HEIC")
    hello = api.hello()
    assert hello["batch"]["total"] == 1 and hello["problem"] is None
    number = hello["batch_number"]
    batch = settle(api, finished_reading)
    assert batch["photos"][0]["status"] == "review" and not batch["settled"]

    label = api.open_label(number, 0)
    json.dumps(label)  # it can be sent
    old = api.approve(number, 0, label["revision"] - 1, label["fields"], [])
    assert old["error"]["stale"]
    assert api._state()["batch"]["photos"][0]["status"] == "review"

    assert api.approve(number, 0, label["revision"], label["fields"], []) == {"approved": True, "checks": []}
    batch = settle(api, lambda batch: batch["saved"])
    assert batch["sheet"]["rows"][0]["cells"][2] == "101362"
    assert len(list((tmp_path / "levering").glob("*.xlsx"))) == 1
    assert "101362" in api.result_text(number)["text"]


def test_photos_opened_before_the_text_recognition_is_ready(make_api):
    api = make_api("4-11/IMG_0976.JPG", ready=False)
    hello = api.hello()
    assert hello["batch"] is None and hello["waiting"] == {"name": "levering", "photos": 1}
    api._load()
    settle(api, finished_reading)
    assert api._window.got("started")[-1]["batch_number"] == 1
    assert api._window.got("engine")[-1]["state"] == "ready"


def test_text_recognition_that_fails_can_be_tried_again(make_api):
    api = make_api(ready=False)
    works, api._reader_factory = api._reader_factory, lambda: 1 / 0
    api._load()
    assert api._window.got("engine")[-1]["state"] == "failed"
    api._reader_factory = works
    api._load()
    assert api._window.got("engine")[-1]["state"] == "ready"


def test_other_photos_are_not_begun_before_the_user_says_so(make_api, tmp_path, fixtures):
    api = make_api("4-11/IMG_0976.JPG")
    number = api.hello()["batch_number"]
    settle(api, finished_reading)
    assert api.start_over() == {"ask": {"name": "levering", "settled": False}}

    other = tmp_path / "andre"
    other.mkdir()
    shutil.copy(fixtures / "photos/24-9/IMG_0302.HEIC", other)
    drop = {"dataTransfer": {"files": [{"pywebviewFullPath": str(other)}]}}
    api._on_drop(drop)
    assert api._window.got("ask_start_over") and api._state()["batch"]["name"] == "levering"
    api.forget_dropped()
    api._on_drop(drop)
    assert api.start_over(True)["batch"]["name"] == "andre"
    # The page still asks about the old batch: it must not get the new one's
    assert api.open_label(number, 0)["error"]["stale"]


def test_a_drop_without_photos_is_told(make_api, tmp_path):
    api = make_api()
    (tmp_path / "note.txt").write_text("x")
    api._on_drop({"dataTransfer": {"files": [{"pywebviewFullPath": str(tmp_path / "note.txt")}]}})
    assert api._window.got("problem")[-1]["title"]
    assert api._state()["batch"] is None


def test_closing_asks_once(make_api):
    api = make_api("4-11/IMG_0976.JPG")
    api.hello()
    settle(api, finished_reading)
    assert api._on_closing() is False
    assert api._on_closing() is True  # a page that hangs can't keep it open


def test_settings_are_checked_and_saved(make_api, own_settings):
    api = make_api()
    assert api.change_setting("look", "native")["look"] == "native"
    assert own_settings[-1]["look"] == "native"
    for key, value in (("look", "other"), ("save_excel", "yes"), ("nothing", True)):
        assert "error" in api.change_setting(key, value)
    assert len(own_settings) == 1


def test_the_look_is_the_computers_unless_another_is_chosen(make_api, monkeypatch):
    shown = []
    monkeypatch.setattr(web_app, "show_appearance", lambda window, appearance: shown.append(appearance))
    monkeypatch.setattr(web_app, "is_dark", lambda: True)
    api = make_api()

    def page():
        return get(api._server, "/")["body"].decode()

    assert api.hello()["settings"]["appearance"] == "system"
    assert 'data-theme="dark"' in page()
    api.change_setting("appearance", "light")
    assert 'data-theme="light"' in page()
    api.change_setting("look", "native")
    assert shown == ["light"]


def test_remembered_products_can_be_forgotten(make_api, monkeypatch):
    saved = []
    monkeypatch.setattr(web_app, "load_choices", lambda: {"UE 1|BORD": {}, "UE 2|STOL": {}})
    monkeypatch.setattr(web_app, "save_choices", lambda choices: saved.append(dict(choices)))
    api = make_api()
    assert api.hello()["remembered"] == 2
    assert api.forget_choices() == {"remembered": 0}
    assert saved == [{}] and api.remembered_choices() == {"remembered": 0}


def test_the_window_is_no_larger_than_the_screen():
    assert web_app.fitted((1200, 800), (1920, 1032)) == (1200, 800)
    assert web_app.fitted((1200, 800), (1280, 672)) == (1200, 672)  # 1920 x 1080 at 150 %
    assert web_app.fitted((1200, 800), None) == (1200, 800)


def test_only_the_webshop_is_opened(make_api, monkeypatch):
    opened = []
    monkeypatch.setattr(web_app.webbrowser, "open", opened.append)
    api = make_api()
    api.open_product(f"{web_app.SHOP_URL}/products/x")
    api.open_product("file:///C:/Windows")
    assert opened == [f"{web_app.SHOP_URL}/products/x"]
    api.search_in_browser(" Bord, Ø80 & co ")
    api.search_in_browser("")
    assert opened[1:] == [f"{web_app.SHOP_URL}/search?q=Bord%2C%20%C3%9880%20%26%20co", web_app.SHOP_URL]
