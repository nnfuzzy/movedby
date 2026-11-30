"""A case declares the state, the facts that may be removed and how, and the questions."""

from movedby.case import BadCase, Case, Delete, Fact, Replace, validate
from movedby.result import Err, Ok

STATE = {
    "idea": {"instrument": "TLT", "wrong_if": "TLT closes above 92"},
    "tape": "down 3 percent in 20 days",
    "headlines": ["Yields rise", "Fed holds", "Bonds slide"],
}
QUESTIONS = {"against": {"type": "noul", "instructions": "Does a headline push against?"}}


def heads(n=3):
    return tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(n))


def test_a_sound_case_is_ok_and_unchanged():
    case = Case(STATE, (*heads(), Fact("wrong_if", ("idea", "wrong_if"), Replace("not stated"))), QUESTIONS)
    match validate(case):
        case Ok(value):
            assert value is case
        case Err(problem):
            raise AssertionError(problem)


def test_every_problem_is_reported_at_once():
    facts = (
        Fact("h0", ("headlines", 0), Delete()),
        Fact("h0", ("headlines", 1), Delete()),  # a second fact with the same id
        Fact("again", ("headlines", 1), Delete()),  # a second fact on one path
        Fact("ghost", ("headlines", 7), Delete()),  # no such item
        Fact("field", ("tape",), Delete()),  # Delete is for list items
    )
    result = validate(Case(STATE, facts, {}))
    assert isinstance(result, Err)
    assert isinstance(result.error, BadCase)
    problems = " | ".join(result.error.problems)
    for part in ("two facts are called 'h0'", "('headlines', 1)", "'ghost'", "'field'", "no questions"):
        assert part in problems, part
    assert len(result.error.problems) == 5


def test_no_facts_is_a_problem():
    result = validate(Case(STATE, (), QUESTIONS))
    assert isinstance(result, Err)
    assert result.error.problems == ("no facts to remove",)


def test_stories_must_name_known_facts_once():
    case = Case(STATE, heads(), QUESTIONS, stories=(("h0", "h1"), ("h1", "nope")))
    result = validate(case)
    assert isinstance(result, Err)
    problems = " | ".join(result.error.problems)
    assert "'nope'" in problems
    assert "'h1' is in two stories" in problems


def test_a_path_through_a_missing_key_is_a_problem():
    result = validate(Case(STATE, (Fact("x", ("idea", "thesis"), Replace("")),), QUESTIONS))
    assert isinstance(result, Err)
    assert "'x'" in result.error.problems[0]


def test_a_fact_inside_another_fact_is_a_problem():
    state = {"headlines": [{"title": "Yields rise", "snippet": "Up 10 bp."}]}
    facts = (
        Fact("h0", ("headlines", 0), Delete()),
        Fact("h0.snippet", ("headlines", 0, "snippet"), Replace("")),
    )
    result = validate(Case(state, facts, QUESTIONS))
    assert isinstance(result, Err)
    assert result.error.problems == ("fact 'h0.snippet' lies inside fact 'h0'",)


def test_ok_and_err_are_frozen_values():
    assert Ok(1) == Ok(1)
    assert Err("a") != Err("b")
    assert Ok(1).is_ok
    assert Err("e").is_err
