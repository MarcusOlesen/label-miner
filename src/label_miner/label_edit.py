"""One label while the user reviews or corrects it: what its fields say now,
which of the webshop's products is picked, and what has to be in order before
it can be approved.

The rules behind "never approve a label wrongly" are here, without any
windows. Nothing is written to the record until ``apply``, which a front end
calls only when the user presses "Godkend" and ``checks`` has nothing to say
that the user hasn't answered.
"""

from dataclasses import dataclass

from .parsing import MISSING_FIELD_NAMES, PART_SUFFIX_RE, VALID_STANDS, WHITESPACE_RE, item_part, part_note
from .records import EDITABLE_FIELDS, Candidate, Record, ShopResult, Warning
from .review import Question, review_question
from .shop import SHOP_WARNING_CATEGORIES, format_combined_price


@dataclass(frozen=True)
class Check:
    """Something that isn't in order when the user approves a label."""

    code: str
    title: str
    detail: str
    # The field it is about, "" for the choice of product
    field: str = ""
    # True when it must be corrected; otherwise "Godkend alligevel" will do
    blocking: bool = False


@dataclass(frozen=True)
class SearchAnswer:
    """What a search on the webshop came to, as it is told to the user."""

    message: str
    ok: bool = False


def price_text(price: str, compare_price: str, part: str) -> str:
    """What the export's comments say about the price. A part of an item
    never gets a price: the other parts may come separately, or not at all."""
    return part_note(part) if part else format_combined_price(price, compare_price)


