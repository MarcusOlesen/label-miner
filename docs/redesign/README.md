# Label Miner, designed again

Design proposals for a new front end, made before any of it is built.

- [concept.md](concept.md): who uses it, the flow (Start → Læser → Tjek → Færdig), what is cut,
  merged or added compared with version 3.3, the keyboard, and what the front end needs from the
  core.
- [technology.md](technology.md): pywebview, PySide6, Tauri, Electron and Tk compared on size,
  start time, native feel, screen readers, effort and how each calls the core. Recommends
  pywebview with plain HTML, CSS and JavaScript.
- `index.html` and the three direction pages: open them in a browser (they need no server, but
  `python -m http.server` in this folder works too). Each has the four screens in light and dark,
  a Mac or Windows title bar, and its tokens with contrast computed in the page.

| Direction | Review screen |
| --- | --- |
| **A · Hjemme**: looks like the computer it runs on | ![](img/a-review-light.webp) |
| **B · Labelen**: the label is the interface | ![](img/b-review-light.webp) |
| **C · Lyset**: light on the label, calm around it | ![](img/c-review-light.webp) |

All screens are in `img/` (`<direction>-<screen>-<light|dark>.webp`). The photos in the mockups
are drawn stand-ins, not real label photos.
