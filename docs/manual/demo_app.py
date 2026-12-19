"""Label Miner on the recorded OCR and webshop answers, for the screenshots.

    python docs/manual/demo_app.py <photos, ZIP file or folder>

Everything else is the real app. Photos are read one at a time, so the labels
always come in the same order, and each takes a moment, so there is something
to see while it reads.
"""

import time

import demo_data

from label_miner import session
from label_miner.pipeline import LabelReader
from label_miner.shop import Shop
from label_miner.web import app

SECONDS_PER_PHOTO = 0.3


class DemoReader(LabelReader):
    def read(self, *args, **kwargs):
        time.sleep(SECONDS_PER_PHOTO)
        return super().read(*args, **kwargs)


if __name__ == "__main__":
    session.OCR_WORKERS = 1
    app.Api._make_reader = staticmethod(
        lambda: DemoReader(demo_data.ocr_engine(), Shop(demo_data.CachedSession(demo_data.FIXTURES / "shop")))
    )
    app.main()
