"""The reading desk's window, offscreen: it shows the report's numbers, and it has no way to ask.

These tests need the `desk` extra (PySide6); without it they are skipped, and `test_desk.py`
still holds the window's content to the report.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import replace  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

from desk_cases import SHIPPED, TUTORIAL, shipped  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from movedby import desk  # noqa: E402
from movedby.cli import main  # noqa: E402
from movedby.desk import window  # noqa: E402
from movedby.desk.model import FACT_COLUMNS, LEDGER_COLUMNS, facts, head, ledger, read  # noqa: E402
from movedby.desk.window import Desk  # noqa: E402
from movedby.report import caption, floors_caption, quote_text  # noqa: E402
from movedby.target import Choice  # noqa: E402
from movedby.theme import HOUSE  # noqa: E402


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


def cells(table):
    return tuple(tuple(table.item(r, c).text() for c in range(table.columnCount()))
                 for r in range(table.rowCount()))


def headers(table):
    return tuple(table.horizontalHeaderItem(c).text() for c in range(table.columnCount()))


def words(fig):
    return " ".join(" ".join(t.get_text().split()) for t in fig.texts)


# --- C2, through the window ----------------------------------------------------------------


@pytest.mark.parametrize(("which", "judge"), SHIPPED)
def test_the_window_shows_the_reports_numbers_and_never_asks(which, judge, tmp_path, app):
    spec = shipped(which, judge, tmp_path)
    before = spec.ledger.read_bytes()
    w = Desk(spec)
    view = read(spec)
    assert w.view.report == view.report
    assert w.title.text() == view.title
    assert {label: value.text() for label, value in w.head.items()} == dict(head(view))
    assert w.bill.text() == view.bill == quote_text(view.explanation.quote)
    assert headers(w.facts) == FACT_COLUMNS
    assert cells(w.facts) == facts(view)
    assert headers(w.ledger) == LEDGER_COLUMNS
    assert cells(w.ledger) == ledger(view)
    assert spec.judge.asked == []
    assert spec.ledger.read_bytes() == before


@pytest.mark.parametrize(("which", "judge"), SHIPPED)
def test_the_chart_is_the_librarys_and_the_strip_carries_the_floors(which, judge, tmp_path, app):
    w = Desk(shipped(which, judge, tmp_path))
    ex = w.view.explanation
    assert " ".join(caption(ex).split()) in words(w.chart.figure)
    assert w.chart.figure.axes[0].get_xlabel().startswith("value of the fact")
    assert floors_caption(ex) in words(w.strip.figure)
    for canvas in (w.chart, w.strip):  # shown at the size the library drew it for: the caption stays where it was put
        width, height = canvas.figure.get_size_inches() * canvas.figure.dpi
        assert (canvas.width(), canvas.height()) == (round(width), round(height))


def test_switching_the_target_shows_that_targets_report(tmp_path, app):
    spec = shipped("gold", "jev", tmp_path)
    w = Desk(spec)
    assert [w.switch.itemText(i) for i in range(w.switch.count())] == [
        "p(direction = fall)", "p(direction = flat)", "p(direction = rise)"]
    assert w.switch.currentText() == "p(direction = rise)"
    first = cells(w.facts)
    w.switch.setCurrentIndex(0)
    fall = read(spec, Choice("direction", "fall"))
    assert w.view.target == Choice("direction", "fall")
    assert w.title.text() == "p(direction = fall)"
    assert cells(w.facts) == facts(fall) != first
    assert {label: value.text() for label, value in w.head.items()} == dict(head(fall))
    assert " ".join(caption(fall.explanation).split()) in words(w.chart.figure)
    assert spec.judge.asked == []


def test_the_targets_named_by_the_caller_are_the_switch(tmp_path, app):
    spec = shipped("gold", "decisions", tmp_path)
    named = (Choice("direction", "fall"), Choice("direction", "rise"))
    w = Desk(spec, targets=named)
    assert w.switch.count() == 2
    assert w.view.target == Choice("direction", "rise")  # the case's own target is the one shown first


def test_the_accent_is_on_the_facts_the_reading_names_and_on_nothing_else(tmp_path, app):
    w = Desk(shipped("gold", "jev", tmp_path))
    reading = w.view.report["reading"]
    named = set(reading["carries"]) | set(reading["holds_back"])
    assert named == {"hormuz"}
    accent, ink = QColor(HOUSE.accent), QColor(HOUSE.ink)
    in_accent = {w.facts.item(r, 0).text() for r in range(w.facts.rowCount())
                 if w.facts.item(r, 1).foreground().color() == accent}
    assert in_accent == named
    others = {w.facts.item(r, 1).foreground().color().name() for r in range(w.facts.rowCount())
              if w.facts.item(r, 0).text() not in named}
    assert others == {ink.name()}


def test_a_ledger_with_answers_missing_shows_the_quote_and_nothing_to_read(tmp_path, app):
    spec = shipped("nvidia", "jev", tmp_path)
    lines = spec.ledger.read_bytes().splitlines(keepends=True)
    spec.ledger.write_bytes(b"".join(lines[:50]))  # the first fifty answers, of 177
    before = spec.ledger.read_bytes()
    w = Desk(spec)
    assert w.bill.text() == w.view.bill
    assert f"{w.view.left} new calls" in w.bill.text()
    assert "reads" in w.note.text() and "never asks" in w.note.text()
    assert w.chart is None and w.strip is None
    assert w.facts.rowCount() == 0
    assert w.ledger.rowCount() == len(w.view.rows) > 0
    assert spec.judge.asked == []
    assert spec.ledger.read_bytes() == before


def test_a_ledger_that_cannot_be_read_is_said_in_the_window(tmp_path, app):
    spec = shipped("nvidia", "jev", tmp_path)
    lines = spec.ledger.read_bytes().splitlines(keepends=True)
    spec.ledger.write_bytes(lines[0] + b"not a row\n" + b"".join(lines[1:]))
    w = Desk(spec)
    assert "line 2" in w.note.text()
    assert w.facts.rowCount() == 0 and w.ledger.rowCount() == 0


def test_the_window_has_no_button(tmp_path, app):
    w = Desk(shipped("nvidia", "jev", tmp_path))
    assert w.findChildren(QPushButton) == []


def test_the_ledger_table_ends_on_the_newest_row(tmp_path, app):
    w = Desk(shipped("nvidia", "decisions", tmp_path))
    last = w.ledger.rowCount() - 1
    assert w.ledger.item(last, 0).text() == w.view.rows[-1]["at"]


def test_the_window_wears_the_theme_it_is_given(tmp_path, app):
    spec = shipped("nvidia", "jev", tmp_path)
    assert HOUSE.paper in Desk(spec).styleSheet()
    other = replace(HOUSE, paper="#ffffff", accent="#b3261e")
    w = Desk(spec, theme=other)
    assert other.paper in w.styleSheet() and HOUSE.paper not in w.styleSheet()
    assert w.chart.figure.get_facecolor()[:3] == (1.0, 1.0, 1.0)


# --- the two ways in ------------------------------------------------------------------------------


def test_movedby_desk_opens_the_shipped_case_file(app, monkeypatch):
    monkeypatch.setattr(window, "loop", lambda _: 0)
    assert main(["desk", str(TUTORIAL / "nvidia-jev.json")]) == 0
    (opened,) = window.OPEN
    assert opened.view.report["judge"] == "jev"
    assert opened.view.left == 0
    assert opened.isVisible()
    opened.close()


def test_show_opens_a_case_built_in_python(tmp_path, app, monkeypatch):
    monkeypatch.setattr(window, "loop", lambda _: 0)
    spec = shipped("gold", "decisions", tmp_path)
    code = desk.show(spec.judge, spec.case, spec.target, spec.estimator, ledger=spec.ledger, line=spec.line,
                     targets=(Choice("direction", "fall"), spec.target))
    assert code == 0
    opened = window.OPEN[-1]
    assert opened.view.report == read(spec).report
    assert opened.switch.count() == 2
    assert spec.judge.asked == []
    opened.close()
