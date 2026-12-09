"""`movedby demo`: the first run as a command, for a reader with no key, no clone and no code.

Nothing in this file needs Qt; `test_demo_window.py` holds the window.
"""

import sys

from movedby import Function, demo
from movedby.cli import main
from movedby.report import text

QT = ("PySide6", "shiboken6", "PyQt6", "PyQt5", "PySide2")


def test_demo_prints_the_reading_and_leaves_nothing_behind(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "reading: MOVED" in out
    assert "carries, hidden from loo Bonds slide" in out
    assert list(tmp_path.iterdir()) == []  # no ledger, no case file: the reader's folder is as it was


def test_demo_says_first_that_a_rule_answered_and_no_model(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    main(["demo"])
    first = capsys.readouterr().out.splitlines()[0]
    assert "invented rule" in first and "not a model" in first
    assert "no key" in first and "nothing is sent" in first


def test_demo_holds_the_reading_of_its_own_case(tmp_path, monkeypatch, capsys):
    """Between the opening lines and the closing ones stands `report.text` of the demo's case, unchanged."""
    monkeypatch.chdir(tmp_path)
    main(["demo"])
    out = capsys.readouterr().out
    assert text(demo.explanation(tmp_path / "again.jsonl").value, demo.case()) in out


def test_demo_names_what_it_shows_from_its_own_numbers(tmp_path, monkeypatch, capsys):
    ex = demo.explanation(tmp_path / "demo.jsonl").value
    assert round(ex.attribution.values["h2"], 2) == 0.13 and round(ex.attribution.loo["h2"], 2) == 0.00
    assert abs(sum(ex.attribution.values.values()) - (ex.attribution.full - ex.attribution.none)) < 1e-9
    monkeypatch.chdir(tmp_path)
    main(["demo"])
    assert '"Bonds slide" carries 0.13 by Shapley value and 0.00 left out alone' in capsys.readouterr().out


def test_demo_prints_the_same_twice(tmp_path, monkeypatch, capsys):
    """The README shows this output, so it must not depend on the run."""
    monkeypatch.chdir(tmp_path)
    main(["demo"])
    once = capsys.readouterr().out
    main(["demo"])
    assert capsys.readouterr().out == once


def test_demo_asks_a_python_rule_that_costs_nothing():
    assert isinstance(demo.JUDGE, Function)
    assert demo.JUDGE.price.per_call == 0.0 and demo.JUDGE.price.per_input_token is None
    assert demo.JUDGE.version  # so the window reads its answers from the ledger, like a pinned model's


def test_demo_window_without_the_extra_says_which_one_to_install(tmp_path, monkeypatch, capsys):
    for name in [m for m in sys.modules if m.split(".")[0] in QT or m == "movedby.desk.window"]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, "PySide6", None)  # importing it now fails, as on a machine without it
    monkeypatch.chdir(tmp_path)
    assert main(["demo", "--window"]) == 1
    assert 'pip install "movedby[desk]"' in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []
