# Label Miner, designed again: product and interaction concept

Draft, 18 December 2026. Goes with the three visual directions in this folder
(`index.html`) and the technology recommendation (`technology.md`).

## Who and what

**Who.** Staff at a furniture outlet, in Danish. Not technical. They use the app a few times a
week, after a delivery has been photographed, usually on a laptop in the back office, sometimes
with the photos still arriving from a phone. They know the furniture and the labels far better
than they know computers. They care whether the sheet is right, not how it got there.

**The one job.** Photos of price labels in, a checked Excel file out. Everything on screen
either moves a batch towards that file or protects it from a wrong row.

**What "checked" means.** The app approves a label by itself only when it is certain (the
number is the SKU, and the name agrees). Everything else is a question to a person. The design
must never make approving easier than checking: one label, one explicit "Godkend", every time.

## The flow: one window, four states

```
  Start  ──►  Læser  ──►  Tjek  ──►  Færdig
 (photos)   (progress)  (only the   (Excel saved,
                         uncertain)   rows shown)
              │                ▲         │
              └── "Begynd at   │         └── click a row: back to Tjek
                   tjekke" as  │             for that label, saved again
                   soon as one └── reading goes on in the background
                   is waiting
```

1. **Start.** One big place to drop photos, a zip, or a folder, and one button, "Vælg
   billeder…". The OCR models load in the background; the user can choose photos at once, and
   reading starts when the models are ready. If the last batch was left unfinished, a card at the
   top offers to carry on with it.
2. **Læser (reading).** A progress bar with the count and the time left, and a running tally:
   "11 klar · 3 skal tjekkes". Thumbnails fill in as photos are read. As soon as one label
   waits, "Begynd at tjekke" becomes the primary button; reading goes on behind the review. If
   nothing needs checking, the app goes straight to Færdig.
3. **Tjek (review).** One label at a time, in the same window. The photo is zoomed in on the
   label. Next to it: one plain question, the webshop's candidates as numbered cards, and the
   label's fields with the ones the question is about marked. "Godkend" (Enter) and "Spring
   over" at the bottom. A strip shows where you are ("2 af 7") and lets you jump.
4. **Færdig (done).** "Excel-filen er gemt" with the file name, "Åbn Excel-filen" as the primary
   action, "Kopiér til Google Sheets" next to it, then the rows exactly as they stand in the
   file: merged per item, with STK. Skipped labels are marked and have a "Tjek dem nu" link.
   Clicking a row opens that label in Tjek; the file is saved again on "Godkend".

## What to cut, merge or add, compared with version 3.3

| Today | New | Why |
| --- | --- | --- |
| A separate review window on top of the main window | Review is a state of the one window | No window hiding behind another; one set of menus and shortcuts; the flow reads left to right |
| A table of every photo on the main screen while reading | Tally and thumbnails while reading; the table moves to Færdig and shows the **Excel rows** (merged, with STK) | During reading the user only needs "how far" and "how many to check". At the end they need to see what goes into the sheet, not a list of photos |
| A step panel that can hold five buttons | One primary action per state | The next step is always the one obvious button |
| "Søg på hjemmesiden igen", "Genindlæs pris", "Åbn hjemmeside" | One search field above the cards (prefilled with number and name); "Åbn på hjemmesiden" on each card | Searching gives new cards to pick from. It never changes the label by itself, so nothing is saved before "Godkend" |
| Photo bar: two rotate buttons, "Vis hele billedet", "Flere værktøjer", "Læs billedet igen" | Rotate and "Hele billedet" on the photo itself; drag to crop; "Læs igen" appears only once the photo has been turned or cropped. Fine rotation, mirror, reset and the OCR text go in a "⋯" menu | The common tools are where the eyes are; rare ones stay one click away |
| Settings page on the start screen, six items | A settings window (Mac: Label Miner ▸ Indstillinger…, ⌘,; Windows: the gear, Ctrl+,): where to save, STK from Antal, look up on the webshop, remember choices | Settings are changed rarely and shouldn't sit on the start screen |
| "Lyst eller mørkt" setting | **Cut**: the app follows the computer | Both platforms already have this switch; a second one in the app only confuses |
| "Gem Excel-filen automatisk" setting | **Proposed cut**: the file is always saved, and copying is always offered | One less thing to explain; saving a file does no harm. The owner should decide |
| Double-click a row to edit it | Click a row on Færdig; it opens in the same Tjek view | One editor, one way of working |
| "Skift label?" dialog when moving away with unsaved edits | Unsaved edits are kept as a draft for that label until you come back | No question, nothing lost; a draft is still not approved |
| Closing the window loses the batch | The batch is kept on disk; reopening offers "Fortsæt med 24-9 (3 mangler)" | Nobody loses a long review to a closed window or a crash (needs a small change in the core) |
| One zip per batch | Several zips or folders become one batch, named after the first | Deliveries are often downloaded together |
| "?  Hjælp" button on every screen | Help menu, and short hints where a question is asked | The question itself explains the label; the manual is one menu away |

**Never added, on purpose:** "Godkend alle", approving by picking a card, or moving on by
itself after a card is picked. A preselected card ("valgt før", the likely product) is a
suggestion and still needs "Godkend". Enter approves only when every marked field is filled.

## Keyboard

| Key | Does |
| --- | --- |
| Enter | Godkend og næste |
| 1–9 | Pick card 1–9 |
| ← / → | Previous / next label |
| R / Shift+R | Turn the photo right / left |
| F | Whole photo / back to the label |
| ⌘F / Ctrl+F | Search the webshop |
| ⌘O / Ctrl+O | Choose photos |
| ⌘, / Ctrl+, | Settings |

Every command is also in the menu bar (Mac) or the window menu (Windows).

## Accessibility, as a requirement

- Works with VoiceOver (Mac) and Narrator/NVDA (Windows): every control has a name, the question
  is announced when a label opens, and reading progress is announced politely, not every photo.
- Works with the keyboard alone, with a visible focus ring.
- Text follows the system's text size; layouts hold at 200 %.
- Colour never carries meaning alone: every status has an icon and a word.
- Respects reduced motion and increased contrast.

## What the front end needs from the core

The codebase review is giving the core a clean interface. For this front end it needs, roughly:

- `start_batch(paths, settings)` → a batch id; events as photos are read (`read`, `needs_review`,
  `approved`, `lookup_retry`, `finished`), each with a record id.
- A view of one record for Tjek: the question (`review.review_question`), the fields and which
  are marked, the candidates with image URLs, the photo with its turn and label box.
- `search(record_id, text)` → candidates, without changing the record.
- `approve(record_id, fields, candidate)`, `skip(record_id)`, `reread(record_id, turn, crop)`.
- `rows(batch)`, `save_excel(batch, folder)`, `clipboard_text(batch)`.
- `save_session` / `resume_session` for the batch kept on disk.

All of this already exists in pieces (`pipeline.py`, `review.py`, `batch.py`, `choices.py`);
today `ui/app.py` holds the batch state and the queue. Moving that state into the core is what
lets any front end call it.
