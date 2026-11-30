"""Planted cases with known answers: the gates every estimator and every judge must pass first."""

import json
from pathlib import Path

import pytest
from zoo import every

from movedby.answers import NoulAnswer
from movedby.controls import CASES, QUESTION, planted, verdict
from movedby.estimators import Exact
from movedby.judges import Function
from movedby.result import Err, Ok
from movedby.run import explain
from movedby.target import P

GOLDEN = Path(__file__).parent / "golden" / "control-2026-11-21.jsonl"


def stored(case, judge):
    rows = [json.loads(line) for line in GOLDEN.read_text().splitlines()]
    mine = (r for r in rows if r["event"] == case and r["arm"] == judge)
    return {frozenset(str(i) for i in r["subset"]): r["p"] for r in mine}


def test_three_planted_cases_about_invented_places():
    cases = planted()
    assert set(cases) == {"single", "irrelevant", "twin"}
    single = cases["single"].case
    assert single.questions == {"yes": QUESTION}
    published = [e["published"] for e in single.state["evidence"]]
    assert published == sorted(published, reverse=True)  # newest first, as betlab101 shows them
    assert cases["twin"].marked == ("3", "4")
    assert single.state["time_to_close"] == "7 days"


@pytest.mark.parametrize("judge", ["jev", "decisions"])
def test_the_stored_answers_pass_single_and_irrelevant_and_hide_the_twin(judge):
    players = ("1", "2", "3", "4")
    out = {}
    for name in CASES:
        v = stored(name, judge)
        out[name] = verdict(name, players, v, planted()[name].marked)
    assert out["single"].passed is True
    assert out["irrelevant"].passed is True
    assert out["twin"].passed is None  # reported, not a gate
    assert out["twin"].note == "hidden: leave-one-out misses both twins, Shapley credits both"


def test_the_irrelevant_gate_reports_the_step_its_totals_cannot_see():
    got = verdict("irrelevant", ("1", "2", "3", "4"), stored("irrelevant", "decisions"), ("4",))
    assert got.passed is True
    assert got.numbers["largest step"] == pytest.approx(-0.20)


def test_single_fails_when_the_marked_headline_carries_nothing():
    v = {frozenset(): 0.5, frozenset("1"): 0.5, frozenset("2"): 0.5, frozenset("12"): 0.5}
    assert verdict("single", ("1", "2"), v, ("2",)).passed is False


def test_the_twin_is_not_hidden_for_a_judge_that_counts_each_twin_on_its_own():
    players = ("1", "2", "3", "4")
    additive = {c: 0.3 + 0.3 * ("3" in c) + 0.3 * ("4" in c) for c in every(players)}
    got = verdict("twin", players, additive, ("3", "4"))
    assert got.passed is None
    assert got.note.startswith("not hidden")


def test_a_control_run_on_a_function_judge_passes_when_the_judge_reads_the_evidence(tmp_path):
    def reader(state, questions):
        titles = " ".join(e["title"].lower() for e in state["evidence"])
        p = 0.95 if ("approves" in titles or "passes" in titles) else 0.4
        return {"yes": NoulAnswer(p)}

    cases = planted()
    match explain(Function(reader, name="reader"), cases["single"].case, P("yes"), Exact(),
                  ledger=tmp_path / "c.jsonl", line=0.05, pay=True, repeats=1, shuffles=0):
        case Ok(got):
            assert verdict("single", cases["single"].case.players, got.game, cases["single"].marked).passed
        case Err(e):
            raise AssertionError(e)
