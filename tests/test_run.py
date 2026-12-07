"""The run: asks, a quote before paying, the gate, the calls as rows, and the explanation."""

import json
import threading

import pytest
from zoo import every

from movedby.answers import NoulAnswer, Refusal
from movedby.case import Case, Delete, Fact
from movedby.estimators import Exact, LeaveOneOut, Orders, shapley
from movedby.judges import Function, Served
from movedby.judges.base import Price
from movedby.render import render
from movedby.result import Err, Ok
from movedby.run import (
    REPEATS,
    Ask,
    Budget,
    Explanation,
    Incomplete,
    OverBudget,
    Quote,
    Unpriced,
    Unreadable,
    asks,
    explain,
)
from movedby.target import P

STATE = {"headlines": ["a rises", "b falls", "c flat", "d noise"]}
FACTS = tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(4))
CASE = Case(STATE, FACTS, {"yes": {"type": "noul", "instructions": "?"}})
WEIGHT = {"a rises": 0.3, "b falls": -0.1, "c flat": 0.0, "d noise": 0.02}
PLAN = 16 + (REPEATS - 1) + 5  # every coalition, the further repeats of the full state, five shuffles


def scorer(calls=None, fail_on=None):
    """An additive judge on the headlines; records every call; can fail on one headline set."""
    lock = threading.Lock()

    def fn(state, questions):
        heads = tuple(state["headlines"])
        with lock:
            if calls is not None:
                calls.append(heads)
        if fail_on is not None and set(heads) == set(fail_on):
            raise RuntimeError("provider down")
        return {"yes": NoulAnswer(0.4 + sum(WEIGHT[h] for h in heads))}

    return Function(fn, name="additive", version="1")  # a version: the same judge across instances


def ok(result):
    match result:
        case Ok(v):
            return v
        case Err(e):
            raise AssertionError(e)


def err(result):
    assert isinstance(result, Err), result
    return result.error


def run(judge, tmp_path, pay=True, **kw):
    kw.setdefault("line", 0.05)
    estimator = kw.pop("estimator", Exact())
    return explain(judge, CASE, P("yes"), estimator, ledger=tmp_path / "l.jsonl", pay=pay, **kw)


# --- asks --------------------------------------------------------------------------------


def test_asks_are_the_plan_plus_the_repeats_and_the_shuffles_of_the_full_state():
    got = asks(CASE, LeaveOneOut(), repeats=3, shuffles=5)
    everyone = frozenset(CASE.players)
    assert sum(1 for a in got if a.shuffle is None and a.repeat == 0) == 6  # n + 2
    assert [a for a in got if a.repeat > 0] == [Ask(everyone, None, 1), Ask(everyone, None, 2)]
    assert len([a for a in got if a.shuffle is not None]) == 5
    assert len(got) == len(set(got))


def test_shuffles_are_distinct_orders_none_of_them_the_case_order():
    # With four headlines two seeds can give the same order (seeds 1 and 3 do): such a seed is skipped.
    everyone = frozenset(CASE.players)
    orders = [tuple(render(CASE, everyone, shuffle=a.shuffle)["headlines"])
              for a in asks(CASE, LeaveOneOut(), shuffles=5) if a.shuffle is not None]
    assert len(set(orders)) == 5
    assert tuple(STATE["headlines"]) not in orders


def test_a_short_list_gets_as_many_shuffles_as_it_has_other_orders():
    two = Case({"headlines": ["x", "y"]}, FACTS[:2], CASE.questions)
    assert len([a for a in asks(two, LeaveOneOut(), shuffles=5) if a.shuffle is not None]) == 1


# --- the quote and the gate --------------------------------------------------------------


def test_without_pay_the_quote_comes_back_and_nothing_is_called(tmp_path):
    calls = []
    q = ok(run(scorer(calls), tmp_path, pay=False))
    assert isinstance(q, Quote)
    assert q.calls == PLAN
    assert q.cached == 0
    assert calls == []
    assert not (tmp_path / "l.jsonl").exists()


def test_a_quote_over_the_budget_asks_nothing(tmp_path):
    calls = []
    judge = Function(scorer(calls).fn, name="paid", price=Price(per_call=0.01))
    problem = err(run(judge, tmp_path, budget=Budget(usd=0.10)))
    assert isinstance(problem, OverBudget)
    assert problem.quote.upper_usd == pytest.approx(0.01 * PLAN)
    assert calls == []


def test_a_call_cap_is_a_budget_too(tmp_path):
    assert isinstance(err(run(scorer(), tmp_path, budget=Budget(calls=10))), OverBudget)


