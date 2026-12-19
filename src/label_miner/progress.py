"""What the app says while a batch is worked on: how far it
is, and the one thing to do next. No windows here, so it can be tested alone."""

from dataclasses import dataclass

from .batch import format_duration


@dataclass
class Batch:
    """Where a batch of photos has got to."""

    photos: int = 0
    read: int = 0
    reading: bool = False
    seconds_per_photo: float | None = None  # None until the first one is read
    waiting: int = 0  # labels waiting for review
    skipped: int = 0  # reviewed, but left with something to check
    rereading: int = 0  # photos being read again in the background
    saves_excel: bool = True  # "Gem Excel-filen automatisk"
    saved_as: str = ""  # the Excel file's name, once saved
    saved_in: str = ""
    failure: str = ""  # why the Excel file couldn't be saved


@dataclass(frozen=True)
class NextStep:
    title: str
    detail: str
    tone: str = "text"  # the title's colour: "text", "warning", "ok" or "error"
    # The buttons that make sense now, the main one first: "review", "copy",
    # "open", "save", "again"
    actions: tuple[str, ...] = ()


def count_of(number: int, one: str, more: str) -> str:
    return f"{number} {one if number == 1 else more}"


def next_step(batch: Batch) -> NextStep:
    waiting = count_of(batch.waiting, "label", "labels")
    if batch.reading:
        left = batch.photos - batch.read
        if batch.seconds_per_photo is None:
            detail = "Det første billede tager lidt længere tid."
        elif left:
            detail = f"Ca. {format_duration(batch.seconds_per_photo * left)} tilbage."
        else:
            detail = "Slår de sidste varer op på hjemmesiden."
        if batch.waiting:
            detail += f" {waiting} kan gennemses imens."
        return NextStep(
            f"Læser billeder – {batch.read} af {batch.photos}",
            detail,
            actions=("review",) if batch.waiting else (),
        )
    if batch.waiting:
        goal = "gemmes Excel-filen" if batch.saves_excel else "kan resultatet kopieres"
        return NextStep(
            f"{waiting} skal gennemses",
            f"Når {'den' if batch.waiting == 1 else 'de'} er gennemset, {goal}.",
            "warning",
            ("review",),
        )
    if batch.rereading:
        return NextStep("Læser billedet igen", "Det tager et øjeblik.")
    if batch.failure:
        return NextStep("Excel-filen er ikke gemt", batch.failure, "error", ("save", "copy", "again"))

    skipped = ""
    if batch.skipped:
        skipped = (
            f" {count_of(batch.skipped, 'label', 'labels')} blev sprunget over og mangler at blive rettet."
        )
    if batch.saved_as:
        return NextStep(
            f"Excel-filen er gemt: {batch.saved_as}",
            f"I {batch.saved_in}.{skipped}",
            "ok",
            ("copy", "open", "again"),
        )
    if batch.saves_excel:
        return NextStep("Gemmer Excel-filen", "Det tager et øjeblik.")
    return NextStep(
        "Klar til at kopiere",
        f"Kopiér resultatet, og sæt det ind i Google Sheets.{skipped}",
        "ok",
        ("copy", "again"),
    )
