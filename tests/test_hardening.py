"""Inputs that used to raise, or to pass unseen, each found by the review of 2026-11-29.

Every test here names one such input. The rule they keep: a damaged file, a damaged stored
answer or a strange provider answer comes back as a problem, never as an exception, and a
value is named only when it clears its line.
"""

import json
from itertools import combinations

import pytest

from movedby import Budget, Case, Delete, Fact, Function, NoulAnswer, P, Replace, validate
from movedby.answers import decode
from movedby.casefile import load
from movedby.cli import control_budget
from movedby.controls import planted, verdict
from movedby.estimators import Attribution, Exact
from movedby.judges import Kairos, Malformed, OutOfRange, Price, TypeSafe
from movedby.judges.base import score
from movedby.judges.decisions import listed
from movedby.judges.decisions import read as read_decisions
from movedby.ledger import load as load_ledger
from movedby.read import apart, reaches
from movedby.render import render
from movedby.result import Err, Ok
from movedby.run import Quote, Unpriced, asks, explain, gate

QUESTIONS = {"yes": {"type": "noul"}}
BASE = {
    "judge": {"kind": "jev"},
    "state": {"headlines": ["a", "b"]},
    "list_facts": [{"path": ["headlines"], "prefix": "h"}],
    "questions": QUESTIONS,
    "target": {"p": "yes"},
    "estimator": "exact",
    "line": 0.05,
}


def problems(tmp_path, **changes):
    path = tmp_path / "case.json"
    path.write_text(json.dumps({**BASE, **changes}))
    match load(path):
        case Err(bad):
            return " | ".join(bad.problems)
        case Ok(spec):
            raise AssertionError(f"loaded: {spec}")


# --- stored answers -----------------------------------------------------------------------


@pytest.mark.parametrize("damaged", [
    {"kind": "choice", "probabilities": {"a": "bad"}, "choice": "a", "confidence": None},
    {"kind": "choice", "probabilities": {"a": True}, "choice": "a", "confidence": None},
    {"kind": "score", "probabilities": {"0": 0.2, "1": None}, "score": 0.8, "confidence": None},
    {"kind": "score", "probabilities": {"0": 1.0}, "score": "high", "confidence": None},
    {"kind": "choice", "probabilities": {"a": 1.0}, "choice": "a", "confidence": "sure"},
    {"kind": "choice", "probabilities": {"a": 1.0}, "choice": 7, "confidence": None},
])
def test_a_stored_answer_with_a_damaged_number_is_an_err_not_a_later_crash(damaged):
    match decode({"q": damaged}):
        case Err(why):
            assert "'q'" in why
        case Ok(answers):
            raise AssertionError(f"read as {answers}")


def test_a_stored_answer_with_a_zero_probability_is_still_read():
    stored = {"q": {"kind": "choice", "probabilities": {"a": 0, "b": 1.0}, "choice": "b", "confidence": None}}
    assert isinstance(decode(stored), Ok)


# --- the case ------------------------------------------------------------------------------


def test_a_fact_without_a_path_is_a_problem_of_the_case():
    case = Case({"a": 1}, (Fact("root", (), Replace({})),), QUESTIONS)
    match validate(case):
        case Err(bad):
            assert any("'root'" in p and "path" in p for p in bad.problems)
        case Ok(_):
            raise AssertionError("a fact that the renderer cannot remove was accepted")


def test_a_story_whose_label_is_also_a_facts_name_is_a_problem():
    state = {"items": ["x", "y", "z"]}
    facts = (Fact("a", ("items", 0), Delete()), Fact("b", ("items", 1), Delete()),
             Fact("a+b", ("items", 2), Delete()))
    match validate(Case(state, facts, QUESTIONS, stories=(("a", "b"),))):
        case Err(bad):
            assert any("a+b" in p for p in bad.problems)
        case Ok(_):
            raise AssertionError("two rows would share the label a+b and one would be lost")


# --- the case file -------------------------------------------------------------------------


@pytest.mark.parametrize("field", ["facts", "list_facts"])
def test_facts_that_are_not_a_list_are_a_problem_of_the_file(tmp_path, field):
    assert field in problems(tmp_path, **{field: 1})


