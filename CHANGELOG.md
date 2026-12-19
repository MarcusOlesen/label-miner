# Changelog

## 4.1 - 2026-12-19
- When the number is corrected after a product was picked, "Godkend" asks first. Before, the label could be
  approved with the old number's product, price and link, and the product was remembered for the new number.
  The same goes for a product found by searching for another number than the label's.
- "Godkend" also asks when the number, the name or the order number has been emptied.
- When several photos of one item become one row and one of them was skipped, the row keeps the approved
  photo's price, and its comment says that not every photo has been reviewed. Clicking the row opens the
  skipped one. Before, the comment or the price could be missing.
- "Åbn Excel-filen, når den er gemt" works again. It did nothing in 4.0.
- An unexpected error while products are looked up again no longer leaves the batch reading for good.
- Errors are written to a small log file, `label-miner.log`, next to the settings. It stays on the computer.

## 4.0.1 - 2026-12-19
- The window opens no larger than the screen has room for. On a small laptop screen, its bottom with
  "Godkend" could be below the edge.
- In the design "Label", products' names are no longer broken in the middle of words when the window is
  small.
- The message about too many searches says to search again, instead of naming a button that isn't there
  any more.
- In the design "Classic", the number in the result is called "MK varenr.". "Varenummer" is another
  column in the Excel file.
- The manual says what the Excel file is called and when Antal must be read. Its picture of "Classic" no
  longer has a white box on the label.

## 4.0 - 2026-12-19
- A new window, built from the ground up and the same on Windows and the Mac. Everything happens in it:
  choosing photos, following the reading, reviewing and copying the result.
- Two designs to choose between in the settings. In "Label", what was read is shown as the label
  itself, and you correct it there. In "Classic", the labels are in a list and you correct them in
  fields.
- The result is shown as the rows that go into Google Sheets. Click a row to correct its label; the
  Excel file is saved again by itself.
- The search follows the label: correct a letter in the number or name, and the search has it too. You
  can still search for something else without changing the label. A search only offers products to
  pick; one that finds nothing changes nothing.
- When the number has been corrected but the price is still the old number's, "Godkend" says so first.
- Easier to review from the keyboard: Enter approves, 1-9 picks a product, and the arrow keys go to
  the next or previous label.
- "Auto", "Lyst" and "Mørkt" are still in the settings, and so is forgetting the remembered products.
- A new manual that begins with the five steps of everyday use. The details come after.
- Clearer Danish throughout the app.
- A damaged entry among the remembered products no longer makes every photo of its label fail.
- On a Mac, photos can't be dropped on the app's icon in this version. Drop them in the window.

## 3.3 - 2026-12-17
- The app follows the computer's dark or light setting, even when it changes by itself in the
  evening. "Lyst eller mørkt" in the settings can still fix it to one of them. Anyone who has
  changed a setting before keeps the look they had.
- Questions have buttons that say what they do, such as "Godkend alligevel" and "Gem ikke", instead
  of yes and no. Where something could be lost or approved by mistake, Enter cancels.
- On a Mac:
  - A menu bar in Danish with everything the app can do, and the usual shortcuts. Before, it was one
    made for developers, in English.
  - An icon in the Mac's own shape, sharp at every size.
  - Photos dropped on the app's icon start the next batch when the last one is finished. While there are
    labels left to review, the app says so instead of doing nothing.
- If the text recognition can't be started, the start screen says what to do about it.
- The green button reacts while it is pressed, and the explanations behind ? can be reached with Tab.

## 3.2 - 2026-12-17
- A new look for both windows. The main window has one panel that says how far the batch is and
  what to do next, with the button for it. The list has columns, keeps the photos' order and shows
  every photo from the start.
- "Læs flere billeder" starts the next batch without restarting the program.
- In the review window the fields are always in view above "Godkend og næste", however many
  suggestions there are; only the question and the suggestions scroll. Before, long lists pushed
  the fields out of view, so a label could be approved without them being seen.
- The review window works from the keyboard: Tab and space pick a product, Ctrl+Enter approves.
- When the Excel file can't be saved because it is open in Excel, the panel says so, and "Gem igen"
  saves it once it is closed.
