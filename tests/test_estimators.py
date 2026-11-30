"""Estimators: which coalitions to ask (a plan, pure data) and what the answers come to."""

import math
from itertools import permutations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from zoo import additive, every, majority, synergy, twin

from movedby.estimators import (
    Exact,
    LeaveOneOut,
    Orders,
    Stories,
    attribute,
    leave_one_out,
    orders,
    plan,
    prefixes,
    shapley,
    shapley_over,
    steps,
)

ABC = ("a", "b", "c")


def close(x, y, tol=1e-9):
    return all(math.isclose(x[k], y[k], abs_tol=tol) for k in x) and x.keys() == y.keys()


# --- the zoo: known answers ----------------------------------------------------------


def test_additive_game_every_method_gives_the_weights():
    w = {"a": 0.1, "b": 0.3, "c": -0.2}
    v = additive(w, base=0.4)
    assert close(shapley(ABC, v), w)
    assert close(leave_one_out(ABC, v), w)


def test_twins_hide_each_other_from_leave_one_out_but_not_from_shapley():
    v = twin(ABC, "a", "b")
    assert close(shapley(ABC, v), {"a": 0.4, "b": 0.4, "c": 0.0})
    assert close(leave_one_out(ABC, v), {"a": 0.0, "b": 0.0, "c": 0.0})


def test_synergy_leave_one_out_hands_out_more_than_there_is():
    v = synergy(ABC, "a", "b")
    assert close(shapley(ABC, v), {"a": 0.5, "b": 0.5, "c": 0.0})
    assert close(leave_one_out(ABC, v), {"a": 1.0, "b": 1.0, "c": 0.0})
    got = attribute(Exact(), ABC, v)
    assert math.isclose(got.gap, 0.0, abs_tol=1e-12)
    assert math.isclose(attribute(LeaveOneOut(), ABC, v).gap, -1.0)


def test_any_three_of_five_share_equally():
    players = tuple("abcde")
    assert close(shapley(players, majority(players, 3)), dict.fromkeys(players, 0.2))


# --- the axioms, on random games ------------------------------------------------------


def games(most=6):
    """A random game: a value in [0, 1] for every coalition of 2 to `most` players."""

    @st.composite
    def build(draw):
        n = draw(st.integers(2, most))
        players = tuple("abcdefgh"[:n])
        coalitions = every(players)
        vals = draw(st.lists(st.floats(0, 1), min_size=len(coalitions), max_size=len(coalitions)))
        return players, dict(zip(coalitions, vals, strict=True))

    return build()


@given(games())
def test_efficiency_values_add_up_to_the_whole_move(game):
    players, v = game
    full, none = v[frozenset(players)], v[frozenset()]
    assert math.isclose(sum(shapley(players, v).values()), full - none, abs_tol=1e-9)


@given(games(), st.integers(0, 10_000))
def test_efficiency_holds_for_any_sampled_orders(game, seed):
    players, v = game
    full, none = v[frozenset(players)], v[frozenset()]
    got = shapley_over(orders(Orders(pairs=3, seed=seed), players), v)
    assert math.isclose(sum(got.values()), full - none, abs_tol=1e-9)


@given(games(most=5))
def test_two_roads_weighted_subsets_equal_the_mean_over_all_orders(game):
    players, v = game
    assert close(shapley(players, v), shapley_over(list(permutations(players)), v))


@given(games())
def test_symmetry_two_interchangeable_facts_get_the_same_value(game):
    players, v = game
    a, b = players[0], players[1]

    def swap(s):
        return frozenset(b if p == a else a if p == b else p for p in s)

    sym = {s: (x + v[swap(s)]) / 2 for s, x in v.items()}
    got = shapley(players, sym)
    assert math.isclose(got[a], got[b], abs_tol=1e-9)


@given(games())
def test_dummy_a_fact_the_answer_ignores_gets_zero(game):
    players, v = game
    d = players[-1]
    ignoring = {s: v[s - {d}] for s in v}
    assert math.isclose(shapley(players, ignoring)[d], 0.0, abs_tol=1e-9)


@st.composite
def two_games(draw, most=6):
    """Two random games on the same players."""
    n = draw(st.integers(2, most))
    players = tuple("abcdefgh"[:n])
    coalitions = every(players)
    size = len(coalitions)
    one = draw(st.lists(st.floats(0, 1), min_size=size, max_size=size))
    two = draw(st.lists(st.floats(0, 1), min_size=size, max_size=size))
    return players, dict(zip(coalitions, one, strict=True)), dict(zip(coalitions, two, strict=True))