@pytest.mark.parametrize("path", [[[]], [{"a": 1}], [1.5], [True]])
def test_a_path_step_that_is_no_key_and_no_index_is_a_problem_of_the_file(tmp_path, path):
    found = problems(tmp_path, facts=[{"id": "f", "path": path, "replace": None}])
    assert "path" in found


def test_a_list_facts_path_with_a_strange_step_is_a_problem_of_the_file(tmp_path):
    assert "path" in problems(tmp_path, list_facts=[{"path": [[]]}])


def test_a_case_file_that_is_not_text_is_a_problem_not_a_crash(tmp_path):
    path = tmp_path / "case.json"
    path.write_bytes(b'{"state": "\xff\xfe"}')
    match load(path):
        case Err(bad):
            assert str(path) in bad.problems[0]
        case Ok(_):
            raise AssertionError("loaded")


# --- provider answers ----------------------------------------------------------------------


def test_a_score_too_large_for_a_float_is_out_of_range():
    huge = 10**400
    assert score("q", huge) == Err(OutOfRange("q", huge))
    assert score("q", 1.5) == Ok(1.5)
    assert score("q", None) == Ok(None)


@pytest.mark.parametrize("wrong", ["", {}, False, 0])
def test_decisions_probabilities_of_the_wrong_type_are_not_an_empty_list(wrong):
    assert listed({"probabilities": wrong}) is None
    answer = read_decisions("q", {"type": "score", "probabilities": wrong, "score": 0.75})
    assert isinstance(answer, Err)
    assert isinstance(answer.error, Malformed)


def test_decisions_probabilities_absent_or_empty_are_an_empty_list():
    assert listed({}) == {}
    assert listed({"probabilities": None}) == {}
    assert listed({"probabilities": []}) == {}


def test_a_decisions_probability_without_its_value_is_malformed():
    assert listed({"probabilities": [{"probability": 1}]}) is None
    assert listed({"probabilities": [{"value": "a", "probability": 1}]}) == {"a": 1}


# --- the ledger ----------------------------------------------------------------------------


def test_a_write_cut_off_inside_a_character_keeps_the_rows_before_it(tmp_path):
    path = tmp_path / "l.jsonl"
    whole = '{"key": "k1", "error": null, "note": "Zürich"}\n'.encode()
    cut = '{"key": "k2", "note": "Zü'.encode()[:-1]  # the write stopped inside the ü
    path.write_bytes(whole + cut)
    match load_ledger(path):
        case Ok(rows):
            assert [r["key"] for r in rows] == ["k1"]
        case Err(why):
            raise AssertionError(why)


def test_a_whole_row_that_is_not_text_is_an_err_naming_its_line(tmp_path):
    path = tmp_path / "l.jsonl"
    path.write_bytes(b'{"key": "k1", "error": null}\n{"key": "k2", "note": "\xff"}\n')
    match load_ledger(path):
        case Err(why):
            assert "line 2" in why
        case Ok(rows):
            raise AssertionError(rows)


# --- the reading ---------------------------------------------------------------------------


def test_reaching_a_line_allows_a_rounding_and_nothing_more():
    assert reaches(0.35 - 0.30, 0.05)  # 0.04999999999999999
    assert reaches(-0.05, 0.05)
    assert not reaches(1e-12, 5e-10)  # 500 times under the line
    assert not reaches(0.049, 0.05)
    assert not reaches(0.0, 0.0)  # nothing moved: nothing to name, whatever the line


def test_halves_that_agree_are_settled_even_on_a_line_of_zero():
    same = Attribution({"a": 0.3}, {"a": 0.3}, 0.1, 0.4, halves=({"a": 0.3}, {"a": 0.3}))
    assert not apart(same, "a", 0.0)
    opposite = Attribution({"a": 0.0}, {"a": 0.0}, 0.1, 0.1, halves=({"a": 0.2}, {"a": -0.2}))
    assert apart(opposite, "a", 0.0)
    wide = Attribution({"a": 0.3}, {"a": 0.3}, 0.1, 0.4, halves=({"a": 0.1}, {"a": 0.5}))
    assert apart(wide, "a", 0.3)


# --- the renderer --------------------------------------------------------------------------


