import json
from pathlib import Path

import pytest

from harness import CachedOcrEngine, CachedSession

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_photos() -> list[str]:
    answers = json.loads((FIXTURES / "answers.json").read_text(encoding="utf-8"))
    return [name for name in answers if not name.startswith("_")]


@pytest.fixture(scope="session")
def answers() -> dict:
    return json.loads((FIXTURES / "answers.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def pipeline_results() -> dict:
    """Every fixture photo run through the real pipeline, with recorded OCR
    and webshop answers: {name: Record}."""
    from label_miner.pipeline import LabelReader
    from label_miner.shop import Shop

    reader = LabelReader(CachedOcrEngine(FIXTURES / "ocr"), Shop(CachedSession(FIXTURES / "shop")))
    return {name: reader.read(FIXTURES / "photos" / name) for name in fixture_photos()}


@pytest.fixture(autouse=True)
def own_settings_file(tmp_path, monkeypatch):
    """The tests never read or write the user's real settings (see label_miner.settings)."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))


@pytest.fixture(autouse=True)
def no_waiting_for_the_shop(monkeypatch):
    """A lookup pauses before it asks a busy shop again (see
    shop.RETRY_WAITS); the tests note the pauses instead."""
    from label_miner import shop

    waits = []
    monkeypatch.setattr(shop, "_wait", waits.append)
    return waits