- Easier to read: every text has a contrast of at least 4.5:1 (the light look had 2.4:1), and the
  app is sharp on screens set to 125 or 150 %. The title bar follows the dark or light look.
- Label Miner runs on a Mac with an Apple chip.
- The programs are on a downloads page, built and checked by GitHub for every new version.
- HEIC photos are read with pi-heif, the same library without its encoder, so the programs have
  no GPL parts. The 338 HEIC photos at hand are read identically.

## 3.1.1 - 2026-12-17
- Three rules from 3.1 are removed or tightened, as they fitted a few photos rather than labels in
  general. 321 of the 380 photos are approved automatically instead of 324.
  - The words in a product's link no longer count as its older name. A product made as a copy keeps
    the other's link: a label saying "Eden spisebordsstol" was accepted with the number of "Eden counterstol".
  - When number and name are two variants of the same product (two colours), either can be the
    mistake, so neither is selected for the user.
  - A longer code in front of the item number isn't skipped any more; such a label goes to review.
- Checked against the shop's recorded products (444, with 7,438 variants), and not only the photos: in
  a random sample of 1,000 names and every name with a Ø, none was accepted with another product's
  number because of a misread Ø, æ, ø or å, or because it was in German.

## 3.1 - 2026-12-16
- Far fewer labels to review. On 380 photos from eleven deliveries, 324 are now approved
  automatically instead of 267. Every newly approved label was checked against its product, and the
  ones that are also in two finished sheets agree with them.
- Labels from the German shop get the Danish product. Both shops use the same item numbers, so the
  number finds it on moebelkompagniet.dk, and a small word list (`names.py`) checks that the German
  name agrees ("Dunkelbeige" is "Mørk Beige", "Esszimmerstuhl" is "spisebordsstol"). A word that isn't in
  the list sends the label to review.
- Ø is understood in more of the ways it is misread: "∅130", "|130", "/0130" and "6130", as well as
  "0130". So are æ, ø and å read as plain letters ("egetrae", "Roget"), and words split differently
  ("butterflyudtræk", "butterfly udtræk").
- Mistyped item numbers: when the number belongs to another product, or is one slip away from the
  right one, and the label has the whole name of exactly one product, that product is selected
  already in the review window and the right number is filled in. The label still goes to review, so
  the user presses "Godkend". A supplier's code ("UE 45990201") is kept as printed.
- A product the shop has renamed since the label was printed is recognised by its number: "Røget
  egetræ" is now "Espresso egetræ", and the old words are often still in the product's link.
- Tilted labels are read in the right order, and a label with something missing - typically one
  photographed upside down, or crumpled - is read once more, close up and turned upright. That
  takes as long as reading another photo, but only 11 of the 380 photos needed it. The review window shows
  upside-down labels the right way up.
- "LAGERVARER" counts as an order number, like "LAGERVARE". A longer code in front of the item
  number is no longer taken for it.
- The webshop lookup works again. The shop has closed the public product list the app downloaded,
  and opened its Storefront API for it instead, without a key. Each label is now looked up there:
  one search for the number, and one for the name only when the number doesn't settle it. The
  matching rules are the same. An answer is reused for an hour; a busy shop or a lost connection is
  tried again after 2 and 8 seconds, and then left alone for a minute. When the shop refuses, the
  message gives the error code (e.g. "HTTP 403"), which the shop has asked for.
- Labels the shop didn't answer for are looked up once more when the whole batch is read, so a
  short break in the connection doesn't leave them all for the user. "Søg på hjemmesiden igen" and
  "Læs billedet igen" always ask the shop, also right after a failure.
- Item numbers like "T1 T-LIS-C-R-DT19" (some Lissabon sofas) are read from the label; before, they
  ended up in the product name.
- The test photos' webshop answers are recorded again from the new API. Since November the shop has
  renamed one of the products and removed another, so those two labels now go to review, and a part
  of a sofa that wasn't in the old recording is now confirmed.
- Fix: a line break inside a field - for example a product name copied from the webshop's page
  and pasted into the review window - split the row in two when "Kopiér resultat" was pasted into
  Google Sheets: the rest of the name landed in column A and every column after it moved one to
  the left. Fields now turn a pasted line break or tab into a space, and every cell of the export
  is kept on one line whatever its source.
