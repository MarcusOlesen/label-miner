# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller recipe: src/label_miner -> dist/Label-Miner/Label-Miner.exe on
# Windows, dist/Label Miner.app on a Mac.
#
# Built by packaging/build.ps1 and build_mac.sh, or on its own from the
# repository root:
#   python -m PyInstaller packaging/Label-Miner.spec --noconfirm
#
# "onedir" rather than "onefile": onefile would unpack the whole app into a
# temp folder on every launch - slower, and more often flagged by antivirus
# programs.

import os
import re
import sys
from importlib import metadata

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(ROOT, "src")
ICON = os.path.join(SRC, "label_miner", "assets", "label_miner.ico")
MAC_ICON = os.path.join(SPECPATH, "label_miner.icns")  # drawn by make_mac_icon.py
MANUAL = os.path.join(ROOT, "docs", "Label-Miner-Vejledning.pdf")
with open(os.path.join(SRC, "label_miner", "__init__.py"), encoding="utf-8") as file:
    VERSION = re.search(r'__version__ = "(.+)"', file.read()).group(1)

# Packages that load data files or import modules dynamically, and have no
# pyinstaller-hooks-contrib hook to collect them. (onnxruntime, cv2 and
# webview do have one.)
NEEDS_COLLECT_ALL = [
    "pi_heif",
    "rapidocr",  # its OCR models, default configs and lazily imported engines
]

datas = []
binaries = []
hiddenimports = ["label_miner.web.app"]

# RapidOCR can also run on PyTorch, Paddle, OpenVINO, TensorRT and MNN, but
# the app only uses onnxruntime (see ocr.create_ocr_engine). collect_all would
# take the other engines along - and with them PyTorch, transformers, scipy,
# pandas and more whenever they happen to be installed, tripling the
# installer. Tested: OCR runs and reads the same text with all of these blocked.
UNUSED_RAPIDOCR_ENGINES = [
    f"rapidocr.inference_engine.{engine}" for engine in ("pytorch", "paddle", "openvino", "tensorrt", "mnn")
]
EXCLUDES = UNUSED_RAPIDOCR_ENGINES + [
    "torch",
    "torchvision",
    "transformers",
    "paddle",
    "openvino",
    "tensorrt",
    "MNN",
    "scipy",
    "pandas",
    "matplotlib",
    "sympy",
    "jedi",
    "IPython",
    "tensorboard",
    # The old windows (label_miner.ui), which the app no longer opens
    "tkinter",
    "_tkinter",
    "sv_ttk",
    "tkinterdnd2",
]


def is_excluded(module_name):
    return any(module_name == name or module_name.startswith(name + ".") for name in EXCLUDES)


for package_name in NEEDS_COLLECT_ALL:
    package_datas, package_binaries, package_hiddenimports = collect_all(package_name)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += [name for name in package_hiddenimports if not is_excluded(name)]

# The page in the window, its fonts and their licences
WEB = os.path.join("label_miner", "web", "static")
datas += [(os.path.join(SRC, WEB), WEB)]

# util.resource_path() looks for these at the root of the bundle.
datas += [(ICON, "."), (MANUAL, ".")]

# The licence texts of everything that is bundled (see THIRD_PARTY_NOTICES.md)
datas += [(os.path.join(ROOT, name), "licenses") for name in ("LICENSE", "THIRD_PARTY_NOTICES.md")]
for package_name in (
    "rapidocr",
    "onnxruntime",
    "opencv-python",
    "pyclipper",
    "shapely",
    "numpy",
    "pillow",
    "pi-heif",
    "requests",
    "openpyxl",
    "pywebview",
    "pythonnet",  # Windows only, like clr_loader
    "clr_loader",
    "bottle",
):
    try:
        files = metadata.files(package_name) or ()
    except metadata.PackageNotFoundError:
        continue
    for file in files:
        # In the package's metadata, or at the top of the package itself
        in_metadata = ".dist-info" in file.parts[0]
        is_licence = re.match(r"(licen[cs]e|copying|notice|thirdpartynotices)", file.name, re.IGNORECASE)
        if is_licence and (in_metadata or len(file.parts) == 2):
            datas.append((str(file.locate()), os.path.join("licenses", package_name)))

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[SRC],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Label-Miner",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # set True temporarily to see tracebacks from the frozen app
    icon=ICON,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Label-Miner",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Label Miner.app",
        icon=MAC_ICON,
        bundle_identifier="dk.marcusolesen.label-miner",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Label Miner",
            "NSHumanReadableCopyright": "© 2026 Marcus Olesen",
            # The app is in Danish, so the Mac's own windows in it are too
            "CFBundleDevelopmentRegion": "da",
            "CFBundleLocalizations": ["da"],
            "NSHighResolutionCapable": True,
            # It has a dark look as well as a light one
            "NSRequiresAquaSystemAppearance": False,
            # Photos and zip files can be dropped on the icon, but double-clicking
            # one still opens the program it did before
            "CFBundleDocumentTypes": [
                {
                    "CFBundleTypeName": "Billeder eller ZIP-fil",
                    "CFBundleTypeRole": "Viewer",
                    "LSHandlerRank": "None",
                    "LSItemContentTypes": ["public.image", "public.zip-archive"],
                }
            ],
        },
    )
