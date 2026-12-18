"""The photo in the review: upright, small enough to show, and as the user
turned, mirrored or cut it before "Læs billedet igen". Pure functions on PIL
images, so every front end shows and re-reads the same picture."""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps

from .ocr import MAX_IMAGE_SIDE  # noqa: F401  (importing ocr registers the HEIC reader)
from .records import Record

# The longest side of a photo as it is shown: sharp when zoomed in on the
# label, and still quick to make and draw
PREVIEW_SIDE = 2000
# What a turned photo's corners are filled with: near-white, as a dark corner
# next to a white label can be read as text
CORNER_FILL = "#e8e8e8"


@dataclass(frozen=True)
class PhotoEdit:
    """What the user did to the photo as it is shown: mirrored first, then
    turned, then cut. ``turn`` is in degrees clockwise. ``crop`` is (left, top,
    right, bottom) as fractions of the mirrored and turned photo, including
    the corners a turn adds."""

    turn: float = 0
    mirror: bool = False
    crop: tuple[float, float, float, float] | None = None
    # From the photo as it was taken, not from an earlier edit of it
    from_original: bool = False

    @classmethod
    def from_dict(cls, values: dict) -> "PhotoEdit":
        """From a front end's numbers. Raises ValueError when they make no sense."""
        crop = values.get("crop")
        if crop is not None:
            left, top, right, bottom = (min(1.0, max(0.0, float(value))) for value in crop)
            if right - left < 0.01 or bottom - top < 0.01:
                raise ValueError("the crop is empty")
            crop = (left, top, right, bottom)
        return cls(
            float(values.get("turn") or 0) % 360,
            bool(values.get("mirror")),
            crop,
            bool(values.get("from_original")),
        )


def shown_photo(record: Record, from_original: bool = False) -> Image.Image:
    """The record's photo as the review shows it: an earlier edit of it, if any,
    turned so a sideways label is upright. Record.label_box refers to this."""
    if record.working_image is not None and not from_original:
        image = record.working_image
    else:
        with Image.open(record.path) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        if record.working_image is not None:
            return image  # photo_turn is about the edited photo
    return image.rotate(record.photo_turn, expand=True) if record.photo_turn else image


def edited_photo(image: Image.Image, edit: PhotoEdit) -> Image.Image:
    """``image`` with the edit made, at full resolution: what is read again."""
    if edit.mirror:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if edit.turn:
        image = image.rotate(
            -edit.turn, expand=True, resample=Image.Resampling.BICUBIC, fillcolor=CORNER_FILL
        )
    if edit.crop:
        width, height = image.size
        left, top, right, bottom = edit.crop
        image = image.crop(
            (round(left * width), round(top * height), round(right * width), round(bottom * height))
        )
    return image


def preview_jpeg(image: Image.Image, side: int = PREVIEW_SIDE) -> bytes:
    """A copy to show on the screen. No browser engine can be counted on to
    show an iPhone's HEIC photos, so every photo is shown as JPEG."""
    image = image.convert("RGB")
    image.thumbnail((side, side), Image.Resampling.LANCZOS)
    data = io.BytesIO()
    image.save(data, "JPEG", quality=85)
    return data.getvalue()
