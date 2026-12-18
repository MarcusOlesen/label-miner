"""One photo, end to end: read the label, parse it and look up the price."""

from dataclasses import replace
from pathlib import Path

from PIL import Image

from .designs import design_of
from .geometry import upright_angle
from .ocr import (
    close_up,
    label_blocks_in_reading_order,
    label_box,
    load_label_photo,
    ocr_ready,
    read_text_blocks,
)
from .parsing import part_note
from .records import Record, Warning
from .shop import SHOP_WARNING_CATEGORIES, Shop, format_combined_price
from .util import debug_log


class LabelReader:
    """Reads label photos and finds their products: what the app does with
    each photo of a batch, and again with one the user edited.

    ``engine`` is the OCR engine (see ocr.create_ocr_engine; the tests pass
    recorded results) and ``shop`` the webshop (see shop.Shop). Both are
    shared by every photo, and ``read`` may run on up to OCR_WORKERS threads
    at once."""

    def __init__(self, engine, shop: Shop):
        self.engine = engine
        self.shop = shop

    def read(
        self,
        path: Path,
        image: Image.Image | None = None,
        *,
        shop_lookup: bool = True,
        use_antal: bool = True,
        choices: dict | None = None,
    ) -> Record:
        """Read one label photo and find its product.

        Returns the photo's record: the label's text and fields, the price and
        link, a few display hints (photo_turn, label_box), the warnings (none
        means approved automatically), and the webshop products to offer in the
        review window.

        ``image`` is the photo as the user edited it (turned, cropped) for
        "Læs billedet igen"; without it the photo at ``path`` is read. With
        ``shop_lookup`` off the webshop isn't asked at all: the label is only
        read, with no price, link or suggestions - and goes to review only for
        what the label itself lacks. ``use_antal`` is "Brug labelens Antal som
        STK": off, an Antal that can't be read sends no label to review (see
        LabelDesign.warnings). ``choices`` are the user's remembered choices
        (see choices.py): a label that goes to review gets its remembered
        product as the first suggestion.
        """
        record = _read_label(self.engine, path, image, use_antal)
        if not shop_lookup:
            if record.label.part:
                record.price = part_note(record.label.part)
            return record
        self._add_product(record, choices)
        return record

    def look_up_again(self, record: Record, choices: dict | None = None) -> Record:
        """A new reading of a record whose webshop lookup failed (see
        Record.lookup_failed), with the lookup done again. The record itself is
        left alone, as the user may be reviewing it - see Record.take_reading."""
        warnings = [warning for warning in record.warnings if warning.category not in SHOP_WARNING_CATEGORIES]
        reading = replace(record, label=replace(record.label), warnings=warnings)
        self._add_product(reading, choices)
        return reading

    def _add_product(self, record: Record, choices: dict | None) -> None:
        """Look the record's label up on the webshop, and fill in what it finds:
        name, price and link, or suggestions and warnings."""
        label = record.label
        shop_result, shop_warnings = self.shop.look_up(label.mk_varenummer, label.varenavn, label.part)
        record.lookup_failed = shop_result.failed
        record.warnings.extend(shop_warnings)
        record.candidates = shop_result.candidates
        if record.warnings:  # a remembered choice is only ever a suggestion, never an approval
            record.candidates = self.shop.with_remembered_choice(
                choices, label.mk_varenummer, label.varenavn, record.candidates
            )
        if shop_result.varenavn:
            # A certain match: use the shop's own name rather than the OCR text
            label.varenavn = shop_result.varenavn
        record.price = format_combined_price(shop_result.price, shop_result.compare_price)
        if label.part:
            record.price = part_note(label.part)
        record.compare_price = shop_result.compare_price
        record.url = shop_result.url


def _read_label(engine, image_path: Path, image: Image.Image | None, use_antal: bool) -> Record:
    """The record of what the photo's label says, before the webshop is asked."""
    image = load_label_photo(image_path) if image is None else ocr_ready(image)
    blocks = read_text_blocks(engine, image)
    label_blocks, turn = label_blocks_in_reading_order(blocks)
    if turn:
        # A sideways label: read it again upright. One extra OCR, for
        # these photos only (typically 1-2 in 30); see
        # label_blocks_in_reading_order for why reordering isn't enough.
        upright = image.rotate(turn, expand=True)
        upright_blocks = read_text_blocks(engine, upright)
        upright_label, _ = label_blocks_in_reading_order(upright_blocks)
        if upright_label is not upright_blocks:  # found OUTLET/STAND
            debug_log(f"{image_path.name}: sideways label, re-read turned {turn} degrees")
            image, blocks, label_blocks = upright, upright_blocks, upright_label
        else:
            turn = 0
    ignored = [block.text for block in blocks if block not in label_blocks]
    if ignored:
        debug_log(f"{image_path.name}: ignored text outside the label: {ignored}")
    text = " ".join(block.text for block in label_blocks)

    design = design_of(text)
    label, keywords_missing = design.parse(text)
    warnings = design.warnings(label, keywords_missing, use_antal)
    found = label_blocks is not blocks and bool(label_blocks)  # OUTLET/STAND were there to go by
    if found and _unread(warnings):
        # Something is missing: read the label once more, on its own, level
        # and upright. A long line read upside down comes out as gibberish,
        # and one on a crumpled label can be missed altogether. One extra
        # OCR, for the few photos that would go to review anyway
        closer, _ = label_blocks_in_reading_order(read_text_blocks(engine, close_up(image, label_blocks)))
        closer_text = " ".join(block.text for block in closer)
        closer_design = design_of(closer_text)
        closer_label, closer_missing = closer_design.parse(closer_text)
        closer_warnings = closer_design.warnings(closer_label, closer_missing, use_antal)
        # Not when the two readings disagree: then neither is sure
        agree = all(
            not getattr(label, field)
            or not getattr(closer_label, field)
            or getattr(label, field) == getattr(closer_label, field)
            for field in ("mk_ordrenr", "stand", "antal")
        )
        if agree and _unread(closer_warnings) < _unread(warnings):
            debug_log(f"{image_path.name}: read again close up: {closer_text}")
            text, design, label, warnings = closer_text, closer_design, closer_label, closer_warnings

    # The review window shows the photo turned the same way, so the
    # label is upright there too (and label_box matches it)
    record = Record(image_path, raw_text=text, label=label, design=design.name, photo_turn=turn)
    if found:
        record.label_box = label_box(label_blocks, image.size)
        if not turn and abs(upright_angle(label_blocks)) > 135:
            left, top, right, bottom = record.label_box
            record.photo_turn, record.label_box = 180, (1 - right, 1 - bottom, 1 - left, 1 - top)
    record.warnings = warnings
    return record


def _unread(warnings: list[Warning]) -> int:
    """How much of the label couldn't be read."""
    return sum(warning.category in ("missing", "partial") for warning in warnings)
