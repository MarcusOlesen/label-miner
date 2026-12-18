"""Takes the screenshots for the Label Miner manual by driving the real app.

Starts Label Miner on a demo batch of the fixture photos, opens the review
window on each kind of question and captures the windows. OCR and webshop
answers are replayed from the test fixtures (see demo_data.py), so no OCR engine
is needed and the result is the same every time; only the product photos in
the review window are fetched live. Numbered callouts are positioned from the
live widget geometry, so they stay correct when the layout changes. Used by
make_manual.py; can also be run on its own:

    python docs/manual/screenshots.py

Windows only. Nothing outside its own temp folder is written or deleted (the
app's clean-up of old temp folders is switched off here).
"""

import ctypes
import os
import shutil
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import demo_data  # noqa: E402  (sets up the import paths)
import demo_sheet  # noqa: E402
from capture import annotate, grab_window  # noqa: E402

from label_miner.ocr import load_label_photo  # noqa: E402
from label_miner.pipeline import LabelReader  # noqa: E402
from label_miner.ui import app as app_module  # noqa: E402
from label_miner.ui import dialogs, review_window, theme  # noqa: E402
from label_miner.ui.theme import apply_theme  # noqa: E402

SHOTS = demo_data.BUILD / "manual-screenshots"

# The demo batch: every kind of review question once, plus labels that are
# approved on their own. (file, what it shows)
DEMO = [
    ("24-9/IMG_0302.HEIC", "number and name disagree"),
    ("24-9/IMG_0276.HEIC", "auto"),
    ("24-9/IMG_0283.HEIC", "part of an item"),
    ("15-9/IMG_9161.HEIC", "auto"),
    ("15-9/IMG_9167.HEIC", "the number is mistyped: pick the product"),
    ("24-9/IMG_0268.HEIC", "auto"),
    ("24-9/IMG_0296.HEIC", "not on the webshop"),
    ("4-11/IMG_0983.JPG", "auto"),
    ("24-9/IMG_0275.HEIC", "found via the name"),
    ("24-9/IMG_0280.HEIC", "auto"),
    ("24-9/IMG_0286.HEIC", "STAND missing"),
    ("24-9/IMG_0267.HEIC", "auto"),
    ("15-9/IMG_9176.HEIC", "odd STAND"),
    ("24-9/IMG_0285.HEIC", "sideways, part of an item confirmed by the webshop"),
]


class Session:
    def __init__(self):
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        # The default settings and no remembered products, whatever the
        # person building the manual has chosen (see label_miner.settings)
        os.environ["APPDATA"] = tempfile.mkdtemp(prefix="label_miner_manual_settings_")
        engine = demo_data.ocr_engine()
        app_module.LabelMinerApp.load_ocr_engine = lambda app: setattr(
            app, "reader", LabelReader(engine, app.shop)
        )
        app_module.clean_up_old_extract_dirs = lambda *args: []  # leave %TEMP% alone
        for module in (dialogs, review_window):
            module.choose = lambda *args, **kwargs: 0  # every question: the first button
        theme.is_dark = lambda: True  # the manual shows the dark look, however this computer is set

        self.root = app_module.TkinterDnD.Tk() if app_module.TkinterDnD is not None else tk.Tk()
        self.app = app_module.LabelMinerApp(self.root, theme_applied=apply_theme(self.root))
        self.app.shop.session = demo_data.ReplaySession()
        self.scale = self.root.winfo_fpixels("1i") / 96
        self.root.geometry(f"{round(1000 * self.scale)}x{round(660 * self.scale)}+30+30")
        self.batch_dir = Path(tempfile.mkdtemp(prefix="label_miner_manual_")) / "24-9"
        self.batch_dir.mkdir()

    def shot(self, window=None):
        img, self.origin = grab_window(window or self.root)
        return img

    def box(self, widget, pad=4):
        """The widget's box in the last screenshot, with some padding."""
        x = widget.winfo_rootx() - self.origin[0]
        y = widget.winfo_rooty() - self.origin[1]
        p = round(pad * self.scale)
        return (x - p, y - p, x + widget.winfo_width() + p, y + widget.winfo_height() + p)

    def close(self):
        self.root.destroy()
        shutil.rmtree(self.batch_dir.parent, ignore_errors=True)  # only our own temp folder


