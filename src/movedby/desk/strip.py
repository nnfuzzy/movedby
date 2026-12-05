"""The floors as a picture (needs matplotlib): what the answer does when no fact changes.

Two rows of dots on the answer's own scale. The upper row is the same request asked again;
the lower row is the same facts in another order. The band is the line, laid around the
answer to the full state: a fact has to move the answer by more than that to be named.
Under it stands `movedby.report.floors_caption`, which says the same in words.

The dots are the reading's own `repeats` and `shuffles`. Nothing is computed here but
where the band lies: the full state's answer, the line to either side.
"""

import textwrap
from collections.abc import Sequence

from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from movedby.plot import CAPTION, WIDTH, family
from movedby.report import floors_caption
from movedby.run import Explanation
from movedby.theme import HOUSE, Theme

HEIGHT = 2.3  # inches
ROWS = ("the same request again", "the same facts in another order")


def dots(repeats: Sequence[float], shuffles: Sequence[float], theme: Theme) -> tuple[Figure, Axes]:
    """The two rows of dots on the theme's paper; what both pictures share."""
    fig = Figure(figsize=(WIDTH, HEIGHT), facecolor=theme.paper)
    ax = fig.add_subplot()
    ax.set_facecolor(theme.paper)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(theme.hairline)
    ax.tick_params(colors=theme.quiet, labelcolor=theme.ink_soft, length=0)
    ax.grid(axis="x", color=theme.grid, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.scatter(repeats, [1] * len(repeats), s=46, color=theme.ink_soft, zorder=3, label="_repeats")
    ax.scatter(shuffles, [0] * len(shuffles), s=46, facecolors=theme.paper, edgecolors=theme.ink_soft,
               linewidths=1.4, zorder=3, label="_orders")
    ax.set_yticks([1, 0], ROWS, fontsize=9)
    ax.set_ylim(-0.6, 1.6)
    return fig, ax


def finish(fig: Figure, ax: Axes, seen: Sequence[float], scale: tuple[float, float] | None, xlabel: str,
           words: str, theme: Theme) -> Figure:
    """The limits, the label under the axis and the caption under the figure."""
    sans = family(theme.font)
    if scale is not None:
        ax.set_xlim(*scale)
    elif seen:
        pad = 0.1 * (max(seen) - min(seen) or 1.0)
        ax.set_xlim(min(seen) - pad, max(seen) + pad)
    ax.set_xlabel(xlabel, color=theme.ink_soft, fontsize=9, fontfamily=sans)
    for tick in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        tick.set_fontfamily(sans)
    fig.tight_layout(rect=(0, 0.2, 1, 1))
    fig.text(0.015, 0.04, textwrap.fill(words, CAPTION), ha="left", va="bottom", color=theme.ink, fontsize=9,
             fontfamily=sans)
    return fig


def forming(repeats: Sequence[float], shuffles: Sequence[float], name: str, theme: Theme = HOUSE,
            scale: tuple[float, float] | None = None) -> Figure:
    """The floors while a run is going: the answers that have landed, and no line yet.

    The line needs every answer, so it is not drawn before the library has made the reading.
    """
    fig, ax = dots(repeats, shuffles, theme)
    again = "1 answer" if len(repeats) == 1 else f"{len(repeats)} answers"
    words = (f"{again} to the same request and {len(shuffles)} in another order so far. "
             "The line is drawn when every answer is in.")
    return finish(fig, ax, (*repeats, *shuffles), scale, f"the answer ({name})", words, theme)


def strip(ex: Explanation, theme: Theme = HOUSE, scale: tuple[float, float] | None = None) -> Figure:
    """The repeats and the other orders as dots, the line as a band; `scale` is the answer's, when it has one."""
    f, line = ex.floors, ex.reading.line
    fig, ax = dots(f.repeats, f.shuffles, theme)
    ax.add_patch(Rectangle((f.full - line, -0.6), 2 * line, 2.2, facecolor=theme.ground, edgecolor="none",
                           zorder=0, label="_band"))
    ax.axvline(f.full, color=theme.hairline, linewidth=1, zorder=1)
    label = f"the answer ({ex.target}); the band is the line of {line:.2f} around the answer to every fact"
    return finish(fig, ax, (*f.repeats, *f.shuffles, f.full - line, f.full + line), scale, label,
                  floors_caption(ex), theme)
