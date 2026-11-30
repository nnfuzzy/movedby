"""The noise line: sized for the estimate it is held against, and honest about few repeats.

Measured on 2026-11-28 with the old line (a normal quantile on the sd of three repeats): a
fact that does nothing was named in 14.5% of 400 noisy runs. These tests pin the repair.
"""

import math
import random
from statistics import NormalDist, stdev

import pytest

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.estimators import (
    Attribution,
    Exact,
    LeaveOneOut,
    Orders,
    exact_factor,
    orders,
    orders_factor,
    shapley_over,
)
from movedby.floor import SQRT2, Floors, floors, halves_se, level, noise_line, t_quantile
from movedby.judges import Function
from movedby.read import read
from movedby.run import explain
from movedby.target import P

# --- Student's t, from the closed-form series -------------------------------------------


@pytest.mark.parametrize(("p", "df", "t"), [
    (0.975, 1, 12.706), (0.975, 2, 4.303), (0.975, 4, 2.776), (0.975, 7, 2.365),
    (0.995, 10, 3.169), (0.999, 5, 5.893), (0.975, 30, 2.042), (0.95, 3, 2.353),
])
def test_t_quantile_matches_the_tables(p, df, t):
    assert t_quantile(p, df) == pytest.approx(t, abs=2e-3)


def test_t_quantile_nears_the_normal_with_many_degrees_of_freedom():
    assert t_quantile(0.975, 2000) == pytest.approx(NormalDist().inv_cdf(0.975), abs=2e-3)


def test_t_quantile_refuses_what_it_cannot_answer():
    with pytest.raises(ValueError, match="degree of freedom"):
        t_quantile(0.975, 0)
    with pytest.raises(ValueError, match=r"0\.5 <= p < 1"):
        t_quantile(1.0, 3)


# --- the line for single differences: t on the repeats ----------------------------------


def test_an_sd_estimated_from_few_repeats_uses_students_t():
    repeats = (0.81, 0.76, 0.82)
    f = floors(repeats, (), 12)
    assert f.noise_line == pytest.approx(SQRT2 * stdev(repeats) * t_quantile(level(12), 2))
    assert f.noise_line > 3 * noise_line(stdev(repeats), 12)  # three repeats: far above the normal line
    assert f.noise_from == "3 repeats"


def test_more_repeats_bring_the_line_down_toward_the_normal_one():
    rng = random.Random(1)
    lines = [floors(tuple(0.5 + 0.02 * rng.gauss(0, 1) for _ in range(k)), (), 12) for k in (3, 5, 8, 30)]
    ratios = [f.noise_line / noise_line(f.repeat_sd, 12) for f in lines]
    assert ratios == sorted(ratios, reverse=True)
    assert ratios[-1] < 1.25


def test_a_stated_sd_is_taken_as_known():
    f = floors((0.81, 0.76, 0.82), (), 12, noise_sd=0.01)
    assert f.noise_line == pytest.approx(noise_line(0.01, 12))
    assert f.noise_from == "a stated noise sd"


def test_one_repeat_measures_no_noise_and_says_so():
    f = floors((0.5,), (), 4)
    assert f.noise_line == 0
    assert f.noise_from == "not measured (1 repeat)"


# --- the line follows the estimator ------------------------------------------------------


def test_an_exact_shapley_value_is_less_noisy_than_one_difference():
    assert exact_factor(1) == pytest.approx(SQRT2)  # one fact: the value is one difference
    assert exact_factor(2) == pytest.approx(1.0)
    assert exact_factor(4) == pytest.approx(math.sqrt(2 * (1 + 1 / 3 + 1 / 3 + 1)) / 4)
    assert exact_factor(10) < 0.25


def test_the_exact_factor_is_what_simulation_gives():
    # Pure noise on every coalition of four facts: the sd of a Shapley value over many draws.
    from zoo import every

    from movedby.estimators import shapley

    players, rng, draws = tuple("abcd"), random.Random(7), []
    for _ in range(4000):
        v = {s: rng.gauss(0, 1) for s in every(players)}
        draws.append(shapley(players, v)["a"])
    assert stdev(draws) == pytest.approx(exact_factor(4), rel=0.05)


def test_the_orders_factor_is_what_simulation_gives():
    # Pure noise on every coalition of six facts, ten pairs of orders: the walks share most coalitions.
    from zoo import every

    players, rng = tuple("abcdef"), random.Random(11)
    walks = orders(Orders(pairs=10, seed=1), players)
    draws = {p: [] for p in players}
    for _ in range(3000):
        v = {s: rng.gauss(0, 1) for s in every(players)}
        for p, x in shapley_over(walks, v).items():
            draws[p].append(x)
    assert max(stdev(xs) for xs in draws.values()) == pytest.approx(orders_factor(walks), rel=0.06)
    # Quieter than one difference (1.41); less quiet than twenty walks sharing nothing would be (0.32).
    assert 0.5 < orders_factor(walks) < 1.0