- The settings are a page of the main window instead of a window of their own: the ⚙ on the start
  screen shows them in place, and the back arrow (or Esc) returns.
- New setting, "Slå varer op på hjemmesiden automatisk" (on): off, the webshop isn't asked while the
  photos are read. Labels get no price, link or suggestions, and only go to review for what the
  label itself lacks. "Søg på hjemmesiden igen" in the review window still works.
- The review window only shows Antal when "Brug labelens Antal som STK" is on; otherwise it isn't
  used, and its value is kept as read.
- Less stutter. While a batch is read, each of the three OCR workers used every core of the PC, so
  the window hardly got a turn; now each gets its share, with one core left over (the same
  fields, and on 12 test photos a little faster). The review window draws the photo from a
  screen-sized copy instead of the full 12-megapixel photo, and draws once when the window is
  resized or the rotation slider dragged, not for every step.
- Fix: on a part of an item in the new design ("101935_2/3"), the item number could be lost. The
  long number is printed large right under "OUTLET · VARENR." and reaches up into that line, so
  the OCR's pieces were joined as one line with the number first, where it isn't looked for. Two
  pieces are now only one line when they sit side by side, never on top of each other. Tested on
  all 243 label photos: the two labels from 17/11 that lost their number are read right, and
  nothing else changes.
- Fix: with "Brug labelens Antal som STK" off, a new label whose Antal couldn't be read still went
  to review ("Nogle felter kunne ikke læses: antallet") - for a field that isn't used, and that the
  review window doesn't show. Antal now only matters when the setting is on. The word Antal is no
  longer one of the words used to tell two labels in one photo (the other three tell that), and
  the order number is the number after ORDRE NR. - a misread "Antal" after it ("151153 Atal: 1")
  no longer makes it look unusual.
- A part of an item is written "OBS: delvis vare (1/2)" instead of "(del 1/2)" - in the export,
  the review window's question and its warning.
- `tools/run_label_tests.py --labels-only` checks how every real label photo is read, without the
  webshop, against an answer key in `data/labels/` (see the README).
- The tests' windows are invisible, so a test run doesn't flash windows across the screen
  (LABEL_MINER_SHOW_WINDOWS=1 shows them).

## 2.5 - 2026-11-17
- The webshop no longer blocks a batch. The shop's search allows a short burst and then about one
  search a minute, and each label used several, so 15-40 labels could be refused all at once.
  Instead, the shop's whole catalogue is now downloaded once per batch from Shopify's public
  product list (three requests for about 730 products, a few seconds) and every label is matched
  against it on the PC. The matching rules are the same: on the test photos with the same recorded
  products, every field, price, link, warning and suggestion is identical. The catalogue is
  downloaded again when it is an hour old, so a batch reviewed later gets today's prices; a failed
  download is tried again after a minute, not for every label.
