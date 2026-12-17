"""Checks a built Label Miner the way a user would: starts it with a photo and
waits for the Excel file.

    python tools/check_build.py dist/Label-Miner/Label-Miner.exe
    python tools/check_build.py "dist/Label Miner.app/Contents/MacOS/Label-Miner"

That takes the whole frozen app: the OCR models, reading an iPhone photo, the
window and the export. The webshop isn't asked, and the settings are the
check's own, so it neither depends on nor changes anything outside the folder
it works in. A picture of the screen is saved to build/check.png.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from openpyxl import load_workbook
from PIL import ImageGrab

ROOT = Path(__file__).resolve().parent.parent
PHOTO = ROOT / "tests" / "fixtures" / "photos" / "24-9" / "IMG_0268.HEIC"
EXPECTED = {"101388", "Marmoris spisebord, keramik | 200x100 Pandora/Hvid"}
SCREENSHOT = ROOT / "build" / "check.png"


def check(program: Path, timeout: float) -> str:
    """Run it; returns what went wrong, or "" when it works."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        settings = folder / "settings" / "Label Miner" / "settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"shop_lookup": False}), encoding="utf-8")
        photos = folder / "24-9"
        photos.mkdir()
        shutil.copy(PHOTO, photos)

        started = time.monotonic()
        process = subprocess.Popen(
            [program, photos / PHOTO.name], env={**os.environ, "APPDATA": str(folder / "settings")}
        )
        try:
            files = []
            while not files:
                if process.poll() is not None:
                    return f"it closed with code {process.returncode}"
                if time.monotonic() - started > timeout:
                    return f"no Excel file after {timeout:.0f} seconds"
                time.sleep(1)
                files = list(photos.glob("*.xlsx"))
            print(f"Excel file after {time.monotonic() - started:.0f} seconds")
            time.sleep(2)  # written to the end, and shown in the window
            cells = {str(cell) for row in load_workbook(files[0]).active.values for cell in row if cell}
            return "" if EXPECTED & cells else f"the label was read wrongly: {cells}"
        finally:
            SCREENSHOT.parent.mkdir(exist_ok=True)
            try:
                ImageGrab.grab().save(SCREENSHOT)
            except (OSError, subprocess.SubprocessError) as error:
                print(f"no picture of the screen: {error}")
            process.kill()
            process.wait()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("program", type=Path)
    parser.add_argument("--timeout", type=float, default=240)
    args = parser.parse_args()
    problem = check(args.program.resolve(), args.timeout)
    print(f"FAILED: {problem}" if problem else "OK")
    sys.exit(bool(problem))


if __name__ == "__main__":
    main()