def test_the_requote_counts_what_the_first_calls_already_cost(tmp_path):
    # A per-token judge whose real requests are much larger than the first quote assumed: the first
    # 20 calls cost 0.006 of a 0.01 budget, the other 20 would cost 0.006 more. It must stop at 20.
    heads = [f"h{i}" for i in range(38)]
    case = Case({"headlines": heads}, tuple(Fact(h, ("headlines", i), Delete()) for i, h in enumerate(heads)),
                CASE.questions)
    calls = []

    class Wordy:
        name = "wordy"
        price = Price(per_input_token=1e-6)

        def request(self, state, questions):
            return {"url": "wordy:", "body": {"state": state}}

        def send(self, request):
            calls.append(1)
            return Ok({})

        def parse(self, body):
            return Ok(Served({"yes": NoulAnswer(0.5)}, "wordy-1", {"input_tokens": 300}))

    first = explain(Wordy(), case, P("yes"), LeaveOneOut(), ledger=tmp_path / "w.jsonl", line=0.05,
                    budget=Budget(usd=0.01), pay=False, repeats=1, shuffles=0)
    assert first.value.calls == 40
    assert first.value.upper_usd < 0.01  # the first quote passes the gate
    problem = err(explain(Wordy(), case, P("yes"), LeaveOneOut(), ledger=tmp_path / "w.jsonl", line=0.05,
                          budget=Budget(usd=0.01), pay=True, repeats=1, shuffles=0, workers=1))
    assert isinstance(problem, OverBudget)
    assert len(calls) == 20


def test_a_dollar_budget_on_an_unpriced_judge_is_refused(tmp_path):
    judge = Function(scorer().fn, name="kairos-like", price=Price())
    assert isinstance(err(run(judge, tmp_path, budget=Budget(usd=1.0))), Unpriced)


# --- the calls ----------------------------------------------------------------------------


def test_a_paid_run_explains_and_writes_one_row_per_call(tmp_path):
    calls = []
    got = ok(run(scorer(calls), tmp_path))
    assert isinstance(got, Explanation)
    v = {s: 0.4 + sum(WEIGHT[STATE["headlines"][int(p[1])]] for p in s) for s in every(CASE.players)}
    assert got.attribution.values == pytest.approx(shapley(CASE.players, v))
    assert len(calls) == PLAN
    rows = [json.loads(line) for line in (tmp_path / "l.jsonl").read_text().splitlines()]
    assert len(rows) == PLAN
    assert all(r["error"] is None and r["model"] == "additive" for r in rows)


def test_a_second_run_pays_for_nothing(tmp_path):
    calls = []
    ok(run(scorer(calls), tmp_path))
    first = len(calls)
    again = ok(run(scorer(calls), tmp_path, pay=False))
    assert isinstance(again, Explanation)
    assert again.quote.calls == 0
    assert again.quote.cached == first
    assert len(calls) == first


def test_everything_cached_explains_without_pay(tmp_path):
    ok(run(scorer(), tmp_path))
    assert isinstance(ok(run(scorer(), tmp_path, pay=False)), Explanation)


def test_a_run_stopped_half_way_asks_only_what_is_missing(tmp_path):
    ok(run(scorer(), tmp_path))
    path = tmp_path / "l.jsonl"
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[:10]) + "\n")
    calls = []
    ok(run(scorer(calls), tmp_path))
    assert len(calls) == PLAN - 10


