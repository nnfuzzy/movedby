"""Two charts that carry meaning: the values against the line, and the walk from no fact to every fact."""

import pytest

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")

from matplotlib.colors import to_hex  # noqa: E402

from movedby.answers import NoulAnswer  # noqa: E402
from movedby.case import Case, Delete, Fact  # noqa: E402
from movedby.estimators import Exact  # noqa: E402
from movedby.judges import Function  # noqa: E402
from movedby.plot import bars, waterfall  # noqa: E402
from movedby.report import caption  # noqa: E402
from movedby.run import explain  # noqa: E402
from movedby.target import P  # noqa: E402
from movedby.theme import DUSK, HOUSE  # noqa: E402

HEADS = ["Yields rise", "Fed holds", "Bonds slide", "Tech rallies"]
CASE = Case({"headlines": HEADS}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(4)),
            {"against": {"type": "noul"}})
WEIGHT = {"Yields rise": 0.35, "Fed holds": -0.08, "Bonds slide": 0.25, "Tech rallies": 0.0}


def judge(state, questions):
    heads = state["headlines"]
    best = max((WEIGHT[h] for h in heads if WEIGHT[h] > 0), default=0.0)
    return {"against": NoulAnswer(0.1 + best + sum(WEIGHT[h] for h in heads if WEIGHT[h] < 0))}


