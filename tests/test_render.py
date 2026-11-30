"""One renderer builds every state; the canonical request body is the cache key."""

import copy

import pytest

from movedby.case import Case, Delete, Fact, Replace
from movedby.render import key, render

STATE = {
    "idea": {"instrument": "TLT", "wrong_if": "TLT closes above 92"},
    "headlines": [
        {"title": "Yields rise", "snippet": ""},
        {"title": "Fed holds", "snippet": "No change."},
        {"title": "Bonds slide", "snippet": ""},
    ],
}
FACTS = (
    Fact("h0", ("headlines", 0), Delete()),
    Fact("h1", ("headlines", 1), Delete()),
    Fact("h2", ("headlines", 2), Delete()),
    Fact("wrong_if", ("idea", "wrong_if"), Replace("not stated")),
)
CASE = Case(STATE, FACTS, {"against": {"type": "noul"}})
ALL = frozenset(CASE.players)


def titles(state):
    return [h["title"] for h in state["headlines"]]


def test_keeping_every_fact_gives_the_state_and_leaves_the_case_alone():
    before = copy.deepcopy(STATE)
    out = render(CASE, ALL)
    assert out == STATE
    assert out is not STATE
    out["headlines"].clear()
    assert before == STATE


def test_keeping_none_deletes_every_item_and_replaces_every_field():
    out = render(CASE, frozenset())
    assert out["headlines"] == []
    assert out["idea"] == {"instrument": "TLT", "wrong_if": "not stated"}


def test_a_deletion_keeps_the_order_of_the_rest():
    assert titles(render(CASE, ALL - {"h1"})) == ["Yields rise", "Bonds slide"]
    assert titles(render(CASE, frozenset({"h1"}))) == ["Fed holds"]


def test_an_empty_string_stays_an_empty_string():
    out = render(CASE, ALL - {"h1"})
    assert out["headlines"][0]["snippet"] == ""
    assert out["headlines"][0]["snippet"] is not None


def test_keeping_an_unknown_fact_is_a_mistake():
    with pytest.raises(ValueError, match="'h9'"):
        render(CASE, frozenset({"h9"}))


def test_the_key_is_the_canonical_body():
    body = {"model": "jev-1.14.0", "state": STATE, "questions": {"q": 1}}
    shuffled = {"questions": {"q": 1}, "state": STATE, "model": "jev-1.14.0"}
    assert key(body) == key(shuffled)
    assert len(key(body)) == 64


def test_a_changed_text_under_the_same_subset_is_a_new_key():
    other = copy.deepcopy(STATE)
    other["headlines"][1]["snippet"] = "No change, said the chair."
    body = {"state": render(CASE, ALL)}
    changed = {"state": render(Case(other, FACTS, CASE.questions), ALL)}
    assert key(body) != key(changed)


def test_empty_string_and_null_are_different_requests():
    assert key({"snippet": ""}) != key({"snippet": None})


def test_a_shuffle_keeps_the_same_facts_in_another_order():
    big = {"headlines": [f"h{i}" for i in range(8)]}
    facts = tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(8))
    case = Case(big, facts, {"q": 1})
    keep = frozenset(f"h{i}" for i in range(6))
    plain = render(case, keep)
    shuffled = render(case, keep, shuffle=3)
    assert sorted(shuffled["headlines"]) == sorted(plain["headlines"])
    assert shuffled["headlines"] != plain["headlines"]
    assert render(case, keep, shuffle=3) == shuffled
    assert key({"state": shuffled}) != key({"state": plain})


def test_no_shuffle_is_the_case_order():
    assert render(CASE, ALL, shuffle=None) == render(CASE, ALL)


def test_a_deliberate_repeat_is_a_new_key():
    body = {"state": STATE}
    assert key(body, repeat=0) == key(body)
    assert key(body, repeat=1) != key(body)