def test_a_changed_text_under_the_same_coalition_is_asked_again(tmp_path):
    ok(run(scorer(), tmp_path))
    changed = Case({"headlines": ["a rises!", "b falls", "c flat", "d noise"]}, FACTS, CASE.questions)
    calls = []
    weights = {**WEIGHT, "a rises!": 0.3}

    def fn(state, questions):
        calls.append(1)
        return {"yes": NoulAnswer(0.4 + sum(weights[h] for h in state["headlines"]))}

    judge = Function(fn, name="additive", version="1")
    ok(explain(judge, changed, P("yes"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05, pay=True))
    # The 8 coalitions holding "a rises!", the further repeats of the full state, 5 shuffles: new.
    # The 8 coalitions without it render exactly as before: cached.
    assert len(calls) == 8 + (REPEATS - 1) + 5


def test_rows_reach_the_file_while_the_run_is_going(tmp_path):
    path = tmp_path / "l.jsonl"
    seen = []

    def fn(state, questions):
        seen.append(len(path.read_text().splitlines()) if path.exists() else 0)
        return {"yes": NoulAnswer(0.5)}

    ok(explain(Function(fn), CASE, P("yes"), LeaveOneOut(), ledger=path, line=0.05, pay=True, workers=1))
    assert seen == list(range(len(seen)))


# --- what goes wrong is an Err, and the rows stay ---------------------------------------


def test_a_failed_call_is_a_row_and_leaves_the_run_incomplete(tmp_path):
    judge = scorer(fail_on=STATE["headlines"][1:])  # the set without h0
    problem = err(run(judge, tmp_path, estimator=LeaveOneOut()))
    assert isinstance(problem, Incomplete)
    assert problem.missing == 1
    assert "provider down" in problem.errors[0]
    rows = [json.loads(line) for line in (tmp_path / "l.jsonl").read_text().splitlines()]
    assert sum(r["error"] is not None for r in rows) == 1


def test_a_failed_call_is_asked_again_only_when_told(tmp_path):
    err(run(scorer(fail_on=STATE["headlines"][1:]), tmp_path, estimator=LeaveOneOut()))
    calls = []
    assert isinstance(err(run(scorer(calls), tmp_path, estimator=LeaveOneOut())), Incomplete)
    assert calls == []
    ok(run(scorer(calls), tmp_path, estimator=LeaveOneOut(), retry_failed=True))
    assert len(calls) == 1


def test_an_answer_the_target_cannot_read_is_an_err_naming_the_coalition(tmp_path):
    def fn(state, questions):
        return {"yes": Refusal() if not state["headlines"] else NoulAnswer(0.5)}

    problem = err(explain(Function(fn), CASE, P("yes"), LeaveOneOut(), ledger=tmp_path / "l.jsonl",
                          line=0.05, pay=True))
    assert isinstance(problem, Unreadable)
    assert problem.coalition == ()
    assert "refused" in problem.reason


def test_a_bad_case_is_refused_before_anything_is_quoted(tmp_path):
    bad = Case(STATE, (Fact("x", ("nope",), Delete()),), CASE.questions)
    assert "'x'" in " ".join(err(explain(scorer(), bad, P("yes"), Exact(), ledger=tmp_path / "l.jsonl",
                                         line=0.05)).problems)


def test_a_case_with_more_questions_than_the_judge_takes_is_refused_before_any_call(tmp_path):
    from movedby.judges import Limits

    calls = []
    judge = Function(scorer(calls).fn, name="capped", version="1", limits=Limits(questions=2))
    three = Case(STATE, FACTS, {**CASE.questions, "b": {"type": "noul", "instructions": "?"},
                                "c": {"type": "noul", "instructions": "?"}})
    problems = err(explain(judge, three, P("yes"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05, pay=True)).problems
    assert problems == ("capped takes at most 2 questions in one request; this case asks 3",)
    assert calls == [] and not (tmp_path / "l.jsonl").exists()
    two = Case(STATE, FACTS, {**CASE.questions, "b": {"type": "noul", "instructions": "?"}})
    assert isinstance(ok(explain(judge, two, P("yes"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05)), Quote)


def test_a_choice_with_more_options_than_the_judge_takes_is_refused_before_any_call(tmp_path):
    from movedby.judges import Limits

    calls = []
    judge = Function(scorer(calls).fn, name="narrow", version="1", limits=Limits(options=(2, 3)))
    pick = {"type": "choice", "instructions": "?", "criteria": {f"o{i}": f"option {i}" for i in range(4)}}
    wide = Case(STATE, FACTS, {**CASE.questions, "pick": pick})
    problems = err(explain(judge, wide, P("yes"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05, pay=True)).problems
    assert problems == ("narrow takes 2 to 3 options in a choice; `pick` has 4",)
    assert calls == [] and not (tmp_path / "l.jsonl").exists()


# --- the explanation carries what it rests on --------------------------------------------


def test_the_explanation_names_its_judge_model_calls_and_floors(tmp_path):
    got = ok(run(scorer(), tmp_path, estimator=Orders(pairs=4, seed=1)))
    assert got.judge == "additive"
    assert got.models == ("additive",)
    assert got.calls == got.quote.calls
    assert got.floors.repeats == (got.attribution.full,) * REPEATS
    assert len(got.floors.shuffles) == 5


def test_a_served_answer_from_another_judge_shape_is_read_through_parse(tmp_path):
    class Fake:
        name = "fake"
        price = Price(per_call=0.0)

        def request(self, state, questions):
            return {"url": "fake:", "body": {"state": state}}

        def send(self, request):
            return Ok({"n": len(request["body"]["state"]["headlines"])})

        def parse(self, body):
            return Ok(Served({"yes": NoulAnswer(body["n"] / 10)}, "fake-1", {"input_tokens": 7}))

    got = ok(explain(Fake(), CASE, P("yes"), LeaveOneOut(), ledger=tmp_path / "l.jsonl", line=0.05, pay=True))
    assert got.attribution.full == pytest.approx(0.4)
    assert got.models == ("fake-1",)
    assert got.input_tokens == 7 * got.calls