@pytest.fixture
def explained(tmp_path):
    return explain(Function(judge), CASE, P("against"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05,
                   pay=True).value


def bar_patches(ax):
    return [p for p in ax.patches if p.get_label() != "_band"]


def named_of(ex):
    return {k for k, _ in (*ex.reading.carries, *ex.reading.holds_back)}


def by_size(ex):
    return sorted(ex.attribution.values, key=lambda k: -abs(ex.attribution.values[k]))


def test_the_accent_marks_exactly_the_facts_the_reading_names(explained):
    ax = bars(explained, CASE).axes[0]
    patches = bar_patches(ax)
    assert len(patches) == 4
    in_accent = {k for k, p in zip(by_size(explained), patches, strict=True)
                 if to_hex(p.get_facecolor()) == HOUSE.accent}
    assert in_accent == named_of(explained)
    assert {to_hex(p.get_facecolor()) for p in patches} == {HOUSE.accent, HOUSE.quiet}


def test_a_bars_colour_does_not_depend_on_its_sign(explained):
    # the side of zero says the direction: a named fact that raises and one that lowers share the accent
    values = explained.attribution.values
    named = named_of(explained)
    assert any(values[k] > 0 for k in named)
    assert any(values[k] < 0 for k in named)
    ax = bars(explained, CASE).axes[0]
    accents = [p for p in bar_patches(ax) if to_hex(p.get_facecolor()) == HOUSE.accent]
    assert {p.get_width() > 0 for p in accents} == {True, False}


def test_every_figure_carries_the_readings_caption(explained):
    for fig in (bars(explained, CASE), waterfall(explained, CASE)):
        assert caption(explained) in [" ".join(t.get_text().split()) for t in fig.texts]


def test_another_theme_is_drawn_in_its_own_colours(explained):
    from dataclasses import replace

    mine = replace(HOUSE, accent="#b85c41", paper="#faf9f5")
    fig = bars(explained, CASE, theme=mine)
    assert to_hex(fig.get_facecolor()) == "#faf9f5"
    assert "#b85c41" in {to_hex(p.get_facecolor()) for p in bar_patches(fig.axes[0])}


def test_drawing_asks_for_no_font_or_glyph_that_is_not_there(explained, caplog):
    import logging
    import warnings

    from matplotlib.backends.backend_agg import FigureCanvasAgg

    with (caplog.at_level(logging.WARNING, logger="matplotlib.font_manager"),
          warnings.catch_warnings(record=True) as raised):
        warnings.simplefilter("always")
        for fig in (bars(explained, CASE), waterfall(explained, CASE)):
            FigureCanvasAgg(fig).draw()
    assert [r.getMessage() for r in caplog.records] == []
    assert [str(w.message) for w in raised] == []


def test_a_step_of_the_walk_shows_where_it_ends_without_a_colour(explained):
    # Without a colour for the sign, a floating bar would not say which way it goes:
    # every step carries a dark edge at the end it arrives at.
    ax = waterfall(explained, CASE).axes[0]
    a = explained.attribution
    at, ends = a.none, []
    for fact in by_size(explained):
        at += a.values[fact]
        ends.append(at)
    edges = sorted(line.get_xdata()[0] for line in ax.lines if line.get_label() == "_end")
    assert edges == pytest.approx(sorted(ends))
    assert {to_hex(line.get_color()) for line in ax.lines if line.get_label() == "_end"} == {HOUSE.ink}
    assert "dark edge" in ax.get_xlabel()


def test_under_a_dark_theme_the_edge_of_a_step_is_light_and_the_words_say_so(explained):
    ax = waterfall(explained, CASE, theme=DUSK).axes[0]
    assert {to_hex(line.get_color()) for line in ax.lines if line.get_label() == "_end"} == {DUSK.ink}
    assert "light edge" in ax.get_xlabel() and "dark edge" not in ax.get_xlabel()


def test_the_steps_of_a_walk_are_in_the_accent_only_where_the_fact_is_named(explained):
    ax = waterfall(explained, CASE).axes[0]
    in_accent = {k for k, p in zip(by_size(explained), bar_patches(ax), strict=True)
                 if to_hex(p.get_facecolor()) == HOUSE.accent}
    assert in_accent == named_of(explained)


def test_the_band_spans_the_line(explained):
    ax = bars(explained, CASE).axes[0]
    band = [p for p in ax.patches if p.get_label() == "_band"]
    assert len(band) == 1
    assert to_hex(band[0].get_facecolor()) == HOUSE.ground
    x0, x1 = band[0].get_x(), band[0].get_x() + band[0].get_width()
    assert (x0, x1) == pytest.approx((-explained.line, explained.line))


def test_only_named_facts_get_a_value_label(explained):
    ax = bars(explained, CASE).axes[0]
    labels = [t.get_text() for t in ax.texts]
    named = len(explained.reading.carries) + len(explained.reading.holds_back)
    assert len(labels) == named
    assert all(t.startswith(("+", "-")) for t in labels)


def test_rows_say_what_each_fact_says(explained):
    ax = bars(explained, CASE).axes[0]
    ticks = " ".join(t.get_text() for t in ax.get_yticklabels())
    assert "Yields rise" in ticks
    assert "h0" in ticks


def test_leave_one_out_is_a_ring_on_every_row(explained):
    ax = bars(explained, CASE).axes[0]
    rings = [c for c in ax.collections if c.get_label() == "leave-one-out"]
    assert len(rings) == 1
    assert len(rings[0].get_offsets()) == 4


def test_the_waterfall_walks_from_no_fact_to_every_fact(explained):
    ax = waterfall(explained, CASE).axes[0]
    steps = bar_patches(ax)
    assert len(steps) == 4
    a = explained.attribution
    # each bar starts where the one before ended: from no fact, by size of value, to every fact
    at = a.none
    for bar, fact in zip(steps, sorted(a.values, key=lambda k: -abs(a.values[k])), strict=True):
        low, high = sorted((bar.get_x(), bar.get_x() + bar.get_width()))
        start, end = sorted((at, at + a.values[fact]))
        assert (low, high) == pytest.approx((start, end))
        at += a.values[fact]
    assert at == pytest.approx(a.full)
    ticks = " ".join(t.get_text() for t in ax.get_yticklabels())
    assert "no fact" in ticks
    assert "every fact" in ticks


def test_a_single_leftover_fact_gets_its_own_row_not_a_fold(explained):
    ax = waterfall(explained, CASE, most=3).axes[0]
    ticks = " ".join(t.get_text() for t in ax.get_yticklabels())
    assert "other fact" not in ticks
    assert len(bar_patches(ax)) == 4


def test_a_waterfall_folds_the_small_facts_into_one_row(tmp_path):
    heads = [f"headline {i}" for i in range(15)]
    case = Case({"headlines": heads}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(15)),
                {"yes": {"type": "noul"}})

    def many(state, questions):
        return {"yes": NoulAnswer(min(1.0, 0.05 + 0.04 * len(state["headlines"])))}

    from movedby.estimators import Orders

    ex = explain(Function(many), case, P("yes"), Orders(pairs=2, seed=1), ledger=tmp_path / "m.jsonl",
                 line=0.05, pay=True, shuffles=0).value
    ax = waterfall(ex, case, most=8).axes[0]
    assert len(bar_patches(ax)) == 9  # eight facts and one row for the other seven
    assert any("7 other facts" in t.get_text() for t in ax.get_yticklabels())
