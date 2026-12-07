"""The playground's layout, offscreen: at the sizes named nothing has to be scrolled to.

Two tabs above (the state beside the news; the question beside what each judge is sent), the
judges' pane fixed below, the note under everything. The check, written before the layout:
at each size, on a case with ten news items, on an empty one and on one whose judges have
no key (their ticks then say which name is missing, in many words), on each tab, the window
keeps the size it was given, it has no page to scroll, and every field, button, tick, table
and line of words that is shown lies inside it. A table may scroll inside itself.

The face a machine draws with decides how wide words are. So the check runs twice: with the
house's faces as this machine finds them, and with DejaVu Sans, which is what a machine
without them falls back to and is the wider one (loaded here from matplotlib's own files).
The first version of this check ran under one face only and passed on a Mac while the
window needed 42 points more than 1,280 on Linux.

The check runs offscreen. It does not see what a desktop draws around the window.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import replace  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

import matplotlib  # noqa: E402
from play_cases import FETCH, RAW, item, rules  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFontDatabase  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
)

from movedby.judges import Price  # noqa: E402
from movedby.play import draft as d  # noqa: E402
from movedby.play.draft import Draft  # noqa: E402
from movedby.play.window import Play  # noqa: E402
from movedby.theme import HOUSE  # noqa: E402

SIZES = [(1280, 800), (1470, 860), (1710, 1000)]
ROOM = 60  # points the layout's least size stays under the smallest size named: a third face may be wider still
SHOWN = (QPushButton, QLineEdit, QComboBox, QCheckBox, QPlainTextEdit, QTableWidget, QLabel)
CHOICE = "fall: closes more than 3% lower\nflat: closes within 3% either way\nrise: closes more than 3% higher"
TEN = replace(FETCH, items=tuple(item(n, f"2026-01-{1 + n % 7:02d}") for n in range(1, 11)), returned=10)


CASES = ["ten items", "empty", "no keys", "a judge without a price"]
DEJAVU = replace(HOUSE, font=("DejaVu Sans",), display=("DejaVu Serif",))
FACES = {"the house's faces": HOUSE, "DejaVu Sans": DEJAVU}


@pytest.fixture(scope="session")
def app():
    qt = QApplication.instance() or QApplication([])
    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSerif.ttf", "DejaVuSansMono.ttf"):
        assert QFontDatabase.addApplicationFont(str(ttf / name)) >= 0, name
    return qt


def no_fetch(*args, **kwargs):
    raise AssertionError("the window asked a news provider")


KEYS = ("TYPESAFE_API_KEY", "KAIROS_API_KEY", "OPENAI_API_KEY", "SERPER_API_KEY", "TAVILY_API_KEY", "FIRECRAWL_API_KEY")


def window_on(which: str, tmp_path, theme=HOUSE, monkeypatch=None) -> Play:
    judges = {n: r.judge for n, r in rules().items()}
    if which == "empty":
        return Play(d.blank(), theme, judges=judges, fetcher=no_fetch)
    draft = d.fetched(Draft(RAW, path=tmp_path / "case.json"), TEN).value
    draft = d.asked(draft, "direction", "choice", "Where does it close five trading days later?", CHOICE, "fall").value
    if which == "no keys":  # the vendors' judges, none with its key: the window says which names are missing
        for name in KEYS:
            monkeypatch.delenv(name, raising=False)
        return Play(draft, theme, fetcher=no_fetch)
    if which == "a judge without a price":  # the pay labels then say a price and "no price known": the longest ones
        judges["one"] = replace(judges["one"], price=Price(per_call=0.0123))
        judges["two"] = replace(judges["two"], price=Price())
    return Play(draft, theme, judges=judges, fetcher=no_fetch)


def inside(w: Play, widget) -> bool:
    top_left = widget.mapTo(w, QPoint(0, 0))
    return (top_left.x() >= 0 and top_left.y() >= 0 and top_left.x() + widget.width() <= w.width()
            and top_left.y() + widget.height() <= w.height())


def top(w: Play, widget) -> int:
    return widget.mapTo(w, QPoint(0, 0)).y()


def bottom(w: Play, widget) -> int:
    return top(w, widget) + widget.height()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("which", CASES)
@pytest.mark.parametrize("face", FACES)
def test_at_the_sizes_named_nothing_has_to_be_scrolled_to(face, size, which, tmp_path, app, monkeypatch):
    w = window_on(which, tmp_path, FACES[face], monkeypatch)
    try:
        w.show()
        w.resize(*size)
        app.processEvents()
        assert (w.width(), w.height()) == size  # the layout does not need more than it was given
        assert w.findChildren(QScrollArea) == []  # there is no page to scroll
        assert w.pages.count() == 2
        for tab in range(w.pages.count()):
            w.pages.setCurrentIndex(tab)
            app.processEvents()
            shown = [x for kind in SHOWN for x in w.findChildren(kind) if x.isVisibleTo(w)]
            assert len(shown) > 20
            outside = [f"{type(x).__name__} {x.objectName()!r} {x.text() if hasattr(x, 'text') else ''}"[:70]
                       for x in shown if not inside(w, x)]
            assert outside == [], (w.pages.tabText(tab), outside)
            # the judges' pane is on screen whichever tab is open, under the tabs and over the note
            pane = [w.table, w.once_button, w.floors_button, w.desk_button, w.desk_judge, w.note, w.summary,
                    *w.asked_of.values()]
            assert all(x.isVisibleTo(w) for x in pane), w.pages.tabText(tab)
            assert bottom(w, w.pages) <= top(w, w.summary) <= top(w, w.table)
            assert bottom(w, w.table) <= top(w, w.once_button)
            assert bottom(w, w.once_button) <= top(w, w.desk_button)
            assert bottom(w, w.desk_button) <= top(w, w.note)
            assert w.table.verticalScrollBar().maximum() == 0  # every judge's row is on screen
        # each tab's own parts have room to be read
        w.pages.setCurrentIndex(0)
        app.processEvents()
        assert w.state_text.isVisibleTo(w) and w.state_text.height() >= 100
        assert w.items.isVisibleTo(w) and w.items.height() >= 4 * 30  # the header and three items at least
        assert w.fetch_button.isVisibleTo(w) and not w.instructions.isVisibleTo(w)
        w.pages.setCurrentIndex(1)
        app.processEvents()
        assert w.instructions.isVisibleTo(w) and w.instructions.height() >= 40
        assert w.criteria.isVisibleTo(w) and w.criteria.height() >= 50
        assert w.tabs.currentWidget().isVisibleTo(w) and w.tabs.currentWidget().height() >= 100
        assert not w.state_text.isVisibleTo(w)
    finally:
        w.close()


def test_without_keys_one_line_names_them_and_the_ticks_stay_short(tmp_path, app, monkeypatch):
    w = window_on("no keys", tmp_path, HOUSE, monkeypatch)
    try:
        assert [tick.text() for tick in w.asked_of.values()] == ["jev", "kairos", "decisions"]
        said = w.keys_note.text()
        assert w.keys_note.isVisibleTo(w) and "no key in the environment" in said.lower()
        for name in ("TYPESAFE_API_KEY", "KAIROS_API_KEY", "OPENAI_API_KEY"):
            assert name in said
        assert "TYPESAFE_API_KEY" in w.asked_of["jev"].toolTip()
    finally:
        w.close()


def test_the_line_over_the_judges_says_what_the_case_holds(tmp_path, app):
    w = window_on("ten items", tmp_path)
    try:
        said = w.summary.text()
        assert "14 facts" in said  # four headlines and ten news items
        assert "10 of 10 news items kept, as of 2026-01-07" in said
        assert "direction" in said and "choice" in said and "p(direction = fall)" in said
        w.items.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        assert "13 facts" in w.summary.text() and "9 of 10 news items kept" in w.summary.text()
    finally:
        w.close()


def test_an_empty_case_says_so_in_the_line_over_the_judges(app):
    w = window_on("empty", None)
    try:
        assert "no news" in w.summary.text() and "no facts" in w.summary.text()
    finally:
        w.close()


def test_the_window_opens_no_larger_than_the_screen_has_room_for(tmp_path, app):
    w = window_on("ten items", tmp_path)
    try:
        room = w.screen().availableGeometry()
        assert w.width() <= max(room.width(), w.minimumSizeHint().width())
        assert w.height() <= max(room.height(), w.minimumSizeHint().height())
    finally:
        w.close()


@pytest.mark.parametrize("which", CASES)
@pytest.mark.parametrize("face", FACES)
def test_the_window_cannot_be_made_smaller_than_its_layout_needs(face, which, tmp_path, app, monkeypatch):
    # what makes the check above bite: a size the layout does not fit is refused, not squeezed into
    w = window_on(which, tmp_path, FACES[face], monkeypatch)
    try:
        w.show()
        w.resize(600, 300)
        app.processEvents()
        least = w.minimumSizeHint()
        assert (w.width(), w.height()) == (least.width(), least.height())
        assert least.width() <= 1280 - ROOM and least.height() <= 800 - ROOM, (least.width(), least.height())
    finally:
        w.close()
