"""Takes the screenshots for the Label Miner manual by driving the real app.

Starts Label Miner on a demo batch of the fixture photos (demo_app.py) and
goes through it as a user would: start, reading, review, result, settings. OCR
and webshop answers are replayed from the test fixtures, so no OCR engine is
needed and the result is the same every time; only the product photos are
fetched live. Numbered callouts are placed where the page says things are, so
they stay correct when the layout changes. Used by make_manual.py; can also be
run on its own:

    python docs/manual/screenshots.py

Windows only. Nothing outside its own temp folder is written or deleted.
"""

import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import demo_data  # noqa: E402  (sets up the import paths)
import demo_sheet  # noqa: E402
from capture import SCALE, AppWindow, annotate  # noqa: E402

SHOTS = demo_data.BUILD / "manual-screenshots"

# The demo batch: every kind of review question once, plus labels that are
# approved on their own. (file, what it shows)
DEMO = [
    ("24-9/IMG_0302.HEIC", "number and name disagree"),
    ("4-11/IMG_0975.JPG", "auto"),
    ("4-11/IMG_0976.JPG", "not on the webshop"),
    ("4-11/IMG_0981.JPG", "auto"),
    ("15-9/IMG_9167.HEIC", "the number is mistyped: pick the product"),
    ("4-11/IMG_0978.JPG", "auto"),
    ("24-9/IMG_0283.HEIC", "part of an item"),
    ("4-11/IMG_0974.JPG", "auto"),
    ("24-9/IMG_0275.HEIC", "found via the name"),
    ("17-11/IMG_1260.JPG", "part of an item, confirmed by the webshop"),
    ("24-9/IMG_0286.HEIC", "STAND missing"),
    ("24-9/IMG_0268.HEIC", "auto"),
    ("15-9/IMG_9176.HEIC", "odd STAND"),
    ("4-11/IMG_0983.JPG", "auto"),
]
SETTINGS = [
    "look-label", "appearance-system", "save_excel", "open_excel", "export-folder", "stk_from_antal",
    "shop_lookup", "remember_choices", "forget",
]  # fmt: skip
WINDOW = (1000, 640)
REVIEW = (1180, 740)


def d(value):
    return round(value * SCALE)


