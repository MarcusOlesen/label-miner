# Label Miner

A desktop app for Windows and the Mac that reads the price labels on photos of furniture, finds each product on the
shop's webshop and exports a spreadsheet: a batch of photos becomes rows ready to paste into the
shop's Google Sheet. It only asks a person about the labels it isn't sure of.

![A label in review: one plain question, the photo zoomed in on the label, what was read set as the same label, and the webshop's suggestions with pictures](docs/images/review-window.png)

It is the first half of a two-step workflow at a furniture outlet. Label Miner fills the sheet from
photos of incoming items; [Label Printer](https://github.com/MarcusOlesen/label-printer) prints the price labels from
that sheet.

## Download

These always download the [latest release](https://github.com/MarcusOlesen/label-miner/releases/latest):

- **Windows:** [Label-Miner-Setup.exe](https://github.com/MarcusOlesen/label-miner/releases/latest/download/Label-Miner-Setup.exe)
- **Mac** with an Apple chip (M1 or newer): [Label-Miner-Mac.dmg](https://github.com/MarcusOlesen/label-miner/releases/latest/download/Label-Miner-Mac.dmg)

The programs aren't signed with a paid certificate, so Windows and the Mac both warn the first time.
The downloads page and the [manual](docs/Label-Miner-Vejledning.pdf) (in Danish) say what to click.
[CHANGELOG.md](CHANGELOG.md) lists what is new in each version.

## How it works

```mermaid
flowchart LR
    A["Photos<br/>(zip from Google Drive)"] --> B["OCR<br/>RapidOCR"]
    B --> C["Keep the label's own text<br/>anchored on its printed words,<br/>in reading order"]
    C --> D["Parse the fields<br/>number, name,<br/>order no., STAND, Antal"]
    D --> E["Find the product<br/>on the webshop:<br/>by number, checked against the name"]
    E -->|certain| F["Approved"]
    E -->|not certain| G["Review window<br/>one plain question"]
    G --> F
    F --> H["Excel export<br/>+ copy for Google Sheets"]
```

Two label designs are in use side by side. The new one (November 2026) is left-aligned, with a
word in front of each field:

```
OUTLET · VARENR.
103469
Roots sofabord, Ø80
ORDRE NR.
156146
-----------------------
Antal: 1        Stand: B
```

The old one has every line centred:

```
106466 - Sevilla U-sofa, venstrevendt
Loop Mørk Beige
OUTLET
142415
STAND: B
```

- **Reading (`ocr.py`, `designs.py`).** Each photo is OCR'd once. Photos contain much more than the label
  (shipping labels, box print, other stickers), so only the label's own lines are kept. The design
  is recognised by its words: **VARENR.** or **ORDRE NR.** mean the new one. On a new label the words
  VARENR., ORDRE NR., Antal and Stand mark out its area, and only parallel lines starting inside
  it are kept; on an old label, the lines centred around **OUTLET** and **STAND**. The lines are
  then ordered by their position on the label. Sideways labels are detected from the same geometry
  and read a second time, turned upright. A label with a field missing is also read a second time,
  close up.
- **Parsing (`designs.py`, `parsing.py`).** A new label's fields are read from the word in front of
  each, **Antal** included. STK is one per photo, or each photo's Antal when the setting "Brug
  labelens Antal som STK" is on (it is off by default).
  The parser handles the number formats found on real labels: MK numbers, parts of an item
  (`101338_1/2`) and supplier codes (`UE 45990201`, `VN 19987-330`). It also undoes the OCR
  slips that are safe to undo.
- **Matching (`shop.py`, `names.py`).** Each label is looked up through the shop's Storefront API (Shopify),
  which the shop has opened for this without a key: one search for the number, and one for the name
  only when the number doesn't settle it. A price is only filled in when it is
  certain: the label's number is the SKU of one variant (colour, size), and every word of the
  label's name is in that variant's name - allowing for what the OCR misreads, and for the German
  shop's labels, which have the same item numbers. A name-only match, or a number and name that point to
  different products, becomes a question instead of a guess, with the product that has the label's
  whole name already selected.
- **Reviewing (`review.py`, `session.py`, `web/`).** Each doubtful label gets one plain question in Danish, with
  the webshop's likely products as picture cards. A product the user picked for the same label
  (number and name) before comes first, already selected (`choices.py`) - a suggestion only.
  Nothing is saved until the user presses "Godkend".

![A batch that has been read: every photo is shown as the label on it, marked ready with its price, or with the question to review](docs/images/main-window.png)

## Results

Measured on 62 real photos against a hand-verified answer key:

| | Version 1.0 | Version 2.x |
|---|---|---|
| Wrong, but approved automatically | 0 | **0** |
| Sent to review | 38 (18 unnecessary) | **20 (all expected)** |
| Correct, approved automatically | 24 | **42** |
| Reviews where the right product wasn't offered | 21 | **0** |

How these numbers were reached is described in [docs/case-study.md](docs/case-study.md). It covers
the answer key, an auto-crop experiment that made things worse and was reverted, and a root-cause
fix in how OCR text is positioned.

## Tests

The tests run the real pipeline without the OCR engine or the internet. OCR results and the webshop's
answers are **recorded** in `tests/fixtures/`. The OCR recordings are keyed by the decoded
image pixels, so any change in what the app would send to OCR shows up as a missing recording, not
as a stale result. The webshop's answers are keyed by the question; after a change to what the app
asks, `LABEL_MINER_RECORD_SHOP=1` records the missing ones (see `tests/harness.py`).

- `test_regression.py` scores every fixture photo against the answer key. No label may be approved
  automatically when it is wrong, parts of an item are never priced, and sideways labels are read
  correctly.
- `test_parsing.py` covers the parser and the webshop name matching, using tricky real examples.
- `test_batch.py` covers zip extraction, the export rows and the temp-folder clean-up, which never
  touches a folder another running instance uses.
- `test_ui.py` and `test_app.py` (marked `gui`) test the review window's behaviour, and a whole
  batch driven through the main window from photos to Excel. They are about the old windows.
- `test_session.py` and `test_label_edit.py` cover the same rules without any windows, and `test_web.py`
  what is between them and the page: what it is served, and a batch from photos to Excel.
- `test_next_step.py` covers what the main window says to do at each point of a batch, and
  `test_theme.py` that every text colour can be read, in both looks.

GitHub runs them on Windows and on a Mac for every push.

`tools/run_label_tests.py` runs the same scoring over a larger, private photo set. With
`--labels-only` it checks how the labels are read on every real photo there is, without the
webshop: `data/labels/` (not in git) holds the batches, their recorded OCR and an answer key.
Run it after any change to the OCR, the line order or the parsing:

```
python tools/run_label_tests.py data/labels --labels-only
```

A new batch goes in as its own folder; `--record-ocr --add-new` then reads it once and adds its
labels to the answer key, marked `"checked": false` until they have been looked over.

## Getting started

Requires Python 3.10+ on Windows or a Mac. (On a Mac, use Python from python.org: the one that comes
with it has an old Tk. Activate with `source .venv/bin/activate`.)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev,gui] -c requirements.txt   # enough for the tests
pytest
ruff check . && ruff format --check .

pip install -e .[ocr,gui] -c requirements.txt   # the OCR engine (RapidOCR, models included)
python -m label_miner                           # start the app (--debug prints what it reads)
python -m label_miner.ui                        # the old windows, to compare with
```

## Project layout

```
src/label_miner/
  config.py       constants: shop URL, sizes, workers, export columns
  settings.py     the user's settings, kept in a small JSON file
  system.py       what differs between Windows and the Mac
  mac.py          what Tk can't do on a Mac
  choices.py      products the user picked for a label, suggested first next time
  records.py      the typed records: Label, Candidate, ShopResult, Record
  ocr.py          OCR engine, text blocks, the label's lines in reading order
  geometry.py     where a line of text sits and the direction it runs in
  designs.py      the label designs: recognising one, its lines, its fields
  parsing.py      what the designs share: number formats, OCR slips, parts
  names.py        comparing a label's name with the shop's: OCR slips, German, renamed products
  shop.py         asking the webshop's API, and the matching rules
  pipeline.py     one photo end to end
  review.py       the question shown for a doubtful label
  batch.py        zip extraction, temp-folder clean-up, export rows
  session.py      one batch from photos to Excel, without windows: what a front end calls
  label_edit.py   one label in review: its fields, the picked product, what must be right first
  progress.py     how far the batch is, and what to do next
  photo_edit.py   the photo as it is shown, turned or cut
  web/            the window (pywebview: the system's browser engine, in a window of its own):
    app.py            the window, and what the page can call
    server.py         the page's files and the photos, for this computer only
    static/           the page, in plain HTML, CSS and JavaScript; nothing to build:
      app.js            its state, what the user can do, the keys
      parts.js          what both looks share
      look-label.js     the look "Label" (label.css): the label is set as its design says, and
                        corrected there. A new design's Layout in designs.py is all it needs
      look-native.js    the look "Classic" (native.css): a list, the photo and fields
      label.js          a label drawn from its Layout
      photo.js          the photo: zoom, turn, cut
  ui/             the old Tkinter windows (python -m label_miner.ui):
    app.py            the main window, and reading a batch in the background
    results_list.py   the list of photos
    settings_page.py  the settings
    review_window.py  one doubtful label: the question, the fields, the verdict
    product_cards.py  the webshop's suggestions
    photo_view.py     the photo: zoom, turn, crop
    dialogs.py        questions and messages
    menu_bar.py       the Mac's menu bar
    theme.py          colours, fonts and small shared widgets
tests/            pytest suite, replay harness and fixtures
tools/            regression run over a private photo set, check of the built programs
docs/manual/      generators for the Danish manual, guides and practice pack
packaging/        PyInstaller spec, Inno Setup installer, build scripts
```

Each label design is one class in `designs.py` (`LabelDesign`): it recognises its own text, picks
its lines out of the photo and splits them into a `Label`. A new design is a new subclass added to
`DESIGNS`.

The user interface is in Danish, as the app is used in a Danish shop. Code, comments and docs are
in English.

How to release a new version and build the manual is in [AGENTS.md](AGENTS.md).

## License

[MIT](LICENSE). Third-party licences, including a note on the HEIC libraries, are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
