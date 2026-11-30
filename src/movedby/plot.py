"""Two charts, for the two things a table shows badly (needs the `plot` extra: matplotlib).

- `bars`: each fact's value against the line. Blue: the answer falls without the fact (it
  carries it); red: the answer rises without it (it holds it back). The gray band is the
  line: a bar inside it is not named. The ring on each row is leave-one-out, so a long bar
  with its ring at zero is a fact that another one hides from the probe.
- `waterfall`: the walk from the answer on no fact to the answer on every fact, one step a
  fact. With Shapley values the steps add up to the move; with leave-one-out they need not,
  and the title says by how much they miss.

Colours: the diverging pair blue/red with the neutral gray midpoint (validated: CVD dE 21.6,
normal-vision dE 32.3, both at least 3:1 on the surface); every label in ink, never in a
series colour. The report's text table is the table view.
"""

from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

from movedby.case import Case
from movedby.report import says
from movedby.run import Explanation

UP = "#2a78d6"
DOWN = "#e34948"
BAND = "#f0efec"
INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"
SURFACE = "#fcfcfb"
SAYS = 44  # characters of what a fact says on its row


def colour(v: float) -> str:
    return UP if v > 0 else DOWN if v < 0 else MUTED


def frame(rows: int) -> tuple[Figure, Axes]:
    fig = Figure(figsize=(9.5, 0.42 * rows + 2.3), facecolor=SURFACE)
    ax = fig.add_subplot()
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(BASELINE)
    ax.tick_params(colors=MUTED, labelcolor=INK2, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    return fig, ax


def label(case: Case, key: str) -> str:
    fact = next((f for f in case.facts if f.id == key), None)
    if fact is None:
        return key
    text = says(case, fact)
    return f"{key}  {text[:SAYS - 1] + '…' if len(text) > SAYS else text}"


def bars(ex: Explanation, case: Case, most: int | None = None) -> Figure:
    a, r = ex.attribution, ex.reading
    keys = sorted(a.values, key=lambda k: -abs(a.values[k]))[:most]
    named = dict(r.carries) | dict(r.holds_back)
    fig, ax = frame(len(keys))
    y = list(range(len(keys)))[::-1]
    values = [a.values[k] for k in keys]
    ax.add_patch(Rectangle((-r.line, -0.6), 2 * r.line, len(keys) + 0.2, facecolor=BAND, edgecolor="none",
                           zorder=0, label="_band"))
    ax.barh(y, values, height=0.5, color=[colour(v) for v in values], zorder=2)
    loo = [a.loo.get(k, 0.0) for k in keys if k in a.loo]
    if len(loo) == len(keys):
        ax.scatter(loo, y, s=38, facecolors="none", edgecolors=INK2, linewidths=1.4, zorder=3,
                   label="leave-one-out")
    span = max([abs(v) for v in values + loo] + [r.line]) or 1.0
    ring = dict(zip(keys, loo, strict=False)) if len(loo) == len(keys) else {}
    for yi, k, v in zip(y, keys, values, strict=True):
        if k in named:
            # past whichever reaches further on the bar's side, the bar or its ring
            reach = max(v, ring.get(k, v)) if v > 0 else min(v, ring.get(k, v))
            ax.annotate(f"{v:+.2f}", (reach, yi), xytext=(9 if v > 0 else -9, 0), textcoords="offset points",
                        va="center", ha="left" if v > 0 else "right", color=INK, fontsize=9, zorder=4)
    ax.axvline(0, color=BASELINE, linewidth=1, zorder=1)
    ax.set_xlim(-1.25 * span, 1.25 * span)
    ax.set_ylim(-0.7, len(keys) - 0.3)
    ax.set_yticks(y, [label(case, k) for k in keys], fontsize=9)
    ax.set_xlabel("value of the fact (the answer with it minus without it, averaged over orders)",
                  color=INK2, fontsize=9)
    ax.set_title(f"{r.word}: {ex.target} · {ex.judge}", loc="left", color=INK, fontsize=11)
    handles = [Patch(color=UP, label="carries: the answer falls without it"),
               Patch(color=DOWN, label="holds back: the answer rises without it"),
               Line2D([], [], marker="o", linestyle="none", markerfacecolor="none", markeredgecolor=INK2,
                      label="leave-one-out"),
               Patch(facecolor=BAND, edgecolor=BASELINE, linewidth=0.6,
                     label=f"inside the line ±{r.line:.2f}: not named")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=False,
              fontsize=8, labelcolor=INK2)
    fig.tight_layout()
    return fig


def waterfall(ex: Explanation, case: Case, most: int = 10) -> Figure:
    a, r = ex.attribution, ex.reading
    ordered = sorted(a.values, key=lambda k: -abs(a.values[k]))
    shown, rest = ordered[:most], ordered[most:]
    if len(rest) == 1:  # folding a single fact into a row of its own hides it for nothing
        shown, rest = ordered, []
    steps = [(label(case, k), a.values[k], k in dict(r.carries) | dict(r.holds_back)) for k in shown]
    if rest:
        steps.append((f"{len(rest)} other facts", sum(a.values[k] for k in rest), False))
    fig, ax = frame(len(steps) + 2)
    rows = len(steps) + 2
    y_start, y_end = rows - 1, 0
    total = a.none
    for i, (_, v, is_named) in enumerate(steps):
        yi = rows - 2 - i
        ax.barh(yi, v, left=total, height=0.5, color=colour(v), zorder=2)
        if is_named:
            ax.annotate(f"{v:+.2f}", (total + v, yi), xytext=(6 if v > 0 else -6, 0),
                        textcoords="offset points", va="center", ha="left" if v > 0 else "right",
                        color=INK, fontsize=9, zorder=4)
        total += v
    for x in (a.none, a.full):
        ax.axvline(x, color=BASELINE, linewidth=1, zorder=1)
    ticks = [y_start, *range(rows - 2, 0, -1), y_end]
    names = [f"no fact  {a.none:.2f}", *(s[0] for s in steps), f"every fact  {a.full:.2f}"]
    ax.set_yticks(ticks, names, fontsize=9)
    ax.set_ylim(-0.7, rows - 0.3)
    lo = min(a.none, a.full, *(a.none + sum(s[1] for s in steps[:i + 1]) for i in range(len(steps))))
    hi = max(a.none, a.full, *(a.none + sum(s[1] for s in steps[:i + 1]) for i in range(len(steps))))
    pad = 0.15 * (hi - lo or 1.0)
    ax.set_xlim(lo - pad, hi + pad)
    ax.set_xlabel(f"the answer ({ex.target})", color=INK2, fontsize=9)
    title = f"from no fact to every fact · {r.word} · {ex.judge}"
    if abs(a.gap) > 1e-9:
        title += f" · the values miss the move by {a.gap:+.2f}"
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    fig.tight_layout()
    return fig
