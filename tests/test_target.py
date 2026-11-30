"""A target turns a judge's typed answers into the one number that gets explained."""

import math

import pytest
from zoo import every

from movedby.answers import ChoiceAnswer, NoulAnswer, Refusal, ScoreAnswer
from movedby.estimators import Exact, attribute
from movedby.result import Err, Ok
from movedby.target import Choice, Expected, Gap, Loss, P, Policy, named, value

ANSWERS = {
    "against": NoulAnswer(0.8),
    "hold": ChoiceAnswer({"1d": 0.2, "1w": 0.5, "1m": 0.3}, choice="1w", confidence=0.6),
    "overclaim": ScoreAnswer({"0": 0.1, "1": 0.3, "2": 0.6}, score=1.5, confidence=0.9),
    "refused": Refusal(),
}


def ok(result):
    match result:
        case Ok(v):
            return v
        case Err(e):
            raise AssertionError(e)


def err(result):
    assert isinstance(result, Err), result
    return result.error


# --- reading one answer ---------------------------------------------------------------


def test_p_is_the_probability_of_yes():
    assert ok(value(P("against"), ANSWERS)) == 0.8


def test_choice_is_the_probability_of_one_option():
    assert ok(value(Choice("hold", "1m"), ANSWERS)) == 0.3


def test_expected_is_the_mean_level_from_the_probabilities():
    assert math.isclose(ok(value(Expected("overclaim"), ANSWERS)), 0.3 + 2 * 0.6)


def test_expected_falls_back_to_the_score_when_no_probabilities_came():
    answers = {"overclaim": ScoreAnswer({}, score=1.74, confidence=0.5)}
    assert ok(value(Expected("overclaim"), answers)) == 1.74


# --- what is not a number is an Err, never a guess -----------------------------------


def test_a_missing_question_is_an_err_naming_it():
    assert "'nope'" in err(value(P("nope"), ANSWERS))


def test_a_refused_question_is_an_err():
    assert "refused" in err(value(P("refused"), ANSWERS))


def test_a_target_on_the_wrong_kind_of_answer_is_an_err():
    assert "choice" in err(value(P("hold"), ANSWERS))
    assert "yes/no" in err(value(Expected("against"), ANSWERS))


def test_an_unknown_option_is_an_err_listing_the_options():
    problem = err(value(Choice("hold", "1y"), ANSWERS))
    assert "'1y'" in problem
    assert "1d" in problem
    assert "1m" in problem


def test_a_score_with_nothing_in_it_is_an_err():
    assert "no level" in err(value(Expected("s"), {"s": ScoreAnswer({}, score=None)}))


# --- targets on targets ---------------------------------------------------------------


def test_gap_is_the_distance_to_a_reference():
    assert math.isclose(ok(value(Gap(P("against"), reference=0.5), ANSWERS)), 0.3)
    assert math.isclose(ok(value(Gap(P("against"), reference=0.95), ANSWERS)), 0.15)


def test_gap_passes_an_err_through():
    assert "'nope'" in err(value(Gap(P("nope"), reference=0.5), ANSWERS))


def test_loss_brier_and_log_against_the_outcome():
    assert math.isclose(ok(value(Loss(P("against"), outcome=1), ANSWERS)), 0.04)
    assert math.isclose(ok(value(Loss(P("against"), outcome=0), ANSWERS)), 0.64)
    assert math.isclose(ok(value(Loss(P("against"), outcome=1, rule="log"), ANSWERS)), -math.log(0.8))


def test_log_loss_is_finite_at_a_certain_wrong_answer():
    answers = {"q": NoulAnswer(1.0)}
    assert math.isfinite(ok(value(Loss(P("q"), outcome=0, rule="log"), answers)))


def test_an_unknown_loss_rule_is_refused_when_the_target_is_made():
    with pytest.raises(ValueError, match="'hinge'"):
        Loss(P("q"), outcome=1, rule="hinge")


def test_policy_is_any_number_computed_from_the_answers():
    margin = Policy(lambda a: a["against"].p - 0.6, name="against over the veto line")
    assert math.isclose(ok(value(margin, ANSWERS)), 0.2)
    assert margin.name == "against over the veto line"


# --- a target has a plain name for reports and charts ---------------------------------


@pytest.mark.parametrize(("target", "name"), [
    (P("against"), "p(against)"),
    (Choice("hold", "1d"), "p(hold = 1d)"),
    (Expected("overclaim"), "expected overclaim"),
    (Gap(P("yes"), reference=0.5), "|p(yes) - 0.50|"),
    (Loss(P("yes"), outcome=1), "brier loss of p(yes) against 1"),
    (Policy(lambda a: 0.0, name="veto margin"), "veto margin"),
])
def test_every_target_has_a_plain_name(target, name):
    assert named(target) == name


# --- a target makes a game the estimators can read ------------------------------------


def games(start, crowd=0.5):
    """a pushes the judge up by 0.3, b down by 0.1, from `start`: the level and the gap to `crowd`."""
    players = ("a", "b")

    def answers(s):
        return {"yes": NoulAnswer(start + 0.3 * ("a" in s) - 0.1 * ("b" in s))}

    level = {s: ok(value(P("yes"), answers(s))) for s in every(players)}
    gap = {s: ok(value(Gap(P("yes"), reference=crowd), answers(s))) for s in every(players)}
    return players, attribute(Exact(), players, level), attribute(Exact(), players, gap), gap


def test_gap_explains_the_distance_from_the_crowd_not_the_level():
    # The judge stays above the crowd in every coalition: b only ever pulls it back toward it.
    players, on_level, on_gap, gap = games(start=0.6)
    assert math.isclose(on_level.values["b"], -0.1)
    assert math.isclose(on_gap.values["a"], 0.3)
    assert math.isclose(on_gap.values["b"], -0.1)
    assert math.isclose(sum(on_gap.values.values()), gap[frozenset(players)] - gap[frozenset()])


def test_a_fact_that_carries_the_judge_across_the_crowd_is_credited_both_ways():
    # From 0.5, b alone takes the judge to 0.4 (away from the crowd); after a it pulls it back
    # toward it. Its gap value averages the two to zero, while its level value stays -0.1.
    _, on_level, on_gap, _ = games(start=0.5)
    assert math.isclose(on_level.values["b"], -0.1)
    assert math.isclose(on_gap.values["b"], 0.0, abs_tol=1e-12)