def test_sampled_orders_take_the_larger_of_the_answers_noise_and_the_halves_spread():
    first = {"a": 0.30, "b": 0.10, "c": 0.02}
    second = {"a": 0.24, "b": 0.14, "c": -0.02}
    se = math.sqrt(((0.06**2) + (0.04**2) + (0.04**2)) / 3 / 4)
    assert halves_se((first, second)) == pytest.approx(se)
    repeats = (0.6, 0.62, 0.62)
    from_answers = 0.3 * stdev(repeats) * t_quantile(level(3), 2)
    from_halves = se * t_quantile(level(3), 3)
    quiet = floors(repeats, (), 3, factor=0.3, halves=(first, second))
    assert from_halves > from_answers
    assert quiet.noise_line == pytest.approx(from_halves)  # the orders' sampling error is the larger
    assert quiet.noise_from == "3 repeats and the two halves of the orders"
    agreeing = floors(repeats, (), 3, factor=0.3, halves=(first, first))
    assert agreeing.noise_line == pytest.approx(from_answers)  # halves that agree do not lower the line
    assert quiet.loo_noise_line == pytest.approx(SQRT2 * stdev(repeats) * t_quantile(level(3), 2))


def test_no_halves_no_halves_line():
    assert halves_se(None) is None


# --- the reading uses the right line for each column ------------------------------------


def test_a_violation_is_judged_against_the_line_for_single_differences():
    # Quiet halves give the values a low line; the leave-one-out column is one difference per
    # fact and keeps the repeats' line. A deletion effect between the two is no violation.
    halves = ({"a": 0.30, "b": 0.01}, {"a": 0.31, "b": 0.01})
    a = Attribution({"a": 0.305, "b": 0.01}, {"a": 0.30, "b": -0.08}, 0.1, 0.42, halves)
    # An averaged value: a fifth of one answer's noise.
    f = floors((0.42, 0.40, 0.44), (), 2, factor=0.2, halves=halves)
    got = read(a, f, 0.02, monotone=True)
    assert got.line < 0.08 < got.loo_line
    assert got.carries == (("a", 0.305),)
    assert got.violations == ()


def test_a_named_fact_whose_halves_disagree_is_unsettled():
    halves = ({"n7": 0.30, "n10": 0.14, "n1": 0.19, "x": 0.0},
              {"n7": 0.24, "n10": 0.20, "n1": 0.05, "x": 0.0})
    values = {k: (halves[0][k] + halves[1][k]) / 2 for k in halves[0]}
    a = Attribution(values, dict.fromkeys(values, 0.0), 0.06, 0.60, halves)
    got = read(a, Floors((0.6,), (0.5,), 4), 0.05)  # an order floor of 0.10 sets the line
    assert [k for k, _ in got.carries] == ["n7", "n10", "n1"]
    assert got.unsettled == ("n1",)  # +0.19 against +0.05: further apart than the line


def test_halves_of_opposite_sign_are_unsettled_too():
    halves = ({"a": 0.30}, {"a": -0.02})
    a = Attribution({"a": 0.14}, {"a": 0.1}, 0.1, 0.3, halves)
    assert read(a, Floors((0.3,), (), 1), 0.05).unsettled == ("a",)


# --- the measurement: a fact that does nothing is seldom named ---------------------------

HEADS = list("abcdef")
WEIGHTS = {"a": 0.3, "b": -0.15, "c": 0.1, "d": 0.0, "e": 0.05, "f": 0.0}
CASE = Case({"headlines": HEADS}, tuple(Fact(h, ("headlines", i), Delete()) for i, h in enumerate(HEADS)),
            {"yes": {"type": "noul"}})


def noisy(seed, sd=0.02):
    rng = random.Random(seed)

    def fn(state, questions):
        return {"yes": NoulAnswer(0.3 + sum(WEIGHTS[h] for h in state["headlines"]) + rng.gauss(0, sd))}

    return Function(fn, name=f"noisy-{seed}")


def dummies_named(estimator, tmp_path, runs, **kw):
    named = 0
    for seed in range(runs):
        got = explain(noisy(seed), CASE, P("yes"), estimator, ledger=tmp_path / f"{seed}.jsonl", line=0.0,
                      pay=True, shuffles=0, workers=1, **kw).value
        named += bool({k for k, _ in got.reading.carries + got.reading.holds_back} & {"d", "f"})
    return named


@pytest.mark.parametrize("repeats", [3, 5])
def test_leave_one_out_seldom_names_a_dummy_even_with_few_repeats(repeats, tmp_path):
    assert dummies_named(LeaveOneOut(), tmp_path, 100, repeats=repeats) <= 6  # was 14.5% at three repeats


def test_exact_values_seldom_name_a_dummy(tmp_path):
    assert dummies_named(Exact(), tmp_path, 60) <= 4


def test_sampled_orders_seldom_name_a_dummy(tmp_path):
    assert dummies_named(Orders(pairs=10, seed=1), tmp_path, 60) <= 4  # was 17% on the halves alone


def test_the_default_is_five_repeats(tmp_path):
    got = explain(noisy(0), CASE, P("yes"), LeaveOneOut(), ledger=tmp_path / "d.jsonl", line=0.0, pay=True,
                  shuffles=0, workers=1).value
    assert len(got.floors.repeats) == 5
