"""The colours can be read, in both looks."""

import pytest

from label_miner.ui.theme import DARK, LIGHT


def contrast(one, other):
    """WCAG's contrast ratio between two "#rrggbb" colours."""

    def luminance(color):
        channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("look", [DARK, LIGHT], ids=["dark", "light"])
def test_text_can_be_read(look):
    for text in ("text", "muted", "ok", "warning", "error"):
        for surface in ("background", "card", "card_hover"):
            ratio = contrast(getattr(look, text), getattr(look, surface))
            assert ratio >= 4.5, f"{text} on {surface}: {ratio:.2f}"
    for green in (look.approve, look.approve_hover, look.approve_pressed):
        assert contrast("#ffffff", green) >= 4.5
