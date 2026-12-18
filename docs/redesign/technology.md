# Front-end technology: recommendation

Draft, 18 December 2026. Goes with `concept.md` and the mockups in `index.html`.

## The constraints

- Windows and macOS (Apple chip) from one codebase, built by the existing GitHub Actions release
  (`build.yml`: PyInstaller, then Inno Setup on Windows and a dmg on the Mac).
- The core stays Python: RapidOCR on onnxruntime, OpenCV, Pillow with HEIC, the Storefront
  lookups. It is most of the download: of today's 271 MB program folder, OpenCV is 112 MB,
  onnxruntime 38 MB and RapidOCR with its models 32 MB. Tk and its data are about 10 MB.
- Screen readers must work. Python's Tk doesn't support them today. (Tk 9.1, from autumn 2026,
  adds screen reader support through `tk accessible`, but Python ships Tk 8.6/9.0, and the
  custom-drawn parts of today's UI, such as the product cards, wouldn't be covered.)
- Non-technical users: it must start quickly, install like any program, and look at home.

## The options

| | **pywebview + HTML/CSS/JS** | PySide6 (Qt) | Tauri + Python sidecar | Electron + Python sidecar | Stay on Tk |
| --- | --- | --- | --- | --- | --- |
| How it draws | The system's own web view: WebView2 (Edge) on Windows, WKWebView (Safari) on the Mac | Qt Widgets, with native-looking styles on both | The system web view, in a Rust shell | Its own Chromium | Tk with sv-ttk |
| Install size vs. today | About the same: Tk out (−10 MB), pywebview with pythonnet (Windows) or pyobjc (Mac) in, a few MB to ~20 MB. *Estimate; the prototype build will measure it* | +60–100 MB (Qt libraries). *Estimate* | Shell +5–10 MB, but the Python sidecar is still ~270 MB | +90–110 MB per platform (Chromium) | Same |
| Start time | Window in well under a second; the web view starts while the OCR models load, as today. *To be measured* | Fast | Fast shell; the sidecar starts as today | Slowest (Chromium + Node) | Fast |
| Native feel | Good if designed for it: native window, menus, file dialogs, drag and drop with full paths. Controls are drawn in CSS | Best of these for standard controls (Windows 11 and macOS styles) | Very good: native menus, file associations, open-on-Dock-icon, updater | Like the web view, more memory | Fair; never quite native on either |
| Screen readers | Good: semantic HTML and ARIA, exposed by WebView2 (UI Automation) and WKWebView (VoiceOver) | Good for standard widgets; custom-painted ones need extra work | Good (same web views) | Good | None in Python's Tk today |
| Design freedom | Full: all three directions are straightforward in CSS | Good for direction A; B and C mean custom painting and style sheets | Full | Full | Low; today's look is near its ceiling |
| Effort | Medium: new UI in HTML/JS, the core called in-process | Medium-high: new UI in Qt, Python only | High: Rust + npm + Python in CI, two processes, an IPC protocol | High, as Tauri, with a larger download | Low |
| How it calls the core | **Directly, in the same process**: JavaScript calls Python methods (`window.pywebview.api.approve(...)` returns a promise); Python pushes progress to the page | Directly; Qt signals | JSON over stdin/stdout or a local socket to a separate Python program | As Tauri | Directly |
| CI and packaging | Unchanged: PyInstaller has a hook for pywebview; no npm, no Rust | Unchanged; PyInstaller hooks for PySide6 | Rust toolchain, npm, and a PyInstaller sidecar per platform | npm, electron-builder, a PyInstaller sidecar | Unchanged |

## Recommendation: pywebview, with plain HTML, CSS and JavaScript

It is the only option that gives screen readers, full design freedom and a native window while
keeping everything else as it is: one Python program, one process, the same PyInstaller build and
the same release workflow. The front end calls the core as ordinary Python, so the clean interface
the codebase review is giving the core is all it needs.

How it would be set up:

- **Front end:** `src/label_miner/web/` with `index.html`, CSS and a few ES modules. No npm and no
  bundler, so CI stays Python-only and there is nothing to build. The tokens become CSS custom
  properties; light and dark follow `prefers-color-scheme`.
- **Bridge:** one Python class exposed to the page (`js_api`), a thin layer over the core:
  `choose_photos`, `start_batch`, `record`, `search`, `approve`, `skip`, `reread`, `rows`,
  `open_excel`, `copy_rows`. Progress goes to the page as events from the core's worker threads.
  Records travel as JSON.
- **Photos:** the web views can't show HEIC, so Python serves a screen-sized JPEG of each photo
  (Pillow and pi-heif are already in the core) through pywebview's local server. That also makes
  the review photo faster than today's full-resolution redraws.
- **Native parts kept native:** the window, the menu bar with Danish names and shortcuts, file and
  folder dialogs, drag and drop of photos with their full paths, opening the Excel file.
- **Tests:** the core keeps its tests. The page is tested in a headless browser against a fake
  bridge, which replaces today's Tk tests (`test_ui.py`, `test_app.py`).

Risks, which the prototype has to settle first:

1. **Photos dropped on the Mac app icon.** pywebview's Cocoa app delegate doesn't handle
   `application:openFiles:`. It can be added through pyobjc, which pywebview already uses.
2. **WebView2 on older Windows 10.** It is part of Windows 11 and comes with Edge updates on
   Windows 10, but a machine without it needs the installer to fetch it (Inno Setup can check
   and run Microsoft's small bootstrapper).
3. **Size and start time** are estimates above; the prototype build measures both on Windows and
   the Mac.
4. **Look on each platform.** CSS controls must follow the platform's font and conventions
   (button order in dialogs, focus rings). Direction A depends on this the most, B and C the least.

## When another choice would be better

- **PySide6**, if the owner wants the most native-looking controls and would rather not have any
  HTML in the project. It costs more download and makes directions B and C harder.
- **Tauri**, if Label Miner grows into more than one window and an updater, or the core may one
  day move off Python. The front end from the pywebview prototype would carry over almost
  unchanged, since both use the system web view.
- **Staying on Tk** only if screen readers aren't a requirement after all.