class LabelEdit:
    """``antal_counts`` is "Brug labelens Antal som STK": off, the quantity on
    the label isn't used, so it isn't checked either."""

    def __init__(self, record: Record, antal_counts: bool = False):
        self.record = record
        self.antal_counts = antal_counts
        self.candidates: list[Candidate] = list(record.candidates)
        self.selected: int | None = None
        self.answer: SearchAnswer | None = None
        self.fields = self._one_line(record.editable_fields())
        self._warnings = list(record.warnings)
        self._searched: ShopResult | None = None
        # The number and name the suggestions were found for
        self._searched_for = self._number_and_name()
        # The price the program filled in itself: replaced when another
        # product is found, where a price the user typed is kept
        self._auto_price = self.fields["price"]
        self._before_choice: dict[str, str] = {}
        # The label's own number and name, before a picked product's replaced them
        self._label_number = self._label_name = ""
        self._corrected_number = ""
        # A product picked before for this label, or the one with the label's
        # whole name, is picked already. The user still approves it
        if self.candidates and (self.candidates[0].chosen_before or self.candidates[0].likely):
            self.pick(0)
        self._untouched = dict(self.fields)
        self._untouched_choice = self.selected

    @staticmethod
    def _one_line(fields: dict[str, str]) -> dict[str, str]:
        """Each field on one line: a line break or tab pasted into it (from the
        webshop's page, say) would split its row in the sheet."""
        return {key: WHITESPACE_RE.sub(" ", str(fields[key])).strip() for key in EDITABLE_FIELDS}

    def _number_and_name(self) -> tuple[str, str]:
        return self.fields["mk_varenummer"], self.fields["varenavn"]

    def update(self, fields: dict[str, str]) -> None:
        """What the fields say now. One that isn't given stays as it is."""
        self.fields = self._one_line({**self.fields, **fields})

    @property
    def changed(self) -> bool:
        """Whether the user changed anything. A product picked by the program is
        not a change of theirs."""
        return self.fields != self._untouched or self.selected != self._untouched_choice

    @property
    def question(self) -> Question | None:
        return review_question(self._warnings, self.record.label.part)

    @property
    def part(self) -> str:
        """ "1/2" when this is only part of an item, whether the number, the name
        or the label as it was read says so."""
        return item_part(*self._number_and_name()) or self.record.label.part

    @property
    def outdated(self) -> bool:
        """Whether the suggestions are for another number or name than the
        fields say now, so a new search makes sense."""
        picked = self.candidates[self.selected] if self.selected is not None else None
        number, name = self._number_and_name()
        if picked is not None and name == WHITESPACE_RE.sub(" ", picked.name).strip():
            name = self._label_name
        return (self._label_number_of(number), name) != self._searched_for

    # ---- Picking a product --------------------------------------------------

    def pick(self, index: int) -> None:
        """Pick a product: its name and price go in the fields, and its number
        when the label's is mistyped. Picking it again undoes that."""
        candidate = self.candidates[index]
        if index == self.selected:
            self.selected = None
            self.fields["varenavn"] = self._before_choice["varenavn"]
            self._correct_number("")
            self.fields["price"] = self._before_choice["price"]
            self._auto_price = self._before_choice["auto_price"]
            return
        if self.selected is None:
            self._label_number, self._label_name = self._number_and_name()
            self._before_choice = {
                "varenavn": self.fields["varenavn"],
                "price": self.fields["price"],
                "auto_price": self._auto_price,
            }
        self._correct_number(candidate.right_number)
        # Before the name is replaced: the part may only be in the label's
        # name ("2/2 Vega ..."), never in the shop's
        part = self.part
        self.fields["varenavn"] = WHITESPACE_RE.sub(" ", candidate.name).strip()
        self._fill_price(price_text(candidate.price, candidate.compare_price, part))
        self.selected = index

    def _fill_price(self, price: str) -> None:
        self.fields["price"] = self._auto_price = price.strip()

    def _correct_number(self, right_number: str) -> None:
        """The picked product's number instead of a mistyped one, keeping its
        part ("_1/2") - or the label's own number back, unless the user has
        changed it meanwhile."""
        if self._corrected_number and self.fields["mk_varenummer"] == self._corrected_number:
            self.fields["mk_varenummer"] = self._label_number
        self._corrected_number = ""
        if right_number and self.fields["mk_varenummer"] == self._label_number:
            part = PART_SUFFIX_RE.search(self._label_number)
            self._corrected_number = right_number + (part.group() if part else "")
            self.fields["mk_varenummer"] = self._corrected_number

    def _label_number_of(self, number: str) -> str:
        """The number as the label has it, when a picked product corrected it."""
        return self._label_number if self._corrected_number and number == self._corrected_number else number

    # ---- Searching the webshop again ----------------------------------------

    def searched(self, result: ShopResult, warnings: list[Warning]) -> None:
        """The answer to a search for the number and name in the fields. A
        search that failed changes nothing."""
        shop_message = next((warning.message for warning in warnings if warning.category == "shop"), "")
        if shop_message and not result.varenavn:
            self.answer = SearchAnswer(shop_message)
            return
        price = price_text(result.price, result.compare_price, self.part)
        if result.varenavn:
            self.fields["varenavn"] = WHITESPACE_RE.sub(" ", result.varenavn).strip()
            self._fill_price(price)
        elif self.fields["price"] == self._auto_price:
            # The product found before isn't this one, so neither is its price
            self._fill_price(price)
        self._searched = result
        self._warnings = [w for w in self.record.warnings if w.category not in SHOP_WARNING_CATEGORIES]
        self._warnings += warnings
        self.candidates = list(result.candidates)
        self.selected = None
        self._corrected_number = ""
        self._searched_for = self._number_and_name()
        if shop_message:
            self.answer = SearchAnswer(shop_message)
        elif any(warning.category == "by_number" for warning in warnings):
            self.answer = SearchAnswer("Udfyldt ud fra nummeret – tjek, at det er den rigtige vare.")
        elif warnings:
            self.answer = SearchAnswer("Ingen vare passer præcist – vælg en af varerne, eller ret felterne.")
        else:
            self.answer = SearchAnswer("Varen er fundet, og prisen er opdateret.", ok=True)

    # ---- Approving ----------------------------------------------------------

    def checks(self) -> list[Check]:
        """What isn't in order, for the user to correct or confirm."""
        found = []
        stand = self.fields["stand"].upper()
        question = self.question
        for key in question.fields if question else ():
            if key in MISSING_FIELD_NAMES and key not in ("stand", "antal") and not self.fields[key]:
                name = MISSING_FIELD_NAMES[key]
                found.append(Check(f"empty_{key}", f"Der mangler {name}", "Feltet er tomt.", key))
        if stand not in VALID_STANDS:
            says = f"STAND står som »{stand}«." if stand else "Der står ingen STAND."
            found.append(Check("stand", "Tjek STAND", f"{says} Den skal normalt være A, B eller C.", "stand"))
        if self.antal_counts and self.fields["antal"]:
            value = self.fields["antal"]
            if not (value.isascii() and value.isdigit() and int(value) > 0):
                found.append(
                    Check("antal", "Tjek Antal", "Antal skal være et tal, fx 2 – eller tomt.", "antal", True)
                )
        if self.candidates and self.selected is None and not self.fields["price"] and not self.part:
            found.append(
                Check(
                    "no_product",
                    "Ingen vare valgt",
                    "Du har ikke valgt en vare fra hjemmesiden, så der er ingen pris.",
                )
            )
        return found

    def apply(self) -> tuple[str, str, Candidate] | None:
        """Write the label to its record: it is approved. Returns the choice to
        remember (see choices.remember_choice) - the label's own number and name,
        not the picked product's, as the next label like it says the same - or
        None when no product was picked."""
        choice = None
        fields = {**self.fields, "stand": self.fields["stand"].upper()}
        if self.selected is not None:
            picked = self.candidates[self.selected]
            choice = (self._label_number_of(fields["mk_varenummer"]), self._label_name, picked)
            self.record.url = picked.url
        elif self._searched is not None:
            self.record.url = self._searched.url
            self.record.compare_price = self._searched.compare_price
        self.record.update_fields(fields)
        self.record.candidates = []
        self.record.warnings = []
        return choice
