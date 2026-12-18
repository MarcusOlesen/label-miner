"""What the review window asks about a label that wasn't approved automatically.

A label can collect several warnings. Showing them all as a list confused the
user, so the review window shows one plain question instead, picked by
priority, with the fields it concerns marked.
"""

from dataclasses import dataclass

from .parsing import MISSING_FIELD_NAMES
from .records import Warning


@dataclass(frozen=True)
class Question:
    """The one thing the user is asked about a label (see review_question)."""

    title: str
    detail: str
    # The entry fields to mark (see Warning.fields)
    fields: tuple[str, ...] = ()
    # The other warnings' messages, shown smaller
    others: tuple[str, ...] = ()
    # "error" or "warning" - the colour it is shown in
    severity: str = "warning"


def warning_messages(warnings: list[Warning]) -> list[str]:
    """Just the warnings' messages."""
    return [warning.message for warning in warnings]


def _fields(warnings: list[Warning]) -> tuple[str, ...]:
    """The fields these warnings are about, each once, in their order."""
    return tuple(dict.fromkeys(field for warning in warnings for field in warning.fields))


def review_question(warnings: list[Warning], part: str = "") -> Question | None:
    """The one thing the user is asked about a label, in plain Danish. None
    when there is nothing to review."""
    if not warnings:
        return None
    by_category = {}
    for warning in warnings:
        by_category.setdefault(warning.category, []).append(warning)

    def others(*handled):
        return tuple(warning.message for warning in warnings if warning.category not in handled)

    def first(category):
        return by_category[category][0]

    if "error" in by_category:
        return Question(
            "Billedet kunne ikke læses",
            first("error").message + "\nTryk »Læs billedet igen«, eller skriv felterne ud fra billedet.",
            first("error").fields,
            others("error"),
            "error",
        )
    if "conflict" in by_category:
        return Question(
            "Nummer og navn passer ikke sammen",
            first("conflict").message,
            first("conflict").fields,
            others("conflict"),
        )
    if "missing" in by_category:
        missing = _fields(by_category["missing"])
        if missing == ("stand",):
            title, detail = "Skriv STAND (A, B eller C)", "Standen kunne ikke læses på labelen."
        else:
            title = "Nogle felter kunne ikke læses"
            detail = (
                "Skriv dem ud fra billedet: "
                + ", ".join(MISSING_FIELD_NAMES[field] for field in missing)
                + "."
            )
        return Question(title, detail, missing, others("missing", "partial"))
    if "suspicious" in by_category:
        warning = first("suspicious")
        is_stand = warning.fields == ("stand",)
        return Question(
            "Tjek STAND" if is_stand else "Tjek MK-ordrenummeret",
            warning.message.rstrip(".") + (". Ret den til A, B eller C." if is_stand else "."),
            warning.fields,
            others("suspicious"),
        )
    if "part" in by_category:
        return Question(
            f"Delvis vare ({part})" if part else "Delvis vare",
            "Kun en del af varen – der sættes ingen pris. Tjek nummer og navn.",
            first("part").fields,
            others("part", "variant", "by_name"),
        )
    if "by_number" in by_category:
        return Question(
            "Er det den rigtige vare?",
            first("by_number").message,
            first("by_number").fields,
            others("by_number"),
        )
    if "by_name" in by_category:
        return Question(
            "Er det den rigtige vare?", first("by_name").message, first("by_name").fields, others("by_name")
        )
    if "variant" in by_category:
        return Question(
            "Vælg den rigtige vare",
            "Navn eller farve er ikke helt som på hjemmesiden. Vælg den vare, der passer til labelen.",
            first("variant").fields,
            others("variant"),
        )
    if "not_found" in by_category:
        return Question(
            "Varen findes ikke på hjemmesiden",
            "Tjek nummer og navn på billedet. Skriv prisen, hvis du kender den.",
            first("not_found").fields,
            others("not_found"),
        )
    return Question(
        "Tjek labelen", warnings[0].message, warnings[0].fields, tuple(warning_messages(warnings[1:]))
    )