- The product list refuses requests that come too fast as well, so its pages are fetched two
  seconds apart, and when the shop is busy the download waits (5, 15, then 30 seconds) and asks
  again before giving up. The status line says what is happening meanwhile ("Hjemmesiden har
  travlt – prøver igen om 15 sekunder…"), so the window doesn't look frozen.
- Supplier codes the shop's search didn't find are found when they are a variant's SKU (with
  today's catalogue: the Cholet bedside table, "AY 0000108453").
- The setting "STK = labelens Antal" moved from the start screen to a settings window, opened with
  the ⚙ icon in the top left corner, and is now called "Brug labelens Antal som STK": a switch, with
  a ? next to it that explains the setting when the mouse rests on it.
- More settings in the same window, grouped as Eksport, Gennemgang and Udseende, each remembered
  between runs:
  - "Gem Excel-filen automatisk" (on): off saves no file; the result is copied instead.
  - "Gem i": next to the photos as before, or a folder of your own ("Vælg mappe…"). A chosen
    folder that is gone (a USB stick, a network drive) means the file is saved next to the photos.
  - "Åbn Excel-filen, når den er gemt" (off): opens the file the first time it is saved. A file
    that can't be saved again because it is open in Excel now says so.
  - "Husk valgte varer" (on): off remembers nothing and suggests nothing from earlier picks. "Glem
    alle" forgets every remembered product.
  - "Mørkt udseende" (on): off switches to a light look, straight away. The review window follows
    it too.
- The manual has a page about the settings.

## 2.4 - 2026-11-15
- "Søg på hjemmesiden igen" in the review window only fills in the fields, like picking a product
  card: nothing is saved to the label until "Godkend". Before, a search wrote the found product's
  name and price into the label straight away, so skipping after correcting the number left the
  old number next to the new product's price in the export.
- A search keeps what was typed: a corrected name stays when no product is certain, and a price
  typed by hand is never replaced. A search that fails (no connection, too many searches) changes
  nothing. The button keeps its name, "Søg på hjemmesiden igen", which the error message refers to.
- Internally, a photo's label, the webshop's products and the lookup's answer are typed records
  (`records.py`), and each label design is one class (`designs.py`) that recognises its own text,
  finds its lines and reads its fields - so another design can be added in one place. The
  program reads every test photo exactly as before.

## 2.3 - 2026-11-10
- The new label design (left-aligned, "OUTLET · VARENR.", "ORDRE NR.", "Antal" and "Stand") is read.
  Both designs are supported side by side: each photo's design is told by the words on the label
  (VARENR. or ORDRE NR. in capitals mean the new one). The new design's lines are those that start
  inside the area its words mark out, measured along the label's own lines, so box print,
  handwriting and a tilted, curved or sideways label are handled. Old labels are read as before.
- "Antal" is read. STK is still one per photo by default; a setting on the start screen, "STK =
  labelens Antal", makes each photo count as its label's Antal instead (for one photo per label
  rather than per piece; a label without Antal counts one). The setting is remembered between runs,
  in `%APPDATA%\Label Miner\settings.json` - the app's first saved setting. Photos of the same item
  (number, order number, STAND) still make one row. With the setting on, when several photos of one
  item say Antal 2 or more, the comments column asks to check STK, as the same pieces may be counted
  twice - with no number in the note, as Label Printer reads that column's highest number as the
  recommended price. The review window has an Antal field. A new label is reviewed when its Antal
  can't be read as a whole number ("1O", "2 4"), or when one of its words appears twice - two labels
  in one photo, where the second would otherwise be lost.
- An "à" in the name is read as "å" (RapidOCR reads "Blå" as "Blà").
- The 4-11 batch (28 new-design labels, 1 old) is in the test photos: every field of all 29 labels
  is read right, 26 are approved automatically (25 new, 1 old) and nothing wrong is approved. The
  other 3 aren't on the webshop.
- The item number picks the variant: on the webshop every variant (colour, size) has the item number
  as its SKU, so the label's number says which variant it is - also when the name doesn't give the
  colour, as new labels often don't. The label's name must still agree with that variant, or the
  label is reviewed, with the number's variant as the first suggestion. A typed number alone fills
  in its exact variant. On every older fixture photo the SKU is the variant verified by hand; on the
  4-11 batch it takes the new design from 7 to 25 of 28 approved automatically. A label without its
  colour now depends on its number alone for the colour: sibling colours often have neighbouring
  numbers (Curve 103484 Brun, 103485 Beige), so a misread digit would give the wrong colour.
- The label guide shows the new design.
- Remembered choices: when a label is approved in the review window with one of the webshop's
  suggestions picked, that product is remembered for the label's number (supplier prefix included)
  and name, in `%APPDATA%\Label Miner\choices.json`. The next label with the same number and name -
  a repeating German label, a supplier code the shop doesn't know - gets that product first, already
  selected and marked "valgt før (2 gange)", with today's price. It is only a suggestion: the label
  still goes to review, and a label approved automatically is never changed by it. A remembered
  product the shop no longer has, or has renamed, is not offered. Picking another product for the
  same label replaces the remembered one. A typed price without a picked product is not remembered.
- "Søg på hjemmesiden igen" with only an item number typed (no name) now fills in the fields: a
  product with one variant fills in name, price and link; several variants are all offered as cards
  - unless one variant has the number as its SKU, which is then filled in (see above). Before, an
  empty name matched nothing, so nothing was filled in. Such a result is only a suggestion - the
  label still needs "Godkend" - and a part of an item still gets no price.
