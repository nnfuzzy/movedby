"""`movedby compare`: one state and one question put to several judges, side by side.

Sockets are disabled. The shipped ledgers answer for Jev, Decisions and Kairos; a sealed
judge fails the test when it is sent a request. Nothing here names a fact: that is the
desk's work.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from desk_cases import TUTORIAL, Sealed, tutorial

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.cli import main
from movedby.controls import planted
from movedby.estimators import Exact, LeaveOneOut
from movedby.judges import Decisions, Function, Kairos, Price, TypeSafe
from movedby.ledger import load
from movedby.play import Row, cannot, compare, table
from movedby.run import REPEATS, Budget, Explanation, Quote, explain
from movedby.target import P

HEADS = ["a rises", "b falls", "c flat", "d noise"]
WEIGHT = {"a rises": 0.3, "b falls": -0.1, "c flat": 0.0, "d noise": 0.02}
QUESTION = {"yes": {"type": "noul", "instructions": "?"}}
CASE = Case({"headlines": HEADS}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(4)), QUESTION)
ONCE, FLOORS = 1, 1 + (REPEATS - 1) + 5
LOO = 2 + 4 + (REPEATS - 1) + 5  # both ends, each fact left out, the repeats, five other orders


class Counted:
    """An additive rule that counts how often it is asked."""

    def __init__(self, name: str = "rule"):
        self.lock, self.count = threading.Lock(), 0
        self.judge = Function(self.answer, name=name, version="1")

    def answer(self, state, questions):
        with self.lock:
            self.count += 1
        return {"yes": NoulAnswer(0.4 + sum(WEIGHT[h] for h in state["headlines"]))}


def one(rows) -> Row:
    (row,) = rows
    return row


# --- the calls are the plan's own -------------------------------------------------------------------


def test_asking_once_is_one_call_and_a_later_plan_does_not_pay_for_it_again(tmp_path):
    rule, ledger = Counted(), tmp_path / "l.jsonl"
    before = explain(rule.judge, CASE, P("yes"), LeaveOneOut(), ledger=ledger, line=0.05).value
    assert isinstance(before, Quote) and before.calls == LOO

    row = one(compare([rule.judge], CASE, P("yes"), ledger=ledger, pay=True))
    assert rule.count == ONCE and len(load(ledger).value) == ONCE
    assert row.answer == pytest.approx(0.62) and row.repeats == (row.answer,) and row.orders == ()

    after = explain(rule.judge, CASE, P("yes"), LeaveOneOut(), ledger=ledger, line=0.05).value
    assert after.calls == LOO - ONCE and after.cached == ONCE


def test_the_floors_are_nine_more_calls_and_the_plan_then_pays_for_none_of_them(tmp_path):
    rule, ledger = Counted(), tmp_path / "l.jsonl"
    compare([rule.judge], CASE, P("yes"), ledger=ledger, pay=True)
    quoted = one(compare([rule.judge], CASE, P("yes"), ledger=ledger, floors=True))
    assert (quoted.quote.calls, quoted.quote.cached) == (FLOORS - ONCE, ONCE)
    assert rule.count == ONCE  # a quote asks nothing

    row = one(compare([rule.judge], CASE, P("yes"), ledger=ledger, floors=True, pay=True))
    assert rule.count == FLOORS
    assert len(row.repeats) == REPEATS and len(row.orders) == 5
    assert row.spread == 0.0 and row.order_floor == 0.0  # the rule ignores order and never wobbles

    plan = explain(rule.judge, CASE, P("yes"), LeaveOneOut(), ledger=ledger, line=0.05).value
    assert plan.calls == LOO - FLOORS
    whole = explain(rule.judge, CASE, P("yes"), LeaveOneOut(), ledger=ledger, line=0.05, pay=True).value
    assert isinstance(whole, Explanation)
    assert (whole.floors.repeats, whole.floors.shuffles) == (row.repeats, row.orders)
    assert one(compare([rule.judge], CASE, P("yes"), ledger=ledger, floors=True)).quote.calls == 0


def test_without_pay_nothing_is_asked_and_the_row_is_the_quote(tmp_path):
    rule = Counted()
    row = one(compare([rule.judge], CASE, P("yes"), ledger=tmp_path / "l.jsonl", floors=True))
    assert rule.count == 0 and not (tmp_path / "l.jsonl").exists()
    assert row.quote.calls == FLOORS and row.answer is None and row.repeats == () and row.problem is None


def test_a_ledger_that_holds_only_the_first_answer_shows_it_and_quotes_the_rest(tmp_path):
    rule, ledger = Counted(), tmp_path / "l.jsonl"
    compare([rule.judge], CASE, P("yes"), ledger=ledger, pay=True)
    row = one(compare([rule.judge], CASE, P("yes"), ledger=ledger, floors=True))
    assert row.answer == pytest.approx(0.62) and row.quote.calls == FLOORS - ONCE
    assert row.order_floor is None  # no other order is in yet: there is no floor to state


# --- the table is the library's (the shipped gold ledger, no call) ------------------------------------


@pytest.fixture
def gold(tmp_path, monkeypatch):
    module = tutorial("gold")
    copy = tmp_path / module.LEDGER.name
    shutil.copy(module.LEDGER, copy)
    monkeypatch.setattr(module, "LEDGER", copy)
    return module


def test_on_the_gold_case_three_judges_show_what_the_tutorial_reads_and_none_is_asked(gold):
    judges = [Sealed(TypeSafe()), Sealed(Decisions()), Sealed(Kairos())]
    rows = compare(judges, gold.case(), gold.TARGET, ledger=gold.LEDGER, floors=True)
    assert [r.judge for r in rows] == ["jev", "decisions", "kairos"]
    assert all(j.asked == [] for j in judges)
    paid = gold.RECORD["paid"]
    for row, judge in zip(rows, judges, strict=True):
        ex = gold.run(judge, "live").value
        assert isinstance(ex, Explanation)
        assert row.quote.calls == 0 and row.problem is None and row.refusal is None
        assert row.answer == ex.attribution.full
        assert round(row.answer, 2) == paid[row.judge]["rise"]["ends"][1]
        assert (row.repeats, row.orders) == (ex.floors.repeats, ex.floors.shuffles)
        assert row.order_floor == ex.floors.order_floor and row.spread == ex.floors.repeat_spread
        assert row.served == ex.models == (paid["models"][row.judge],)


def test_the_table_prints_one_row_a_judge_with_its_answer_and_its_floors(gold):
    rows = compare([Sealed(TypeSafe()), Sealed(Decisions()), Sealed(Kairos())], gold.case(), gold.TARGET,
                   ledger=gold.LEDGER, floors=True)
    out = table(rows, gold.TARGET)
    lines = out.splitlines()
    assert "p(direction = rise)" in lines[0]
    assert [line.split()[0] for line in lines[2:5]] == ["jev", "decisions", "kairos"]
    assert "jev-1.14.0" in lines[2] and "0.25" in lines[2] and "0.10" in lines[2]  # the answer, the order floor
    assert "gpt-6-luna" in lines[3] and "0.00" in lines[3]
    assert "0.27" in lines[4] and "0.02" in lines[4]
    assert "names no fact" in out  # the table says what it does not do


# --- a planted case, as the control reads it ----------------------------------------------------------


def test_on_a_planted_case_the_answer_is_the_controls_answer_to_every_headline(tmp_path):
    case = planted()["single"].case

    def rule(state, questions):
        return {"yes": NoulAnswer(0.9 if any("approves" in e["title"] for e in state["evidence"]) else 0.3)}

    judge, ledger = Function(rule, name="rule", version="1"), tmp_path / "l.jsonl"
    control = explain(judge, case, P("yes"), Exact(), ledger=ledger, line=0.05, pay=True, repeats=1, shuffles=0).value
    row = one(compare([judge], case, P("yes"), ledger=ledger, floors=True, repeats=1, shuffles=0))
    assert row.quote.calls == 0  # the control's ledger answers it
    assert row.answer == control.game[frozenset(case.players)] == 0.9


# --- a judge that cannot take the question is refused before any call ---------------------------------


def options(n: int) -> dict:
    return {"pick": {"type": "choice", "instructions": "?", "criteria": {f"o{i}": f"option {i}" for i in range(n)}}}


def levels(n: int) -> dict:
    return {"grade": {"type": "score", "instructions": "?", "criteria": [f"level {i}" for i in range(n)]}}


@pytest.mark.parametrize(("judge", "questions", "words"), [
    (Kairos(), {f"q{i}": QUESTION["yes"] for i in range(9)}, "at most 8 questions"),
    (Kairos(), options(27), "2 to 26 options"),
    (Kairos(), options(1), "2 to 26 options"),
    (Decisions(), levels(11), "2 to 10 levels"),
    (Decisions(), levels(1), "2 to 10 levels"),
    (TypeSafe(), options(256), "1 to 255 options"),
    (TypeSafe(), levels(11), "1 to 10 levels"),
], ids=["kairos-9-questions", "kairos-27-options", "kairos-1-option", "decisions-11-levels", "decisions-1-level",
        "jev-256-options", "jev-11-levels"])
def test_a_refusal_names_the_judge_and_the_rule(judge, questions, words):
    said = cannot(judge, questions)
    assert said is not None and words in said and said.lower().startswith(judge.name)


@pytest.mark.parametrize("judge", [TypeSafe(), Decisions(), Kairos()], ids=["jev", "decisions", "kairos"])
def test_a_question_within_every_judges_limits_is_not_refused(judge):
    assert cannot(judge, QUESTION) is None
    assert cannot(judge, options(3)) is None and cannot(judge, levels(4)) is None
    assert cannot(Function(lambda s, q: {}, name="mine"), options(300)) is None  # a function has no stated limit


def test_a_refused_judge_is_not_asked_and_the_others_still_answer(tmp_path):
    many = {f"q{i}": QUESTION["yes"] for i in range(9)}
    case = replace(CASE, questions=many)
    sealed = Sealed(Kairos())

    def nine(state, questions):
        return {name: NoulAnswer(0.5) for name in questions}

    rule = Function(nine, name="rule", version="1")
    kairos, other = compare([sealed, rule], case, P("q0"), ledger=tmp_path / "l.jsonl", pay=True,
                            budget=Budget(usd=1.0))
    assert sealed.asked == [] and "at most 8 questions" in kairos.refusal
    assert kairos.answer is None and kairos.quote.calls == 0
    assert other.refusal is None and other.answer == 0.5


# --- paying: an unpriced judge, a missing key -------------------------------------------------------------


def test_a_judge_without_a_price_is_capped_at_the_calls_it_was_quoted(tmp_path):
    rule = Counted()
    unpriced = replace(rule.judge, price=Price())
    row = one(compare([unpriced], CASE, P("yes"), ledger=tmp_path / "l.jsonl", floors=True, pay=True))
    assert row.problem is None and rule.count == FLOORS
    assert row.quote.upper_usd is None  # and the row never invents a dollar figure


def test_a_judge_without_its_key_says_so_writes_no_row_and_the_next_judge_is_still_asked(tmp_path, monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    rule, ledger = Counted(), tmp_path / "l.jsonl"
    jev, other = compare([TypeSafe(), rule.judge], CASE, P("yes"), ledger=ledger, pay=True)
    assert "no access to the judge" in jev.problem and jev.answer is None
    assert other.answer == pytest.approx(0.62)
    assert [r["judge"] for r in load(ledger).value] == ["rule"]


def test_a_budget_that_does_not_allow_the_quote_is_that_judges_problem_and_nothing_is_asked(tmp_path):
    rule = Counted()
    row = one(compare([rule.judge], CASE, P("yes"), ledger=tmp_path / "l.jsonl", floors=True, pay=True,
                      budget=Budget(usd=1.0, calls=3)))
    assert "over the budget" in row.problem and rule.count == 0


# --- the command ----------------------------------------------------------------------------------------


@pytest.fixture
def nvidia(tmp_path):
    for name in ("nvidia-jev.json", "nvidia.ledger.jsonl"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
    return tmp_path / "nvidia-jev.json"


def test_movedby_compare_reads_the_shipped_nvidia_ledger_and_asks_nothing(nvidia, capsys):
    before = (nvidia.parent / "nvidia.ledger.jsonl").read_bytes()
    assert main(["compare", str(nvidia), "--judges", "jev,decisions", "--floors"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert "p(direction = fall)" in lines[0]
    assert lines[2].split()[0] == "jev" and "0.60" in lines[2]  # the tutorial's 0.06 -> 0.60
    assert lines[3].split()[0] == "decisions"
    assert out.count("0 new calls") == 2 and "nothing was asked" not in out
    assert (nvidia.parent / "nvidia.ledger.jsonl").read_bytes() == before


def test_movedby_compare_without_pay_prints_each_judges_quote_and_says_nothing_was_asked(nvidia, capsys):
    (nvidia.parent / "nvidia.ledger.jsonl").unlink()
    assert main(["compare", str(nvidia)]) == 0
    out = capsys.readouterr().out
    assert [line.split()[0] for line in out.splitlines()[2:5]] == ["jev", "kairos", "decisions"]
    assert out.count("1 new call") == 3
    assert "price unknown" in out  # Kairos
    assert out.rstrip().endswith("nothing was asked: add --pay to ask")
    assert not (nvidia.parent / "nvidia.ledger.jsonl").exists()


def test_movedby_compare_as_json_is_one_object_a_judge(nvidia, capsys):
    assert main(["compare", str(nvidia), "--judges", "jev,decisions", "--floors", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [r["judge"] for r in rows] == ["jev", "decisions"]
    assert rows[0]["answer"] == pytest.approx(0.60, abs=0.005) and len(rows[0]["repeats"]) == 3
    assert rows[0]["quote"] == {"calls": 0, "cached": 1 + 2 + 5, "skipped_failed": 0, "upper_usd": 0.0}


def test_movedby_compare_refuses_a_judge_it_does_not_know(nvidia, capsys):
    assert main(["compare", str(nvidia), "--judges", "jev,oracle"]) == 2
    assert "jev, kairos, decisions" in capsys.readouterr().err


def test_movedby_compare_on_a_bad_case_file_says_the_problems(tmp_path, capsys):
    path = tmp_path / "case.json"
    path.write_text("{}")
    assert main(["compare", str(path)]) == 1
    assert "the case has problems" in capsys.readouterr().err


# --- the core stays the core ------------------------------------------------------------------------------

PROBE = """
import sys
from movedby.cli import main
import movedby.play, movedby.play.model
code = main(["compare", sys.argv[1], "--judges", "jev"])
loaded = sorted({m.split(".")[0] for m in sys.modules} & {"matplotlib", "PySide6", "shiboken6"})
print(loaded)
sys.exit(1 if loaded or code else 0)
"""


def test_compare_and_the_play_model_load_neither_qt_nor_matplotlib(nvidia):
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).parent)}
    done = subprocess.run([sys.executable, "-c", PROBE, str(nvidia)], env=env, capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "[]" in done.stdout



# --- the gold case as a file: three judges from the shipped ledger, no key ----------------------------------


def test_the_shipped_gold_case_file_is_the_tutorials_case():
    assert json.loads((TUTORIAL / "gold-jev.json").read_text()) == tutorial("gold").case_file("jev")


def test_movedby_compare_on_the_gold_file_shows_three_judges_and_asks_nothing(tmp_path, capsys):
    for name in ("gold-jev.json", "gold.ledger.jsonl"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
    before = (tmp_path / "gold.ledger.jsonl").read_bytes()
    assert main(["compare", str(tmp_path / "gold-jev.json"), "--floors"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "p(direction = rise)" in lines[0]
    said = {line.split()[0]: line for line in lines[2:5]}
    assert list(said) == ["jev", "kairos", "decisions"]
    assert "0.25" in said["jev"] and "0.27" in said["kairos"] and "0.00" in said["decisions"]
    assert all(line.rstrip().endswith("0 new calls, 10 cached") for line in said.values())  # and no price is invented
    assert (tmp_path / "gold.ledger.jsonl").read_bytes() == before