def left_of(box, distance=20):
    return (box[0] - d(distance), (box[1] + box[3]) // 2)


def right_of(box, distance=20):
    return (box[2] + d(distance), (box[1] + box[3]) // 2)


def above(box, distance=20):
    return ((box[0] + box[2]) // 2, box[1] - d(distance))


def below(box, distance=20):
    return ((box[0] + box[2]) // 2, box[3] + d(distance))


def corner(box):
    """On the top left corner, where it hides the least."""
    return (box[0], box[1])


def save(name, image, **marks):
    path = SHOTS / f"{name}.png"
    (annotate(image, scale=SCALE, **marks) if marks else image).save(path)
    print(path.name)


def for_readme(image):
    small = image.copy()
    small.thumbnail((1600, 1600))
    return small


def numbered(*places):
    return list(enumerate(places, 1))


def photo(number):
    """The id of a demo photo in the page: its place in the batch."""
    return next(i for i, (name, _) in enumerate(DEMO) if number in name)


def demo_app(look, folder, size):
    files = [folder / Path(name).name for name, _ in DEMO]
    return AppWindow([sys.executable, HERE / "demo_app.py", *files], size, look=look, stk_from_antal=False)


def open_label(app, number, key="photo"):
    app.click(f'[data-key="{key}-{photo(number)}"]')
    app.wait("document.querySelector('.photo-tools button')")
    time.sleep(0.6)


def wait_for_review(app):
    """The label is open with its photo and suggestions, and nothing is cut:
    the real mouse may have been over the window and drawn on the photo."""
    app.wait("document.querySelector('.offer-image img')?.complete")
    app.wait("!document.querySelector('.photo-message').textContent")
    time.sleep(1)
    app.js("document.querySelector('.photo-tools [data-key=\"undo\"]')?.click()")
    app.wait("document.querySelector('.photo-cut').hidden")


def start_and_settings():
    with AppWindow([sys.executable, HERE / "demo_app.py"], WINDOW) as app:
        app.wait("!document.querySelector('.spinner')")
        image = app.shot()
        choose, folder = app.box('[data-key="choose"]'), app.box('[data-key="choose-folder"]')
        heading, gear = app.box(".drop h2"), app.box('[data-key="settings"]')
        save(
            "01_start",
            image,
            boxes=[choose],
            circles=numbered(left_of(heading), left_of(choose), right_of(folder), left_of(gear, 14)),
        )
        app.resize(760, 950)
        app.click('[data-key="settings"]')
        image = app.shot()
        rows = [app.box(f'[data-key="{key}"]', 0) for key in SETTINGS]
        places = [left_of(rows[0])] + [left_of(row, 22) for row in rows[1:]]
        save(
            "09_indstillinger",
            image,
            circles=numbered(*places, left_of(app.box('[data-key="Vejledning"]'), 14)),
        )


def whole_batch(folder):
    """One batch from the first photo to the result, in the look "Label"."""
    with demo_app("label", folder, WINDOW) as app:
        app.wait("document.querySelectorAll('.mini').length >= 5")
        image = app.shot()
        bar, review = app.box(".bar"), app.box('[data-key="review"]')
        save(
            "02_laeser",
            image,
            circles=numbered(right_of(app.box(".progress p span", text=True)), left_of(review, 14)),
            boxes=[review],
        )
        app.wait("!document.querySelector('.bar')")
        save("readme_main_window", for_readme(app.shot()))

        app.resize(*REVIEW)
        app.click('[data-key="review"]')
        wait_for_review(app)
        image = app.shot()
        save("readme_review_window", for_readme(image))
        save("10_design_label", image)
        question, label = app.box(".question h2", text=True), app.box(".the-label", 6)
        offers = app.box(".region-offers h3", text=True)
        approve, skip = app.box('[data-key="approve"]'), app.box('[data-key="skip"]')
        save(
            "03_gennemse",
            image,
            boxes=[label, approve],
            circles=numbered(
                right_of(question), corner(label), right_of(offers), left_of(app.box(".beside"), 4),
                above(approve), left_of(skip, 14), right_of(app.box(".queue .sub"), 18),
            ),
        )  # fmt: skip

        # Looking for another product: something else typed in the search bar
        app.write("[data-search]", "manhattan sofa")
        image = app.shot()
        bar, back, website = app.box(".search"), app.box(".search-label", 2), app.box(".website")
        first = app.box(".offer")
        marked = annotate(
            image,
            scale=SCALE,
            boxes=[first, bar],
            circles=numbered(left_of(first, 2), left_of(bar, 2), below(back, 12), right_of(website, 16)),
        )
        save(
            "06_find",
            marked.crop((bar[0] - d(21), bar[1] - d(46), image.width - d(16), app.box(".review-scroll")[3])),
        )
        app.click(".search-label")

        # The photo's tools
        app.click('[data-key="more"]')
        left, top, right, bottom = app.rect(".photo-stage")
        width, height = right - left, bottom - top
        app.drag((left + 0.03 * width, top + 0.25 * height), (left + 0.97 * width, top + 0.72 * height))
        app.wait("document.querySelector('.reread')")
        image = app.shot()
        turn, again, more = (
            app.box('[data-key="turn-left"]'),
            app.box('[data-key="reread"]'),
            app.box('[data-key="more"]'),
        )
        page = app.box(".photo")
        marked = annotate(
            image,
            scale=SCALE,
            boxes=[again],
            circles=numbered(
                above(turn, 16), (page[0] + d(60), page[1] + d(60)), above(again, 16), above(more, 16)
            ),
        )
        save(
            "07_billede",
            marked.crop((0, max(0, page[1] - d(10)), page[2] + d(14), min(image.height, page[3] + d(10)))),
        )
        app.click('[data-key="undo"]')

        finish(app)
        app.resize(*WINDOW)
        # The folder as a user would have it, not this computer's temp folder
        app.js("document.querySelector('.result p').textContent = 'I C:\\\\Users\\\\Butik\\\\Downloads.'")
        image = app.shot()
        copy, again = app.box('[data-key="copy"]'), app.box('[data-key="again"]')
        save(
            "04_resultat",
            image,
            boxes=[copy],
            circles=numbered(
                below(copy, 14),
                right_of(app.box(".result h2", text=True)),
                below(app.box('[data-key="open"]'), 14),
                left_of(again, 2),
            ),
        )

        # Correcting one afterwards: a row of the result opens its label
        app.resize(*REVIEW)
        app.click('[data-key="row-1"]')
        app.wait("document.querySelector('.photo-tools button')")
        time.sleep(0.8)
        image = app.shot()
        label, approve = app.box(".the-label", 6), app.box('[data-key="approve"]')
        save(
            "08_ret",
            image,
            boxes=[label, approve],
            circles=numbered(corner(label), above(approve), left_of(app.box('[data-key="skip"]'), 14)),
        )


def finish(app):
    """Answer the rest, as a user would."""
    while app.js("!!document.querySelector('.window.review')"):
        time.sleep(0.5)  # "Godkend" does nothing before the label has been seen
        app.js("document.querySelector('[data-key=\"approve\"]')?.click()")
        time.sleep(0.4)
        if app.js(
            "document.querySelector('.window.review') && "
            "document.querySelector('[data-field=\"stand\"]')?.value.length !== 1"
        ):
            app.write('[data-field="stand"]', "B")
        app.js("document.querySelector('.checks .button')?.click()")
        time.sleep(0.4)
    app.wait("document.querySelector('.window.done [data-key=\"open\"]')")


def classic(folder):
    with demo_app("native", folder, REVIEW) as app:
        app.wait("document.querySelector('.tally') && !document.querySelector('.bar')")
        app.click('[data-key="review"]')
        wait_for_review(app)
        save("11_design_classic", app.shot())


def google_sheet():
    """The shop's sheet after pasting: drawn from demo rows (see demo_sheet.py).
    Label Miner leaves Varenummer (A) and Pris pr stk (I) empty."""
    rows = [("", *row[1:7], "") for row in demo_sheet.DEMO_ROWS]
    sheet = demo_sheet.render(rows, batch="24-9", selected=False, red_without_price=False, batch_price="")
    last_row = 2 + len(rows)
    batch_row = sheet.cell(0, 2)
    filled = sheet.cell(1, 3, 7, last_row)
    column_a, column_i = sheet.cell(0, 3, 0, last_row), sheet.cell(8, 3, 8, last_row)
    path = SHOTS / "05_google_sheet.png"
    annotate(
        sheet.image,
        scale=1.1,
        boxes=[batch_row, filled, column_a, column_i],
        circles=[
            (1, (batch_row[2] + 22, (batch_row[1] + batch_row[3]) // 2)),
            (2, (filled[2] - 40, filled[3] - 20)),
            (3, ((column_a[0] + column_a[2]) // 2, column_a[1] + 40)),
            (3, ((column_i[0] + column_i[2]) // 2, column_i[1] + 40)),
        ],
    ).save(path)
    print(path.name)


def take_all():
    """Every screenshot, saved in SHOTS."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="label_miner_manual_", ignore_cleanup_errors=True) as temp:
        folders = [Path(temp) / name / "24-9" for name in ("label", "classic")]
        for folder in folders:
            folder.mkdir(parents=True)
            for name, _ in DEMO:
                shutil.copy(demo_data.PHOTOS / name, folder / Path(name).name)
        with ThreadPoolExecutor() as pool:
            jobs = [
                pool.submit(google_sheet),
                pool.submit(start_and_settings),
                pool.submit(whole_batch, folders[0]),
                pool.submit(classic, folders[1]),
            ]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    take_all()
