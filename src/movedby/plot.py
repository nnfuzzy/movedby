"""Two charts, for the two things a table shows badly (needs the `plot` extra: matplotlib).

- `bars`: each fact's value against the line. A bar to the right carries the answer (it falls
  without the fact); a bar to the left holds it back (it rises without it). The band is the
  line: a bar inside it is not named. The ring on each row is leave-one-out, so a long bar
  with its ring at zero is a fact that another one hides from the probe.
- `waterfall`: the walk from the answer on no fact to the answer on every fact, one step a
  fact, each with an edge in the ink (dark on the house's paper) at the end it arrives at.
  With Shapley values the steps add up
  to the move; with leave-one-out they need not, and the title says by how much they miss.

Colour says one thing only: the accent marks the facts the reading names, and every other
mark is quiet. The direction of a bar is the side of zero it lies on, so nobody has to tell
two hues apart. Under each figure stands the reading's caption (`movedby.report.caption`):
what to follow, and what set the line. Every colour comes from `movedby.theme`; pass
`theme=` for another one. The report's text table is the table view.
"""

import textwrap
from collections.abc import Sequence
from functools import cache

from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

from movedby.case import Case
from movedby.report import caption, says
from movedby.run import Explanation
from movedby.theme import HOUSE, Theme, dark

SAYS = 44  # characters of what a fact says on its row
WIDTH = 9.5  # inches
CAPTION = 118  # characters of a caption's line at that width


@cache
def installed() -> frozenset[str]:
    return frozenset(font_manager.get_font_names())


def family(wanted: Sequence[str]) -> str:
    """The first of `wanted` that is installed: asking for one that is not makes matplotlib warn on every draw."""
    return next((name for name in wanted if name in installed()), "DejaVu Sans")


def frame(rows: int, theme: Theme) -> tuple[Figure, Axes]:
    fig = Figure(figsize=(WIDTH, 0.42 * rows + 2.7), facecolor=theme.paper)
    ax = fig.add_subplot()
    ax.set_facecolor(theme.paper)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(theme.hairline)
    ax.tick_params(colors=theme.quiet, labelcolor=theme.ink_soft, length=0)
    ax.grid(axis="x", color=theme.grid, linewidth=0.6)
    ax.set_axisbelow(True)
    for tick in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        tick.set_fontfamily(family(theme.font))
    return fig, ax


def label(case: Case, key: str) -> str:
    fact = next((f for f in case.facts if f.id == key), None)
    if fact is None:
        return key
    text = says(case, fact)
    return f"{key}  {text[:SAYS - 1] + '…' if len(text) > SAYS else text}"


def finish(fig: Figure, ax: Axes, ex: Explanation, title: str, theme: Theme, below: float) -> None:
    """The title in the display face, the caption under the figure, and room for both."""
    sans = family(theme.font)
    fig.suptitle(title, x=0.015, y=0.975, ha="left", va="top", color=theme.ink, fontsize=14,
                 fontfamily=family(theme.display))
    for tick in ax.get_yticklabels():
        tick.set_fontfamily(sans)
    for text in ax.texts:
        text.set_fontfamily(sans)
    fig.tight_layout(rect=(0, below, 1, 0.93))
    fig.text(0.015, 0.02, textwrap.fill(caption(ex), CAPTION), ha="left", va="bottom", color=theme.ink,
             fontsize=9, fontfamily=sans)


