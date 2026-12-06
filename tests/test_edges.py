"""Branches and boundaries a mutation run on 2026-11-28 found untested: each mutation named here survived."""

import json

import httpx
import pytest

from movedby.answers import NoulAnswer, Refusal
from movedby.case import Case, Delete, Fact
from movedby.casefile import load
from movedby.cli import CONTROL_BUDGET, control, main
from movedby.estimators import Attribution
from movedby.floor import Floors
from movedby.judges import Decisions, Function, Malformed, OutOfRange, TypeSafe
from movedby.judges.base import numbers, probability
from movedby.read import read
from movedby.render import canonical, render
from movedby.report import money, problem_text, quote_text
from movedby.result import Err, Ok
from movedby.run import REPEATS, Budget, Incomplete, NoAccess, Quote

# --- read.py ---------------------------------------------------------------------------------


def attribution(values, none, full, loo=None, halves=None):
    return Attribution(values, loo or values, none, full, halves)


def test_a_fact_that_only_holds_back_is_moved():
    got = read(attribution({"a": -0.3}, 0.8, 0.5), Floors((0.5, 0.5), ()), 0.05)
    assert got.holds_back == (("a", -0.3),)
    assert got.word == "moved"


def test_a_value_exactly_at_the_line_is_named_on_either_side():
    got = read(attribution({"a": 0.05, "b": -0.05, "c": 0.049}, 0.3, 0.35), Floors((0.35,), ()), 0.05)
    assert got.carries == (("a", 0.05),)
    assert got.holds_back == (("b", -0.05),)


def test_one_end_at_the_edge_is_not_saturated():
    def word(none, full):
        return read(attribution({"a": 0.01}, none, full), Floors((full,), ()), 0.05, scale=(0, 1)).word

    assert word(0.99, 0.60) == "hidden"
    assert word(0.40, 0.01) == "hidden"
    assert word(0.01, 0.02) == "saturated"


def test_flat_looks_at_the_noise_line_not_only_the_stated_one():
    noisy = Floors((0.50, 0.40, 0.60), ())  # a wide repeat spread: a move of 0.1 is nothing
    assert read(attribution({"a": 0.02}, 0.40, 0.50), noisy, 0.05).word == "flat"


def test_a_move_equal_to_the_order_floor_is_below_it():
    floor = Floors((0.5,), (0.8,))  # an order floor of 0.3
    assert read(attribution({"a": 0.1}, 0.2, 0.5), floor, 0.05).word == "below the order floor"


def test_a_fact_leave_one_out_also_sees_is_not_hidden_from_it():
    seen_by_both = attribution({"a": 0.4, "b": 0.01}, 0.1, 0.5, loo={"a": 0.38, "b": 0.0})
    got = read(seen_by_both, Floors((0.5,), ()), 0.05)
    assert got.hidden_from_loo == ()


def test_a_tie_with_the_line_is_not_decided_by_float_rounding():
    # 0.35 - 0.30 is 0.04999999999999999 in floats: a value meant to sit on the line must still reach it,
    # and a leave-one-out effect that sits on it too is seen, so the fact is not "hidden".
    on_the_line = 0.35 - 0.30
    got = read(attribution({"a": 0.05, "b": 0.2}, 0.1, 0.35, loo={"a": on_the_line, "b": 0.2}),
               Floors((0.35,), ()), 0.05)
    assert on_the_line < 0.05
    assert [k for k, _ in got.carries] == ["b", "a"]
    assert got.hidden_from_loo == ()
    assert read(attribution({"a": on_the_line}, 0.3, 0.35), Floors((0.35,), ()), 0.05).carries != ()


def test_the_order_floor_counts_shuffles_below_the_full_answer_too():
    assert Floors((0.5,), (0.2,)).order_floor == pytest.approx(0.3)


# --- the parsers: small guards -----------------------------------------------------------------


@pytest.mark.parametrize("x", [True, False, float("nan"), "0.5", None, -0.1, 1.1, [0.5]])
def test_what_is_not_a_probability_is_out_of_range(x):
    assert isinstance(probability("q", x), Err)


def test_a_probability_at_either_end_is_one():
    assert probability("q", 0) == Ok(0.0)
    assert probability("q", 1) == Ok(1.0)


def jev(answer):
    return TypeSafe().parse({"model": "jev-1.14.0", "answers": {"q": answer}})


def decisions(answer):
    return Decisions().parse({"model": "gpt-6-luna", "answers": [{"name": "q", **answer}]})


def test_a_refused_question_from_jev_is_a_refusal_answer():
    assert jev({"type": "refusal", "reason": "policy"}).value.answers["q"] == Refusal("policy")


