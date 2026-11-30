"""Case files, the command line and the report: the same run, without writing Python."""

import json

import pytest

from movedby.casefile import load
from movedby.cli import main
from movedby.estimators import Exact, LeaveOneOut, Orders, Stories
from movedby.judges import Decisions, Function, Kairos, TypeSafe
from movedby.result import Err, Ok
from movedby.target import Choice, Expected, Gap, Loss, P

BASE = {
    "judge": {"kind": "function", "ref": "cli_judges:against"},
    "state": {"idea": {"instrument": "TLT", "wrong_if": "TLT above 92"},
              "headlines": ["Yields rise", "Fed holds", "Bonds slide", "Tech rallies"]},
    "list_facts": [{"path": ["headlines"], "prefix": "h"}],
    "questions": {"against": {"type": "noul", "instructions": "Does a headline push against?"}},
    "target": {"p": "against"},
    "estimator": "exact",
    "line": 0.05,
    "monotone": True,
}


def write(tmp_path, **changes):
    path = tmp_path / "case.json"
    path.write_text(json.dumps({**BASE, **changes}))
    return path


def ok(result):
    match result:
        case Ok(v):
            return v
        case Err(e):
            raise AssertionError(e)


# --- the case file ------------------------------------------------------------------------


def test_a_case_file_loads_into_a_run(tmp_path):
    spec = ok(load(write(tmp_path)))
    assert isinstance(spec.judge, Function)
    assert spec.case.players == ("h0", "h1", "h2", "h3")
    assert spec.target == P("against")
    assert spec.estimator == Exact()
    assert spec.line == 0.05
    assert spec.monotone is True
    assert spec.ledger == tmp_path / "case.ledger.jsonl"


def test_facts_can_be_listed_one_by_one_with_their_removal(tmp_path):
    facts = [{"id": "first", "path": ["headlines", 0]},
             {"id": "wrong_if", "path": ["idea", "wrong_if"], "replace": "not stated"}]
    spec = ok(load(write(tmp_path, list_facts=[], facts=facts)))
    assert spec.case.players == ("first", "wrong_if")
    assert spec.case.facts[1].removal.value == "not stated"


@pytest.mark.parametrize(("raw", "target"), [
    ({"choice": "hold", "option": "1d"}, Choice("hold", "1d")),
    ({"expected": "overclaim"}, Expected("overclaim")),
    ({"p": "yes", "reference": 0.5}, Gap(P("yes"), 0.5)),
    ({"p": "yes", "outcome": 1, "rule": "log"}, Loss(P("yes"), 1, "log")),
])
def test_targets(tmp_path, raw, target):
    assert ok(load(write(tmp_path, target=raw))).target == target


@pytest.mark.parametrize(("raw", "estimator"), [
    ("loo", LeaveOneOut()),
    ({"orders": {"pairs": 4, "seed": 9}}, Orders(4, 9)),
    ({"stories": [["h0", "h2"]]}, Stories((("h0", "h2"),))),
])
def test_estimators(tmp_path, raw, estimator):
    assert ok(load(write(tmp_path, estimator=raw))).estimator == estimator


def test_jev_and_decisions_are_named_by_kind(tmp_path):
    assert ok(load(write(tmp_path, judge={"kind": "jev"}))).judge == TypeSafe()
    assert ok(load(write(tmp_path, judge={"kind": "kairos"}))).judge == Kairos()
    assert ok(load(write(tmp_path, judge={"kind": "decisions", "model": "gpt-6-luna"}))).judge == Decisions()


def test_every_problem_in_a_case_file_is_reported_at_once(tmp_path):
    result = load(write(tmp_path, judge={"kind": "oracle"}, target={"maybe": "x"}, estimator="magic",
                        line="high"))
    assert isinstance(result, Err)
    text = " | ".join(result.error.problems)
    for part in ("'oracle'", "target", "'magic'", "line"):
        assert part in text, part


def test_an_unreadable_case_file_is_an_err(tmp_path):
    path = tmp_path / "case.json"
    path.write_text("{not json")
    assert isinstance(load(path), Err)


# --- the command line ----------------------------------------------------------------------


def test_plan_prints_the_quote_and_calls_nothing(tmp_path, capsys):
    path = write(tmp_path, judge={"kind": "jev"})
    assert main(["plan", str(path)]) == 0
    out = capsys.readouterr().out
    assert "25 new calls" in out
    assert "0 cached" in out
    assert "at most" in out
    assert not (tmp_path / "case.ledger.jsonl").exists()


def test_run_without_pay_quotes_and_with_pay_explains(tmp_path, capsys):
    path = write(tmp_path)
    assert main(["run", str(path)]) == 0
    assert "--pay" in capsys.readouterr().out
    assert main(["run", str(path), "--pay"]) == 0
    out = capsys.readouterr().out
    assert "hidden" in out or "moved" in out
    assert "Yields rise" in out  # facts are shown by what they say, not only by id
    assert "line" in out


def test_run_json_is_machine_readable(tmp_path, capsys):
    path = write(tmp_path)
    assert main(["run", str(path), "--pay", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["reading"]["word"] in {"moved", "hidden", "flat", "saturated"}
    assert set(data["facts"]) == {"h0", "h1", "h2", "h3"}
    assert data["ends"]["none"] == pytest.approx(0.1)


def test_a_bad_case_file_exits_one_with_the_problems(tmp_path, capsys):
    path = write(tmp_path, estimator="magic")
    assert main(["run", str(path)]) == 1
    assert "'magic'" in capsys.readouterr().err


def test_control_without_pay_quotes_the_three_planted_cases(tmp_path, capsys):
    assert main(["control", "--judge", "jev", "--ledger", str(tmp_path / "c.jsonl")]) == 0
    out = capsys.readouterr().out
    assert out.count("16 new calls") == 3
