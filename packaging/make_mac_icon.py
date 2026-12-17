"""Draws the Mac's icon, packaging/label_miner.icns (kept in git):

    python packaging/make_mac_icon.py

The same picture as the Windows icon, but in the shape a Mac's icons have - a
rounded square with room around it - and large enough for its sharp screens.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE = 1024
DETAIL = 4  # drawn this much larger, then scaled down: smooth edges
# Apple's template: the square is 824 of the 1024, with corners of 185
EDGE, CORNER = 100, 185

TEAL, PALE, YELLOW, WHITE = "#1a6880", "#d9ebf1", "#ffc233", "#ffffff"


def scaled(*values):
    return [value * DETAIL for value in values]


def layer():
    image = Image.new("RGBA", (SIZE * DETAIL, SIZE * DETAIL))
    return image, ImageDraw.Draw(image)


def draw_icon():
    icon, draw = layer()
    square = scaled(EDGE, EDGE, SIZE - EDGE, SIZE - EDGE)
    draw.rounded_rectangle(square, CORNER * DETAIL, fill=PALE)

    # The corners of a camera's frame
    near, far, length, width = 222, SIZE - 222, 128, 44
    for x, along in ((near, 1), (far, -1)):
        for y, down in ((near, 1), (far, -1)):
            points = [(x + along * length, y), (x, y), (x, y + down * length)]
            draw.line(
                [tuple(scaled(*point)) for point in points], fill=TEAL, width=width * DETAIL, joint="curve"
            )
            for px, py in points:
                r = width / 2
                draw.ellipse(scaled(px - r, py - r, px + r, py + r), fill=TEAL)

    # The label, a little askew as on a photo
    label, draw_label = layer()
    draw_label.rounded_rectangle(scaled(286, 344, 738, 650), 44 * DETAIL, fill=TEAL)
    for y, right in ((422, 664), (498, 600), (574, 540)):
        draw_label.rounded_rectangle(scaled(352, y - 20, right, y + 20), 20 * DETAIL, fill=WHITE)
    icon.alpha_composite(label.rotate(12, Image.Resampling.BICUBIC, center=tuple(scaled(512, 497))))

    # The line reading it
    draw.rounded_rectangle(scaled(214, 684, 810, 724), 20 * DETAIL, fill=YELLOW)

    # Apple's template has a soft shadow under the square
    shadow, draw_shadow = layer()
    draw_shadow.rounded_rectangle(
        [v + o for v, o in zip(square, scaled(0, 12, 0, 12), strict=True)],
        CORNER * DETAIL,
        fill=(0, 0, 0, 76),
    )
    shadow = shadow.resize((SIZE, SIZE), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(10))
    shadow.alpha_composite(icon.resize((SIZE, SIZE), Image.Resampling.LANCZOS))
    return shadow


if __name__ == "__main__":
    draw_icon().save(Path(__file__).with_name("label_miner.icns"))