def bars(ex: Explanation, case: Case, most: int | None = None, theme: Theme = HOUSE) -> Figure:
    a, r = ex.attribution, ex.reading
    keys = sorted(a.values, key=lambda k: -abs(a.values[k]))[:most]
    named = dict(r.carries) | dict(r.holds_back)
    sans = family(theme.font)
    fig, ax = frame(len(keys), theme)
    y = list(range(len(keys)))[::-1]
    values = [a.values[k] for k in keys]
    ax.add_patch(Rectangle((-r.line, -0.6), 2 * r.line, len(keys) + 0.2, facecolor=theme.ground,
                           edgecolor="none", zorder=0, label="_band"))
    ax.barh(y, values, height=0.5, color=[theme.accent if k in named else theme.quiet for k in keys], zorder=2)
    loo = [a.loo.get(k, 0.0) for k in keys if k in a.loo]
    if len(loo) == len(keys):
        ax.scatter(loo, y, s=38, facecolors="none", edgecolors=theme.ink_soft, linewidths=1.4, zorder=3,
                   label="leave-one-out")
    span = max([abs(v) for v in values + loo] + [r.line]) or 1.0
    ring = dict(zip(keys, loo, strict=False)) if len(loo) == len(keys) else {}
    for yi, k, v in zip(y, keys, values, strict=True):
        if k in named:
            # past whichever reaches further on the bar's side, the bar or its ring
            reach = max(v, ring.get(k, v)) if v > 0 else min(v, ring.get(k, v))
            ax.annotate(f"{v:+.2f}", (reach, yi), xytext=(9 if v > 0 else -9, 0), textcoords="offset points",
                        va="center", ha="left" if v > 0 else "right", color=theme.ink, fontsize=9, zorder=4)
    ax.axvline(0, color=theme.hairline, linewidth=1, zorder=1)
    ax.set_xlim(-1.25 * span, 1.25 * span)
    ax.set_ylim(-0.7, len(keys) - 0.3)
    ax.set_yticks(y, [label(case, k) for k in keys], fontsize=9)
    ax.set_xlabel("value of the fact: to the left it holds the answer back, to the right it carries it",
                  color=theme.ink_soft, fontsize=9, fontfamily=sans)
    handles = [Patch(color=theme.accent, label="named: it clears the line"),
               Patch(color=theme.quiet, label="not named"),
               Line2D([], [], marker="o", linestyle="none", markerfacecolor="none",
                      markeredgecolor=theme.ink_soft, label="leave-one-out"),
               Patch(facecolor=theme.ground, edgecolor=theme.hairline, linewidth=0.6,
                     label=f"the line: ±{r.line:.2f}")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=4, frameon=False,
              fontsize=8, labelcolor=theme.ink_soft, prop={"family": sans, "size": 8})
    finish(fig, ax, ex, f"{r.word}: {ex.target} · {ex.judge}", theme, below=0.07)
    return fig


def waterfall(ex: Explanation, case: Case, most: int = 10, theme: Theme = HOUSE) -> Figure:
    a, r = ex.attribution, ex.reading
    ordered = sorted(a.values, key=lambda k: -abs(a.values[k]))
    shown, rest = ordered[:most], ordered[most:]
    if len(rest) == 1:  # folding a single fact into a row of its own hides it for nothing
        shown, rest = ordered, []
    steps = [(label(case, k), a.values[k], k in dict(r.carries) | dict(r.holds_back)) for k in shown]
    if rest:
        steps.append((f"{len(rest)} other facts", sum(a.values[k] for k in rest), False))
    fig, ax = frame(len(steps) + 2, theme)
    rows = len(steps) + 2
    y_start, y_end = rows - 1, 0
    total = a.none
    for i, (_, v, is_named) in enumerate(steps):
        yi = rows - 2 - i
        ax.barh(yi, v, left=total, height=0.5, color=theme.accent if is_named else theme.quiet, zorder=2)
        # no colour says the sign, so the end a step arrives at gets an edge in the ink
        ax.plot([total + v, total + v], [yi - 0.25, yi + 0.25], color=theme.ink, linewidth=1.6,
                solid_capstyle="butt", zorder=3, label="_end")
        if is_named:
            ax.annotate(f"{v:+.2f}", (total + v, yi), xytext=(6 if v > 0 else -6, 0),
                        textcoords="offset points", va="center", ha="left" if v > 0 else "right",
                        color=theme.ink, fontsize=9, zorder=4)
        total += v
    for x in (a.none, a.full):
        ax.axvline(x, color=theme.hairline, linewidth=1, zorder=1)
    ticks = [y_start, *range(rows - 2, 0, -1), y_end]
    names = [f"no fact  {a.none:.2f}", *(s[0] for s in steps), f"every fact  {a.full:.2f}"]
    ax.set_yticks(ticks, names, fontsize=9)
    ax.set_ylim(-0.7, rows - 0.3)
    lo = min(a.none, a.full, *(a.none + sum(s[1] for s in steps[:i + 1]) for i in range(len(steps))))
    hi = max(a.none, a.full, *(a.none + sum(s[1] for s in steps[:i + 1]) for i in range(len(steps))))
    pad = 0.15 * (hi - lo or 1.0)
    ax.set_xlim(lo - pad, hi + pad)
    edge = "light" if dark(theme) else "dark"  # the ink, as it looks on this theme's paper
    ax.set_xlabel(f"the answer ({ex.target}); each step ends at its {edge} edge", color=theme.ink_soft,
                  fontsize=9, fontfamily=family(theme.font))
    title = f"from no fact to every fact · {r.word} · {ex.judge}"
    if abs(a.gap) > 1e-9:
        title += f" · the values miss the move by {a.gap:+.2f}"
    finish(fig, ax, ex, title, theme, below=0.07)
    return fig