@pytest.mark.parametrize("result", [
    jev({"type": "choice", "probabilities": [0.5]}),
    jev({"type": "score", "probabilities": "high"}),
    decisions({"type": "choice", "probabilities": ["x"]}),
    decisions({"type": "score", "probabilities": {"0": 1}}),
])
def test_probabilities_in_another_shape_are_malformed_not_raised(result):
    assert isinstance(result.error, Malformed)


@pytest.mark.parametrize("result", [
    jev({"type": "score", "probabilities": {"0": 1}, "score": "high"}),
    jev({"type": "score", "probabilities": {"0": 1}, "score": float("inf")}),
    jev({"type": "choice", "probabilities": {"a": 1}, "confidence": 1.5}),
    decisions({"type": "score", "probabilities": [{"value": 0, "probability": 1}], "score": True}),
])
def test_a_score_or_confidence_that_is_no_number_is_out_of_range(result):
    assert isinstance(result.error, OutOfRange)


def test_a_choice_that_is_not_a_string_is_dropped():
    assert jev({"type": "choice", "probabilities": {"a": 1}, "choice": 3}).value.answers["q"].choice is None


def test_usage_keeps_numbers_only():
    usage = {"input_tokens": 9, "details": {"x": 1}, "note": "n/a", "cached": True}
    assert numbers(usage) == {"input_tokens": 9}
    assert numbers("n/a") == {}
    served = TypeSafe().parse({"model": "jev-1.14.0", "answers": {}, "usage": ["x"]}).value
    assert served.usage == {}


def test_a_json_body_that_is_not_an_object_is_malformed():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=[1, 2])))
    judge = TypeSafe(api_key="k", client=client)
    assert isinstance(judge.send(judge.request({}, {})).error, Malformed)


# --- render ----------------------------------------------------------------------------------------


def test_text_outside_ascii_is_sent_as_it_is():
    assert canonical({"a": "Zürich — 5 %"}) == '{"a":"Zürich — 5 %"}'


def test_a_shuffle_reorders_every_list_that_holds_facts_the_same_way_each_time():
    state = {"news": [f"n{i}" for i in range(6)], "posts": [f"p{i}" for i in range(6)], "note": "kept"}
    facts = tuple(Fact(f"n{i}", ("news", i), Delete()) for i in range(6))
    facts += tuple(Fact(f"p{i}", ("posts", i), Delete()) for i in range(6))
    case = Case(state, facts, {"q": 1})
    everyone = frozenset(case.players)
    once, again = render(case, everyone, shuffle=4), render(case, everyone, shuffle=4)
    assert once == again
    assert once["news"] != state["news"]
    assert once["posts"] != state["posts"]
    assert sorted(once["news"]) == state["news"]
    assert once["note"] == "kept"


# --- the report's money and problems ----------------------------------------------------------------


def test_money_and_the_quote_say_what_is_not_known_and_what_was_skipped():
    assert money(None) == "price unknown"
    assert money(0.0212) == "$0.0212"
    assert money(3.9) == "$3.90"
    text = quote_text(Quote(calls=4, cached=10, skipped_failed=3, upper_usd=None))
    assert "3 failed before" in text
    assert "price unknown" in text
    assert "failed before" not in quote_text(Quote(4, 10, 0, 0.01))


def test_problems_say_what_to_do_next():
    assert "run again" in problem_text(NoAccess("TYPESAFE_API_KEY is not set"))
    assert "--retry-failed" in problem_text(Incomplete(2, ("HTTP 500: down",)))


# --- case files: every setting reaches the run, and nothing in a file can raise ------------------

BASE = {
    "judge": {"kind": "function", "ref": "cli_judges:against"},
    "state": {"headlines": ["Yields rise", "Fed holds", "Bonds slide", "Tech rallies"]},
    "list_facts": [{"path": ["headlines"], "prefix": "h"}],
    "questions": {"against": {"type": "noul", "instructions": "?"}},
    "target": {"p": "against"},
    "estimator": "loo",
    "line": 0.05,
}


def write(tmp_path, **changes):
    path = tmp_path / "case.json"
    path.write_text(json.dumps({**BASE, **changes}))
    return path


def test_the_case_files_settings_reach_the_spec(tmp_path):
    spec = load(write(tmp_path, budget={"usd": 0.5, "calls": 7}, repeats=9, shuffles=2, noise_sd=0.02,
                      monotone=True, ledger="mine.jsonl",
                      judge={"kind": "function", "ref": "cli_judges:against", "version": "3"})).value
    assert spec.budget == Budget(0.5, 7)
    assert (spec.repeats, spec.shuffles, spec.noise_sd, spec.monotone) == (9, 2, 0.02, True)
    assert spec.ledger == tmp_path / "mine.jsonl"
    assert spec.judge.version == "3"


