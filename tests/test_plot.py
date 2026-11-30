"""Two charts that carry meaning: the values against the line, and the walk from no fact to every fact."""

import pytest

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")

from matplotlib.colors import to_hex  # noqa: E402

from movedby.answers import NoulAnswer  # noqa: E402
from movedby.case import Case, Delete, Fact  # noqa: E402
from movedby.estimators import Exact  # noqa: E402
from movedby.judges import Function  # noqa: E402
from movedby.plot import BAND, DOWN, UP, bars, waterfall  # noqa: E402
from movedby.run import explain  # noqa: E402
from movedby.target import P  # noqa: E402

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


def test_one_bar_per_fact_coloured_by_direction(explained):
    fig = bars(explained, CASE)
    ax = fig.axes[0]
    patches = bar_patches(ax)
    assert len(patches) == 4
    colours = {round(p.get_width(), 6): to_hex(p.get_facecolor()) for p in patches}
    assert all(c == UP for w, c in colours.items() if w > 0)
    assert all(c == DOWN for w, c in colours.items() if w < 0)


def test_the_band_spans_the_line(explained):
    ax = bars(explained, CASE).axes[0]
    band = [p for p in ax.patches if p.get_label() == "_band"]
    assert len(band) == 1
    assert to_hex(band[0].get_facecolor()) == BAND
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
