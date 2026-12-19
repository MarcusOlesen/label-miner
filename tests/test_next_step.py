"""What the main window says to do next, at each point of a batch."""

import pytest

from label_miner.progress import Batch, next_step

SAVED = {"saved_as": "24-9.xlsx", "saved_in": "C:\\Labels"}


@pytest.mark.parametrize(
    ("batch", "title", "actions"),
    [
        (Batch(photos=14, reading=True), "Læser billeder – 0 af 14", ()),
        (Batch(photos=14, read=5, reading=True, seconds_per_photo=2.0), "Læser billeder – 5 af 14", ()),
        (
            Batch(photos=14, read=5, reading=True, seconds_per_photo=2.0, waiting=1),
            "Læser billeder – 5 af 14",
            ("review",),
        ),
        (Batch(photos=14, read=14, waiting=1), "1 label skal gennemses", ("review",)),
        (Batch(photos=14, read=14, waiting=6), "6 labels skal gennemses", ("review",)),
        # Reviews come before anything that happened to the file earlier
        (Batch(photos=14, read=14, waiting=1, **SAVED), "1 label skal gennemses", ("review",)),
        (Batch(photos=14, read=14, rereading=1), "Læser billedet igen", ()),
        (Batch(photos=14, read=14, **SAVED), "Excel-filen er gemt: 24-9.xlsx", ("copy", "open", "again")),
        (
            Batch(photos=14, read=14, failure="Luk den."),
            "Excel-filen er ikke gemt",
            ("save", "copy", "again"),
        ),
        (Batch(photos=14, read=14), "Gemmer Excel-filen", ()),
        (Batch(photos=14, read=14, saves_excel=False), "Klar til at kopiere", ("copy", "again")),
    ],
)
def test_next_step(batch, title, actions):
    step = next_step(batch)
    assert (step.title, step.actions) == (title, actions)
    assert step.detail


def test_time_left_and_waiting_labels():
    step = next_step(Batch(photos=14, read=4, reading=True, seconds_per_photo=2.0, waiting=2))
    assert step.detail == "Ca. 20 sek tilbage. 2 labels kan gennemses imens."


def test_skipped_labels_are_not_forgotten():
    """They are in the Excel file as they were read, so the user is told."""
    assert "2 labels blev sprunget over" in next_step(Batch(photos=9, read=9, skipped=2, **SAVED)).detail
    assert "sprunget over" not in next_step(Batch(photos=9, read=9, **SAVED)).detail
