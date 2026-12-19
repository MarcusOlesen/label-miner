# Label Miner: notes (version 4.1, 19 December 2026)

What isn't in the code: decisions that look odd without their reason, and what is known to be missing.
What the app does and where everything is, is in the [README](README.md). The history is in the
[changelog](CHANGELOG.md).

## Decisions

- **A label is never approved wrongly, at the cost of more to review.** A price is only filled in by itself
  when the number is the SKU of one variant and the name agrees. A rule must hold for labels in general;
  one that only fits a few photos is left out, also when it would approve more (see 3.1.1 in the changelog).
- **The comments column is read by Label Printer**, which takes its highest number for the recommended
  price. So a comment on a row that has a price must not have a number in it (`batch.py`).
- **A part of an item ("1/2") never gets a price.** The other parts may come separately, or not at all.
- **"Godkend alligevel" is there for most checks**, as a supplier's number is rightly not the shop's. Only
  what would give a wrong sheet for certain must be corrected (`Check.blocking` in `label_edit.py`).
- **There are two designs, "Label" and "Classic"**, while both are tried out. When one is chosen, the other
  goes, with the setting `look`.
- **The webshop is asked through its Storefront API**, which the shop has opened for the app. Its version is
  dated (`SHOP_API_URL` in `config.py`), and Shopify supports each for at least a year.

## Known gaps

1. **A batch that isn't finished is lost if the program or the computer stops.** Closing the window asks
   first, but nothing is saved until every label is reviewed. `BatchSession` has everything that would have
   to be saved.
2. **Windows 10 without WebView2.** The window needs Microsoft's WebView2 runtime, which Windows 11 has. The
   installer doesn't check for it, and what happens without it hasn't been tried.
3. **Photos can't be dropped on the app's icon on a Mac.** pywebview has no way to be told of them.
4. **The comments on a skipped label can have an item number in them**, as a warning may quote one. That row
   has no checked price, but Label Printer would read the number as one.
5. **The installer isn't signed**, so Windows SmartScreen warns about it.
6. **The tests run on Python 3.12 and 3.13**, while `requires-python` says 3.10 and up.
