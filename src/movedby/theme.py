"""The theme: the colours and the type every picture is drawn with, in one place.

Four roles, after the way a research note is set: the paper everything lies on, the ground
of a figure (the band of the line), ink for every word, and one accent. The accent is kept
for one thing: the facts a reading names. Everything else is drawn `quiet`, and a bar's
direction is the side of zero it lies on, never its colour.

This is the only module in the package that writes a colour (a test holds the others to
that). It needs nothing but the standard library, so it is there without the `plot` extra.
A theme is a value: `dataclasses.replace(HOUSE, accent="...")` is another one, and every
chart takes a `theme`.

No font file ships. `font` and `display` are tried in their order and the first family
that is installed is used.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Theme:
    paper: str = "#fafafa"  # what everything lies on
    ground: str = "#ececec"  # the ground of a figure: the band of the line
    ink: str = "#1a1a1a"  # titles, values, captions
    ink_soft: str = "#3d3d3d"  # labels
    quiet: str = "#7d7d7d"  # every mark the reading does not name; 3:1 on the paper and on the ground
    hairline: str = "#c7c7c7"  # zero, the axis, the ends of a walk
    grid: str = "#e3e3e3"
    accent: str = "#2a5be6"  # the facts a reading names, and nothing else
    font: tuple[str, ...] = ("Inter", "Helvetica Neue", "Arial", "DejaVu Sans")
    display: tuple[str, ...] = ("Newsreader", "Georgia", "Times New Roman", "DejaVu Serif")


HOUSE = Theme()


def channel(c: int) -> float:
    """One sRGB channel, 0 to 255, as linear light."""
    x = c / 255
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def luminance(colour: str) -> float:
    """The relative luminance of `#rrggbb` (WCAG 2)."""
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    """The contrast ratio of two colours, 1 to 21, whichever is the lighter."""
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)
