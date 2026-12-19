# Third-party software

Label Miner's own code is MIT-licensed (see [LICENSE](LICENSE)). It depends on the packages below,
which users install themselves with pip. The programs on the
[downloads page](https://github.com/MarcusOlesen/label-miner/releases) bundle them.

## Python packages

| Package | Licence | Used for |
|---|---|---|
| [RapidOCR](https://github.com/RapidAI/RapidOCR) | Apache-2.0 | text detection and recognition |
| [ONNX Runtime](https://onnxruntime.ai/) | MIT | runs the OCR models |
| [OpenCV](https://opencv.org/) (opencv-python) | Apache-2.0 | image processing inside the OCR engine |
| [pyclipper](https://github.com/fonttools/pyclipper), [Shapely](https://shapely.readthedocs.io/) | MIT, BSD-3-Clause | text box geometry inside the OCR engine |
| [NumPy](https://numpy.org/) | BSD-3-Clause | arrays |
| [Pillow](https://python-pillow.org/) | MIT-CMU | images |
| [pi-heif](https://github.com/bigcat88/pillow_heif) | BSD-3-Clause (bundled libraries: see below) | iPhone photos (HEIC) |
| [Requests](https://requests.readthedocs.io/) | Apache-2.0 | webshop lookups |
| [openpyxl](https://openpyxl.readthedocs.io/) | MIT | Excel export |
| [pywebview](https://pywebview.flowrl.com/), with [bottle](https://bottlepy.org/) and [proxy_tools](https://github.com/jtushman/proxy_tools) | BSD-3-Clause, MIT, MIT | the window, drawn by Windows' or the Mac's own browser engine |
| [pythonnet](https://pythonnet.github.io/) and [clr_loader](https://github.com/pythonnet/clr-loader) | MIT | pywebview on Windows |
| [PyObjC](https://pyobjc.readthedocs.io/) | MIT | pywebview on a Mac |
| Python | PSF | runtime |

The old windows, which are in the source but not in the programs, use
[sv-ttk](https://github.com/rdbende/Sun-Valley-ttk-theme) and
[tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) (both MIT).

## Fonts

- **[Atkinson Hyperlegible Next and Mono](https://www.brailleinstitute.org/freefont/)**, from the
  Braille Institute, licensed under the SIL Open Font License 1.1. The licence is next to the fonts
  in `src/label_miner/web/static/fonts`.

## Models

The OCR models ship inside the rapidocr package, and so inside the installer:

- **RapidOCR's PP-OCR models** (text detection, orientation and recognition), from PaddleOCR,
  licensed under Apache-2.0.

## Native libraries in pi-heif

pi-heif is pillow-heif without the encoders, so nothing in the app is under the GPL. Its wheels
include **libheif and libde265 (LGPL-3.0)**, unchanged, as files of their own next to the app's
other libraries, where they can be replaced. Their source code is at
[strukturag/libheif](https://github.com/strukturag/libheif) and
[strukturag/libde265](https://github.com/strukturag/libde265).

HEVC decoding may also be covered by patents in some countries.

## Build tools

These are not part of the source:

- **PyInstaller.** GPL-2.0 with a bootloader exception that allows distributing frozen apps under
  any licence.
- **Inno Setup.** Its licence allows distributing the installers it creates.

The packages' own licence texts, and this file, are included in the built app's `licenses` folder.

## The webshop

Label Miner reads the public product data of the shop it was built for (`SHOP_URL` in
`src/label_miner/config.py`). Get the shop's permission before using it for anything else.