def left_of(box, distance):
    return (box[0] - distance, (box[1] + box[3]) // 2)


def right_of(box, distance):
    return (box[2] + distance, (box[1] + box[3]) // 2)


def above(box, distance):
    return ((box[0] + box[2]) // 2, box[1] - distance)


def below(box, distance):
    return ((box[0] + box[2]) // 2, box[3] + distance)


def drive(root, steps, timeout=300):
    """Run a generator of steps inside Tk's main loop (the app's worker
    threads report back with root.after, which needs a running main loop).
    A step yields either milliseconds to wait or a condition to wait for."""
    errors = []

    def fail(*exc):
        errors.append(exc[1])
        root.quit()

    root.report_callback_exception = fail

    def step():
        try:
            wait = next(steps)
        except StopIteration:
            root.quit()
            return
        if callable(wait):
            started = time.time()

            def poll():
                if wait():
                    step()
                elif time.time() - started > timeout:
                    fail(None, TimeoutError("the app didn't get there in time"), None)
                else:
                    root.after(50, poll)

            poll()
        else:
            root.after(int(wait), step)

    root.after(100, step)
    root.mainloop()
    if errors:
        raise errors[0]


def take_all():
    """Capture every screenshot; returns ({name: Path}, export rows)."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    out = {}
    result = {}
    s = Session()
    try:
        drive(s.root, steps(s, out, result))
    finally:
        s.close()
    return out, result["rows"]


def steps(s, out, result):
    app, sc = s.app, s.scale

    def d(value):
        return round(value * sc)

    def save(name, img):
        path = SHOTS / f"{name}.png"
        img.save(path)
        out[name] = path

    app.ocr_engine_ready()
    yield 800

    # 1. Start screen ---------------------------------------------------------
    img = s.shot()
    button = s.box(app.select_button)
    hint = s.box(app.drop_hint)
    help_button = s.box(app.start_help_button)
    settings_button = s.box(app.settings_button)
    save(
        "01_start",
        annotate(
            img,
            scale=sc,
            boxes=[button],
            circles=[
                (1, left_of(button, d(30))),
                (2, left_of(hint, d(30))),
                (3, left_of(help_button, d(26))),
                (4, right_of(settings_button, d(26))),
            ],
        ),
    )

    # 1b. The settings: a page of the main window, photographed with the
    # window narrowed to the settings' own column ------------------------------
    full_size = s.root.geometry()
    s.root.geometry(f"{d(600)}x{d(640)}")
    settings = app.open_settings()
    yield 600
    img = s.shot()
    rows = settings.rows
    save(
        "15_indstillinger",
        annotate(
            img,
            scale=sc,
            circles=[
                (1, left_of(s.box(rows["save_excel"][1]), d(24))),
                (2, left_of(s.box(settings.folder_text), d(22))),
                (3, left_of(s.box(rows["open_excel"][1]), d(24))),
                (4, left_of(s.box(rows["stk_from_antal"][1]), d(24))),
                (5, left_of(s.box(rows["shop_lookup"][1]), d(24))),
                (6, left_of(s.box(rows["remember_choices"][1]), d(24))),
                (7, left_of(s.box(settings.appearance_choices["system"]), d(24))),
            ],
        ),
    )
    app.close_settings()
    s.root.geometry(full_size)
    yield 300

    # 2. Reading: taken while the batch is still being worked on ---------------
    # In the order above, so the first rows show a bit of everything
    files = [shutil.copy(demo_data.PHOTOS / name, s.batch_dir / Path(name).name) for name, _ in DEMO]
    app.begin_processing(files)
    yield lambda: app.photos_read >= 5
    img = s.shot()
    panel_box = s.box(app.step_panel, pad=0)
    tree = s.box(app.results.tree, pad=0)
    save(
        "02_laeser",
        annotate(
            img,
            scale=sc,
            boxes=[panel_box],
            circles=[
                (1, ((panel_box[0] + panel_box[2]) // 2, panel_box[1] + d(36))),
                (2, (tree[0] + d(250), tree[1] + d(20))),
            ],
        ),
    )

    # 3. Batch read, reviews waiting -------------------------------------------
    yield lambda: not app.processing and app.photos_read >= len(DEMO)
    yield 800
    img = s.shot()
    save("readme_main_window", img)  # without callouts, for the README
    tree = s.box(app.results.tree, pad=0)
    review_button = s.box(app.review_button)
    help_button = s.box(app.help_button)
    save(
        "03_liste",
        annotate(
            img,
            scale=sc,
            boxes=[review_button],
            circles=[
                (1, (tree[0] + d(250), tree[1] + d(20))),
                (2, (tree[0] + d(70), tree[1] + d(20))),
                (3, left_of(review_button, d(26))),
                (4, left_of(help_button, d(26))),
            ],
        ),
    )

    # 4-10. The review window on each kind of question ---------------------------
    app.open_review()
    yield 300
    window = app.review_window
    window.window.geometry(f"{d(1180)}x{d(780)}+40+40")
    records = {record.path.name: record for record in app.records}
    shots = {}

    def review(name, tools=False):
        window.load_record(records[name])
        if tools != window.photo.tools_visible:
            window.photo.toggle_tools()
        yield 2500  # the product photos on the cards load in the background
        shots["img"] = s.shot(window.window)

    def panel(img):
        """Only the right-hand panel (question, choices, fields, buttons) -
        readable at manual size, unlike the whole window. Leaves room on the
        left for the callout circles."""
        x0 = max(0, s.box(window.question_frame)[0] - d(50))
        return img.crop((x0, 0, img.width, img.height))

    yield from review("IMG_0302.HEIC")
    img = shots["img"]
    save("readme_review_window", img)
    question = s.box(window.question_frame)
    cards = s.box(window.cards)
    cards = (*cards[:3], min(cards[3], s.box(window.content_canvas)[3]))  # the part in view
    fields = s.box(window.entry_labels["mk_varenummer"][0])
    approve = s.box(window.approve_button)
    skip = s.box(window.skip_button)
    web = s.box(window.website_button)
    photo = s.box(window.photo.canvas, pad=0)
    photo_buttons = s.box(window.photo.actions)
    save(
        "04_gennemse",
        annotate(
            img,
            scale=sc,
            boxes=[question, cards, approve],
            circles=[
                (1, left_of(question, d(22))),
                (2, left_of(cards, d(22))),
                (3, left_of(fields, d(22))),
                (4, left_of(approve, d(22))),
                (5, above(skip, d(16))),
                (6, right_of(web, d(22))),
                (7, (photo[0] + d(40), photo[1] + d(40))),
                (8, above(photo_buttons, d(18))),
            ],
        ),
    )

    yield from review("IMG_9167.HEIC")  # the likely product is picked already
    img = shots["img"]
    chosen = s.box(window.cards.cards[0]["frame"])
    name_field = s.box(window.entries["varenavn"])
    price_field = s.box(window.entries["price"])
    save(
        "05_valgt",
        panel(
            annotate(
                img,
                scale=sc,
                boxes=[chosen, name_field, price_field],
                circles=[
                    (1, left_of(chosen, d(22))),
                    (2, left_of(name_field, d(22))),
                    (3, right_of(price_field, d(-30))),
                ],
            )
        ),
    )

    yield from review("IMG_0283.HEIC")
    img = shots["img"]
    question = s.box(window.question_frame)
    card = s.box(window.cards.cards[0]["frame"])
    note = s.box(window.entries["price"])
    save(
        "06_delvis",
        panel(
            annotate(
                img,
                scale=sc,
                boxes=[question, card, note],
                circles=[(1, left_of(question, d(22))), (2, left_of(card, d(22))), (3, left_of(note, d(22)))],
            )
        ),
    )

    yield from review("IMG_0296.HEIC")
    img = shots["img"]
    question = s.box(window.question_frame)
    price_label = s.box(window.entry_labels["price"][0])
    save(
        "07_ikke_fundet",
        panel(
            annotate(
                img,
                scale=sc,
                boxes=[question],
                circles=[(1, left_of(question, d(22))), (2, left_of(price_label, d(22)))],
            )
        ),
    )

    yield from review("IMG_9176.HEIC")
    img = shots["img"]
    question = s.box(window.question_frame)
    stand_field = s.box(window.entries["stand"])
    save(
        "08_stand",
        panel(
            annotate(
                img,
                scale=sc,
                boxes=[question, stand_field],
                circles=[(1, left_of(question, d(22))), (2, left_of(stand_field, d(22)))],
            )
        ),
    )

    yield from review("IMG_0275.HEIC")
    img = shots["img"]
    question = s.box(window.question_frame)
    card = s.box(window.cards.cards[0]["frame"])
    save(
        "09_via_navn",
        panel(
            annotate(
                img,
                scale=sc,
                boxes=[question, card],
                circles=[(1, left_of(question, d(22))), (2, left_of(card, d(22)))],
            )
        ),
    )

    yield from review("IMG_0285.HEIC", tools=True)
    img = shots["img"]
    tools = window.photo
    rotate = s.box(tools.turn_left)
    zoom = s.box(tools.zoom_button)
    reread = s.box(tools.reread_button)
    slider = s.box(tools.rotation_slider)
    mirror = s.box(tools.mirror_button)
    raw = s.box(tools.raw_text)
    save(
        "10_billede",
        annotate(
            img,
            scale=sc,
            boxes=[rotate, zoom, reread],
            circles=[
                (1, above(rotate, d(18))),
                (2, above(zoom, d(18))),
                (3, above(reread, d(18))),
                (4, (slider[2] - d(50), (slider[1] + slider[3]) // 2)),
                (5, below(mirror, d(14))),
                (6, right_of(raw, d(-30))),
            ],
        ),
    )
    window.photo.toggle_tools()

    # 11. All reviewed -> exported ----------------------------------------------
    for record in app.records:
        if record.review_pending:
            record.warnings = []
            app.review_finished(record, record)
    window.hide()
    yield lambda: app.exported
    yield 800
    # The folder as a user would have it, not this computer's temp folder
    app.step_detail.configure(text="I C:\\Users\\Butik\\Downloads.")
    yield 100
    img = s.shot()
    ready = s.box(app.step_title)
    copy = s.box(app.copy_button)
    open_file = s.box(app.open_button)
    again = s.box(app.again_button)
    save(
        "11_eksport",
        annotate(
            img,
            scale=sc,
            boxes=[copy],
            circles=[
                (1, (ready[0] + d(330), (ready[1] + ready[3]) // 2)),
                (2, above(copy, d(18))),
                (3, above(open_file, d(18))),
                (4, above(again, d(18))),
            ],
        ),
    )
    export_path = app.export_path

    # 12. Double-click a row: "Rediger label" -------------------------------------
    editor = review_window.ReviewWindow(app, records["IMG_0276.HEIC"], standalone=True)
    editor.window.geometry(f"{d(1180)}x{d(780)}+60+60")
    yield 2500
    img = s.shot(editor.window)
    save_button = s.box(editor.approve_button)
    close = s.box(editor.skip_button)
    save(
        "12_rediger",
        annotate(
            img,
            scale=sc,
            boxes=[save_button],
            circles=[(1, left_of(save_button, d(22))), (2, above(close, d(16)))],
        ),
    )
    editor.window.destroy()

    # 13. A label photo for the front page -----------------------------------------
    photo = load_label_photo(demo_data.PHOTOS / "24-9" / "IMG_0302.HEIC")
    width, height = photo.size
    front = photo.crop((0, round(height * 0.12), width, round(height * 0.72)))
    front.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
    save("13_label", front)

    # 14. The shop's sheet after pasting: drawn from demo rows (see demo_sheet.py).
    # Label Miner leaves Varenummer (A) and Pris pr stk (I) empty.
    rows = [("", *row[1:7], "") for row in demo_sheet.DEMO_ROWS]
    sheet = demo_sheet.render(rows, batch="24-9", selected=False, red_without_price=False, batch_price="")
    last_row = 2 + len(rows)
    batch_row = sheet.cell(0, 2)
    filled = sheet.cell(1, 3, 7, last_row)
    column_a = sheet.cell(0, 3, 0, last_row)
    column_i = sheet.cell(8, 3, 8, last_row)
    save(
        "14_google_sheet",
        annotate(
            sheet.image,
            scale=1.1,
            boxes=[batch_row, filled, column_a, column_i],
            circles=[
                (1, right_of(batch_row, 22)),
                (2, (filled[2] - 40, filled[3] - 20)),
                (3, ((column_a[0] + column_a[2]) // 2, column_a[1] + 40)),
                (3, ((column_i[0] + column_i[2]) // 2, column_i[1] + 40)),
            ],
        ),
    )

    # The exported spreadsheet, for the example table in the manual
    from openpyxl import load_workbook

    result["rows"] = [list(row) for row in load_workbook(export_path).active.iter_rows(values_only=True)]


if __name__ == "__main__":
    shots, rows = take_all()
    for name, path in shots.items():
        print(name, path)
    print(len(rows), "export rows")
