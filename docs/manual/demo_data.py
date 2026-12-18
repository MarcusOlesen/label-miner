"""The example photos the manuals use, and what the program makes of them.

The manual, the guides and the practice pack all use the test fixture photos
(tests/fixtures/photos), with the OCR and webshop answers recorded there, so
they can be rebuilt without the OCR engine and always show what the program really
does with those photos.
"""

import functools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from harness import CachedOcrEngine, CachedSession  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
PHOTOS = FIXTURES / "photos"
BUILD = ROOT / "build"
ICON = ROOT / "src" / "label_miner" / "assets" / "label_miner.ico"


def ocr_engine() -> CachedOcrEngine:
    """Stands in for RapidOCR, with the recorded OCR results."""
    return CachedOcrEngine(FIXTURES / "ocr")


class ReplaySession(CachedSession):
    """Recorded webshop answers; the product photos shown in the review
    window are fetched live."""

    def __init__(self):
        super().__init__(FIXTURES / "shop")

    def get(self, url, **kwargs):
        import requests

        return requests.get(url, **kwargs)


def answers() -> dict:
    """The verified answer key (tests/fixtures/answers.json)."""
    data = json.loads((FIXTURES / "answers.json").read_text(encoding="utf-8"))
    return {name: answer for name, answer in data.items() if not name.startswith("_")}


@functools.cache
def pipeline_results() -> dict:
    """Every fixture photo run through the real pipeline: {name: Record}
    (see label_miner.records)."""
    from label_miner.pipeline import LabelReader
    from label_miner.shop import Shop

    ocr, session = ocr_engine(), CachedSession(FIXTURES / "shop")
    reader = LabelReader(ocr, Shop(session))
    return {name: reader.read(PHOTOS / name) for name in answers()}