@given(two_games())
def test_additivity_the_value_of_a_sum_is_the_sum_of_values(game):
    players, v, w = game
    both = {s: v[s] + w[s] for s in v}
    one, two = shapley(players, v), shapley(players, w)
    assert close(shapley(players, both), {p: one[p] + two[p] for p in players})


@given(st.dictionaries(st.sampled_from("abcdef"), st.floats(-1, 1), min_size=2))
def test_leave_one_out_equals_shapley_on_additive_games(weights):
    players = tuple(sorted(weights))
    v = additive(weights)
    assert close(leave_one_out(players, v), shapley(players, v))


# --- plans: what gets asked -----------------------------------------------------------


def test_every_plan_asks_both_ends_and_each_fact_left_out():
    players = tuple("abcdef")
    everyone = frozenset(players)
    must = {frozenset(), everyone} | {everyone - {p} for p in players}
    for estimator in (LeaveOneOut(), Exact(), Orders(pairs=2, seed=1), Stories((("a", "b"),))):
        assert must <= set(plan(estimator, players)), estimator


def test_leave_one_out_plan_is_n_plus_two_calls():
    assert len(plan(LeaveOneOut(), tuple("abcdef"))) == 8


def test_exact_plan_is_every_coalition_and_refuses_too_many_facts():
    assert len(plan(Exact(), tuple("abcde"))) == 32
    with pytest.raises(ValueError, match="11 facts"):
        plan(Exact(most=10), tuple("abcdefghijk"))


def test_a_reversed_order_asks_the_complements():
    for order, back in zip(*[iter(orders(Orders(pairs=4, seed=7), tuple("abcdef")))] * 2, strict=True):
        assert back == order[::-1]
        everyone = frozenset(order)
        assert set(prefixes(back)) == {everyone - s for s in prefixes(order)}


def test_orders_are_seeded():
    players = tuple("abcdef")
    assert orders(Orders(pairs=3, seed=5), players) == orders(Orders(pairs=3, seed=5), players)
    assert orders(Orders(pairs=3, seed=5), players) != orders(Orders(pairs=3, seed=6), players)


def test_a_plan_never_asks_a_coalition_twice():
    asked = plan(Orders(pairs=20, seed=3), tuple("abcd"))
    assert len(asked) == len(set(asked))


def test_sampled_orders_land_near_the_exact_values():
    players = tuple("abcdef")
    v = {s: 0.9 if {"a", "b"} & s else 0.1 for s in every(players)}
    v = {s: x + 0.05 * ("c" in s) - 0.03 * ("d" in s) for s, x in v.items()}
    got = attribute(Orders(pairs=200, seed=20261111), players, v)
    assert close(got.values, shapley(players, v), tol=0.03)


def test_sampled_orders_report_two_halves_that_average_to_the_value():
    players = tuple("abcde")
    v = twin(players, "a", "b")
    got = attribute(Orders(pairs=10, seed=1), players, v)
    first, second = got.halves
    assert close(got.values, {p: (first[p] + second[p]) / 2 for p in players})


def test_an_odd_number_of_pairs_has_no_halves_rather_than_unequal_ones():
    players = tuple("abcde")
    v = twin(players, "a", "b")
    assert attribute(Orders(pairs=3, seed=1), players, v).halves is None
    assert attribute(Orders(pairs=1, seed=1), players, v).halves is None
    assert attribute(Orders(pairs=4, seed=1), players, v).halves is not None


def test_stories_take_a_whole_story_out_at_once():
    v = twin(ABC, "a", "b")
    got = attribute(Stories((("a", "b"),)), ABC, v)
    assert close(got.values, {"a+b": 0.8, "c": 0.0})
    assert close(got.loo, {"a": 0.0, "b": 0.0, "c": 0.0})


# --- every step, not only the totals --------------------------------------------------


def test_steps_show_a_dip_that_the_totals_hide():
    # d is irrelevant except once: joining {a, b} it takes the answer down by 0.2.
    v = additive({"a": 0.1, "b": 0.1, "c": 0.1, "d": 0.0})
    v = {s: x - 0.2 * (s == frozenset("abd")) for s, x in v.items()}
    every_step = steps("d", tuple("abcd"), v)
    assert len(every_step) == 8
    assert min(every_step.values()) == pytest.approx(-0.2)
    assert abs(shapley(tuple("abcd"), v)["d"]) < 0.05
    assert abs(leave_one_out(tuple("abcd"), v)["d"]) < 0.05


@settings(max_examples=25)
@given(games(most=4))
def test_attribution_carries_both_ends_and_leave_one_out(game):
    players, v = game
    got = attribute(Exact(), players, v)
    assert got.none == v[frozenset()]
    assert got.full == v[frozenset(players)]
    assert close(got.loo, leave_one_out(players, v))