def test_a_fact_inside_a_later_list_item_is_removed_from_that_item():
    state = {"rows": [{"items": [1, 2]}, {"items": [3, 4]}, {"items": [5, 6]}]}
    facts = (Fact("row0", ("rows", 0), Delete()), Fact("three", ("rows", 1, "items", 0), Delete()))
    case = Case(state, facts, QUESTIONS)
    assert isinstance(validate(case), Ok)
    # row 0 goes, and the 3 goes from what was row 1: not the 5 from the row that moved up
    assert render(case, frozenset()) == {"rows": [{"items": [4]}, {"items": [5, 6]}]}
    kept = render(case, frozenset({"row0"}))
    assert kept == {"rows": [{"items": [1, 2]}, {"items": [4]}, {"items": [5, 6]}]}


def test_two_rows_and_a_fact_inside_the_second_do_not_raise():
    state = {"rows": [{"items": [1]}, {"items": [3, 4]}]}
    facts = (Fact("row0", ("rows", 0), Delete()), Fact("three", ("rows", 1, "items", 0), Delete()))
    assert render(Case(state, facts, QUESTIONS), frozenset()) == {"rows": [{"items": [4]}]}


def test_a_list_whose_facts_are_replaced_is_reordered_for_the_order_floor_too():
    state = {"items": ["a", "b", "c", "d"]}
    facts = tuple(Fact(f"i{n}", ("items", n), Replace("")) for n in range(4))
    case = Case(state, facts, QUESTIONS)
    everyone = frozenset(case.players)
    orders = {tuple(render(case, everyone, shuffle=seed)["items"]) for seed in range(1, 9)}
    assert len(orders) > 1
    assert all(sorted(order) == ["a", "b", "c", "d"] for order in orders)
    shuffled = [a for a in asks(case, Exact(), repeats=1, shuffles=3) if a.shuffle is not None]
    assert len(shuffled) == 3


def test_a_case_with_no_fact_in_a_list_plans_no_shuffle():
    case = Case({"a": 1, "b": 2}, (Fact("a", ("a",), Replace(0)), Fact("b", ("b",), Replace(0))), QUESTIONS)
    assert [a for a in asks(case, Exact(), repeats=1, shuffles=5) if a.shuffle is not None] == []


# --- money ---------------------------------------------------------------------------------


def test_a_paid_run_on_a_judge_without_a_price_needs_a_call_cap():
    unpriced, priced = Kairos(), TypeSafe()
    wanted = Quote(calls=40, cached=0, skipped_failed=0, upper_usd=None)
    assert gate(wanted, Budget(usd=None, calls=None), unpriced) == Err(Unpriced("kairos"))
    assert gate(wanted, Budget(usd=1.0, calls=None), unpriced) == Err(Unpriced("kairos"))
    assert gate(wanted, Budget(usd=None, calls=40), unpriced) == Ok(wanted)
    # nothing left to ask costs nothing, cap or no cap
    cached = Quote(calls=0, cached=40, skipped_failed=0, upper_usd=None)
    assert gate(cached, Budget(usd=None, calls=None), unpriced) == Ok(cached)
    # a priced judge may still be run without either limit, on the caller's word
    costed = Quote(calls=40, cached=0, skipped_failed=0, upper_usd=0.005)
    assert gate(costed, Budget(usd=None, calls=None), priced) == Ok(costed)


def test_the_controls_run_under_a_call_cap_on_a_judge_without_a_price(tmp_path):
    assert control_budget(Kairos()) == Budget(usd=None, calls=16)
    assert control_budget(TypeSafe()).usd == 0.05

    def yes(state, questions):
        return {"yes": NoulAnswer(0.5)}

    unpriced = Function(yes, name="free", price=Price(), version="1")
    single = planted()["single"].case
    result = explain(unpriced, single, P("yes"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05,
                     budget=control_budget(unpriced), pay=True, repeats=1, shuffles=0)
    assert isinstance(result, Ok), result


# --- the planted twin ----------------------------------------------------------------------


def test_twins_that_move_nothing_are_not_said_to_count_on_their_own():
    twin = planted()["twin"]
    players = twin.case.players
    flat = {frozenset(c): 0.5 for n in range(len(players) + 1) for c in combinations(players, n)}
    got = verdict("twin", players, flat, twin.marked)
    assert "on its own" not in got.note
    assert "neither" in got.note