- When the webshop refuses a search for being one too many (HTTP 429), the message says so and to
  wait a minute and search again, instead of a bare error. The review window shows why a search
  failed, under the button.

## 2.2 - 2026-11-02
- Clicking a row that waits for review opens that label, not the next one in line.
- OCR runs on RapidOCR directly instead of through Docling: no PyTorch, no layout model and no
  model download (the models ship inside the rapidocr package), so the install and the installer
  are much smaller, the app starts in seconds instead of about a minute and a half, and each photo
  is read about 4x faster.
- Finding the label among RapidOCR's text: a line the OCR splits in two pieces is joined again,
  and tilted print on the box is no longer taken for part of the label (it once ended up in the
  order number). Each line of text is its own block; the label is still picked out by its centred
  lines, with the centre-line limit retuned to 0.12 label widths.
- An order number that isn't a number (also "#DE 2021"), FRA LAGER or LAGERVARE - for example
  "Uden ordre nr." - is sent to review.
- Only part of an item ("1/2") is approved automatically when the webshop confirms the item by
  its number and name, like any other label: it gets the shop's name and link, and "OBS: delvis
  vare (del 1/2)" instead of a price. Other parts are still reviewed.
- Measured on 195 real photos against 2.1: nothing wrong is approved, 8 more labels are approved
  automatically and 3 more are reviewed.
- Code: clearer names in `ocr.py` and `shop.py`, and functions used only inside their own module
  start with `_`.

## 2.1 - 2026-09-25
- A Danish user manual, generated from screenshots of the real app, opened by "? Hjælp" buttons on
  the start screen, the main window and the review window. The installer includes it.
- The code is split into a package (`src/label_miner`), with offline tests, CI and a documented
  build.

## 2.0.1 - 2026-09-25
- At startup, extraction folders left in `%TEMP%` by sessions that didn't close normally are removed.
  Each session marks its folder with its process id, so a folder that a running Label Miner still
  uses is never touched.

## 2.0 - 2026-09-25
- The version number is shown in the title bar.
- Photos or a zip given on the command line (for example dropped onto the desktop icon) are
  processed right away.
- A new Danish installer that closes a running Label Miner and cleans up after v1.0.

## 2.0 beta 2-5 - 2026-09-24
Feedback from the first user test:
- Clicking a chosen suggestion again undoes the choice.
- No automatic pop-up: a "Gennemse labels (N)" button opens the review window, and closing it keeps
  the current label and its edits for later.
- The result list no longer jumps while photos are read.
- "1/2", "2/2" mean *only part of the item*: never priced, always reviewed, noted as
  "OBS: delvis vare (del 1/2)".
- Root-cause fix for a wrong zoom: one Docling text item can combine pieces of text from different
  places in the photo, and only the first piece's position was used. Every piece is now its own
  block.
- Sideways labels are read a second time turned upright (only those photos).

## 2.0 beta - 2026-09-24
A rework, measured against an answer key for 62 real photos
(see [docs/case-study.md](docs/case-study.md)):
- **Reading:** each photo is OCR'd once, and only the text lined up with the label's OUTLET/STAND
  lines is kept, in reading order. Stray stickers, box print and sideways labels no longer end up in
  the fields.
- **Parsing:** MK numbers, parts of an item (`101338_1/2`) and supplier codes (`UE 45990201`,
  `VN 19987-330`).
- **Webshop:** search by number, with the name search as a checked fallback; number/name conflicts
  are detected; no guessed prices.
- **Review window:** one plain question per label, product picture cards, a single green "Godkend"
  button, photo tools under the photo, and a zoom on the label.
- **Result:** 20 of 62 photos to review (was 38), 42 correct automatic approvals, 0 wrong ones.

## 1.1 - 2026-09-24 (experiment, reverted)
- Auto-crop: find the white label with OpenCV and OCR only the crop. It removed stray text but
  clipped some labels and scrambled the line order on others: 40 of 62 to review, worse than 1.0.
  Replaced by the approach in 2.0.

## 1.0 - 2026-09-18
- First version in use: Docling/RapidOCR reads each label photo, regex parsing, webshop lookup,
  review window and Excel export. 38 of 62 test photos needed review; 0 wrong automatic approvals.
