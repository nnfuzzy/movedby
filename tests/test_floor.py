"""Floors and the reading: nothing is named below the judge's own noise or below what order alone does."""

import math
import random

import pytest

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.estimators import Attribution, LeaveOneOut
from movedby.floor import Floors, floors, noise_line
from movedby.judges import Function
from movedby.read import read
from movedby.result import Ok
from movedby.run import explain
from movedby.target import P

# The 2026-11-25 desk101 probe, idea 6: Jev's three repeats and five shuffles, Decisions' too.
JEV = floors((0.81, 0.76, 0.82), (0.85, 0.86, 0.81, 0.90, 0.86), 12)
DECISIONS = floors((0.55, 0.55, 0.55), (0.77, 0.65, 0.36, 0.87, 0.49), 12)


def test_the_repeat_floor_and_the_order_floor():
    assert JEV.repeat_spread == pytest.approx(0.06)
    assert JEV.order_floor == pytest.approx(0.90 - (0.81 + 0.76 + 0.82) / 3)
    assert DECISIONS.repeat_spread == 0
    assert DECISIONS.repeat_sd == 0
    assert DECISIONS.order_floor == pytest.approx(0.32)


def test_a_deterministic_judge_has_no_noise_line_but_still_an_order_floor():
    assert DECISIONS.noise_line == 0
    assert DECISIONS.line(0.05) == pytest.approx(0.32)


def test_the_line_is_the_largest_of_the_stated_line_the_noise_line_and_the_order_floor():
    assert JEV.line(0.05) == max(0.05, JEV.noise_line, JEV.order_floor)
    assert JEV.line(0.9) == 0.9


def test_the_noise_line_is_for_the_largest_of_n_effects_not_one():
    one, twelve = noise_line(0.02, 1), noise_line(0.02, 12)
    assert twelve > one
    # one effect is a difference of two answers: sd * sqrt(2) * 1.96 at n = 1
    assert one == pytest.approx(0.02 * math.sqrt(2) * 1.959964, rel=1e-4)


def test_a_measured_noise_sd_from_elsewhere_overrides_three_repeats():
    measured = floors((0.81, 0.76, 0.82), (), 12, noise_sd=0.01)
    assert measured.noise_line == pytest.approx(noise_line(0.01, 12))


def test_no_repeats_and_no_shuffles_are_floors_of_zero():
    empty = floors((0.5,), (), 4)
    assert (empty.repeat_spread, empty.order_floor, empty.noise_line) == (0, 0, 0)


# --- the reading: signed, against the line, in one word --------------------------------


def attribution(values, none, full, loo=None):
    return Attribution(values, loo or values, none, full)


def test_carries_and_holds_back_are_listed_apart_largest_first():
    values = {"a": 0.43, "b": 0.17, "c": -0.12, "d": 0.03}
    got = read(attribution(values, 0.02, 0.68), Floors((0.68,), (), 4), 0.1)
    assert got.carries == (("a", 0.43), ("b", 0.17))
    assert got.holds_back == (("c", -0.12),)
    assert got.word == "moved"


def test_hidden_both_ends_apart_and_no_fact_past_the_line():
    got = read(attribution({"a": 0.04, "b": 0.03}, 0.02, 0.80), Floors((0.8,), (), 2), 0.07)
    assert got.word == "hidden"


def test_flat_nothing_moves():
    assert read(attribution({"a": 0.01}, 0.30, 0.32), Floors((0.32,), (), 1), 0.05).word == "flat"


def test_saturated_both_ends_at_the_edge_of_the_scale():
    got = read(attribution({"a": 0.0}, 0.99, 1.0), Floors((1.0,), (), 1), 0.05, scale=(0, 1))
    assert got.word == "saturated"
    assert read(attribution({"a": 0.0}, 0.99, 1.0), Floors((1.0,), (), 1), 0.05).word == "flat"


def test_below_the_order_floor_when_reordering_moves_it_as_much_as_every_fact_together():
    # desk101 idea 9, Decisions, 2026-11-26: 0.00 with no headline, 0.40 with all twelve,
    # and the same twelve in five other orders as far as 0.58 from it.
    floor = Floors((0.40, 0.40, 0.40), (0.98, 0.10, 0.35, 0.62, 0.20), 12)
    got = read(attribution({"h11": -0.49, "h2": 0.35}, 0.0, 0.40), floor, 0.05)
    assert got.line == pytest.approx(0.58)
    assert got.word == "below the order floor"


def test_flat_still_wins_when_nothing_moves_at_all():
    floor = Floors((0.30,), (0.38,), 2)
    assert read(attribution({"a": 0.01}, 0.30, 0.31), floor, 0.05).word == "flat"


def test_a_monotone_question_reports_deletions_that_raise_it_past_the_line():
    values = {"a": 0.30, "b": -0.21, "c": -0.02}
    got = read(attribution(values, 0.0, 0.55), Floors((0.55,), (), 3), 0.05, monotone=True)
    assert got.violations == (("b", -0.21),)
    assert read(attribution(values, 0.0, 0.55), Floors((0.55,), (), 3), 0.05).violations == ()


def test_a_fact_shapley_credits_and_leave_one_out_misses_is_flagged():
    shapley_like = attribution({"a": 0.4, "b": 0.4}, 0.1, 0.9, loo={"a": 0.0, "b": 0.0})
    got = read(shapley_like, Floors((0.9,), (), 2), 0.05)
    assert got.hidden_from_loo == ("a", "b")


def test_the_order_floor_decides_when_it_is_the_largest():
    # The Decisions case: effects up to 0.31, an order floor of 0.32: nothing is named.
    values = {"h9": -0.31, "h2": -0.29, "h3": 0.26}
    got = read(attribution(values, 0.0, 0.55), DECISIONS, 0.05, monotone=True)
    assert got.line == pytest.approx(0.32)
    assert got.carries == ()
    assert got.holds_back == ()
    assert got.violations == ()


# --- a noisy zoo: a dummy fact is named no more often than the line allows -------------


def noisy_additive(seed, sd=0.02):
    rng = random.Random(seed)
    weights = {"a": 0.3, "b": -0.15, "c": 0.1, "d": 0.0, "e": 0.05, "f": 0.0}

    def fn(state, questions):
        p = 0.3 + sum(weights[h] for h in state["headlines"]) + rng.gauss(0, sd)
        return {"yes": NoulAnswer(min(1.0, max(0.0, p)))}

    return fn


def test_a_dummy_fact_is_seldom_named_on_a_noisy_judge(tmp_path):
    heads = ["a", "b", "c", "d", "e", "f"]
    case = Case({"headlines": heads}, tuple(Fact(h, ("headlines", i), Delete()) for i, h in enumerate(heads)),
                {"yes": {"type": "noul"}})
    named = 0
    for seed in range(40):
        match explain(Function(noisy_additive(seed), name=f"noisy-{seed}"), case, P("yes"), LeaveOneOut(),
                      ledger=tmp_path / f"{seed}.jsonl", line=0.0, pay=True, repeats=8, shuffles=0,
                      workers=1):
            case Ok(got):
                marked = {i for i, _ in got.reading.carries + got.reading.holds_back}
                named += bool(marked & {"d", "f"})
                assert "a" in marked  # the real effect stays visible
            case other:
                raise AssertionError(other)
    assert named <= 4  # 10 percent of the runs, for a line set at 5 percent over all six facts