def test_the_defaults_of_a_case_file_are_the_librarys(tmp_path):
    spec = load(write(tmp_path)).value
    assert (spec.repeats, spec.shuffles, spec.noise_sd, spec.budget) == (REPEATS, 5, None, Budget())


def test_the_case_files_budget_stops_the_run_with_exit_one(tmp_path, capsys):
    path = write(tmp_path, budget={"calls": 3})
    assert main(["run", str(path), "--pay"]) == 1
    assert "over the budget" in capsys.readouterr().err
    assert not (tmp_path / "case.ledger.jsonl").exists()


def test_the_case_files_repeats_and_noise_reach_the_reading(tmp_path, capsys):
    path = write(tmp_path, repeats=2, shuffles=0, noise_sd=0.5, monotone=True)
    assert main(["run", str(path), "--pay", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["floors"]["repeats"]) == 2
    assert data["floors"]["noise_from"] == "a stated noise sd"
    assert data["reading"]["line"] > 1.0  # a stated sd of 0.5 puts the line out of reach
    assert data["calls"] == 6 + 1


@pytest.mark.parametrize(("changes", "part"), [
    ({"estimator": {"exact": {"nope": 1}}}, "nope"),
    ({"estimator": {"orders": {"pairs": 0}}}, "pairs"),
    ({"estimator": {"stories": "h0"}}, "stories"),
    ({"repeats": "many"}, "repeats"),
    ({"repeats": 0}, "repeats"),
    ({"shuffles": -1}, "shuffles"),
    ({"budget": "lots"}, "budget"),
    ({"budget": {"usd": "cheap"}}, "usd"),
    ({"noise_sd": "low"}, "noise_sd"),
    ({"facts": ["h0"]}, "fact"),
    ({"list_facts": [{"path": "headlines"}]}, "list_facts"),
    ({"target": {"p": "against", "reference": "half"}}, "reference"),
    ({"stories": [["h0", "h9"]]}, "'h9'"),
    ({"judge": {"kind": "function", "ref": "cli_judges_broken:fn"}}, "boom at import"),
    ({"state": ["not", "an", "object"]}, "state"),
])
def test_a_malformed_case_file_is_a_list_of_problems_never_a_crash(changes, part, tmp_path):
    result = load(write(tmp_path, **changes))
    assert isinstance(result, Err)
    assert part in " | ".join(result.error.problems)


def test_a_case_file_that_is_not_an_object_is_a_problem(tmp_path):
    path = tmp_path / "case.json"
    path.write_text("[1, 2]")
    assert "one JSON object" in load(path).error.problems[0]


def test_the_stories_estimator_takes_the_case_files_stories(tmp_path, capsys):
    path = write(tmp_path, estimator="stories", stories=[["h0", "h2"]])
    assert main(["run", str(path), "--pay", "--json"]) == 0
    assert set(json.loads(capsys.readouterr().out)["stories"]) == {"h0+h2"}


# --- the control's exit code ---------------------------------------------------------------------------


def reader(state, questions):
    titles = " ".join(e["title"].lower() for e in state["evidence"])
    return {"yes": NoulAnswer(0.95 if ("approves" in titles or "passes" in titles) else 0.4)}


def deaf(state, questions):
    return {"yes": NoulAnswer(0.5)}


def test_control_exits_zero_when_the_gates_pass_and_one_when_one_fails(tmp_path, capsys):
    assert control(Function(reader, name="reader"), tmp_path / "ok.jsonl", pay=True) == 0
    assert "PASS" in capsys.readouterr().out
    assert control(Function(deaf, name="deaf"), tmp_path / "deaf.jsonl", pay=True) == 1
    assert "FAIL" in capsys.readouterr().out


def test_control_without_pay_is_a_quote_and_exit_zero(tmp_path, capsys):
    assert control(Function(deaf), tmp_path / "q.jsonl", pay=False) == 0
    assert "add --pay" in capsys.readouterr().out


def test_control_stops_at_the_first_refusal(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    assert control(TypeSafe(), tmp_path / "c.jsonl", pay=True) == 1
    err = capsys.readouterr().err
    assert err.count("TYPESAFE_API_KEY") == 1
    assert not (tmp_path / "c.jsonl").exists()


def test_the_controls_budget_is_five_cents_a_case(tmp_path):
    from movedby.controls import planted
    from movedby.estimators import Exact
    from movedby.run import explain
    from movedby.target import P

    assert Budget(usd=0.05) == CONTROL_BUDGET
    q = explain(TypeSafe(), planted()["single"].case, P("yes"), Exact(), ledger=tmp_path / "c.jsonl", line=0.05,
                budget=CONTROL_BUDGET, repeats=1, shuffles=0).value
    assert q.calls == 16 and q.upper_usd < 0.001  # a planted case is quoted far under its five cents
