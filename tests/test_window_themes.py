"""The two windows under each theme, offscreen: what is drawn is drawn in the theme's colours.

A theme is a value the windows are given. The check does not read the style sheet: it grabs
what a widget draws and counts its pixels, so a field or a table that kept a colour of its
own (white, under a dark theme) fails here. The judges are Python rules; nothing is asked.

Offscreen. What the platform draws itself (a tick's box, a scroll bar) is not looked at.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import shutil  # noqa: E402
from collections import Counter  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

from desk_cases import TUTORIAL  # noqa: E402
from matplotlib.colors import to_hex  # noqa: E402
from play_cases import FETCH, RAW, rules  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from movedby import casefile  # noqa: E402
from movedby.cli import main  # noqa: E402
from movedby.desk import window as desk_window  # noqa: E402
from movedby.desk.window import Desk, scheme  # noqa: E402
from movedby.play import draft as d  # noqa: E402
from movedby.play import window as play_window  # noqa: E402
from movedby.play.draft import Draft  # noqa: E402
from movedby.play.window import Play  # noqa: E402
from movedby.theme import DUSK, HOUSE, THEMES  # noqa: E402

NAMES = sorted(THEMES)


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


def no_fetch(*args, **kwargs):
    raise AssertionError("the window asked a news provider")


def most(widget) -> str:
    """The colour most of a widget is drawn in."""
    image = widget.grab().toImage()
    seen = Counter(image.pixelColor(x, y).name() for x in range(0, image.width(), 2)
                   for y in range(0, image.height(), 2))
    return seen.most_common(1)[0][0]


def playground(tmp_path, theme) -> Play:
    draft = d.fetched(Draft(RAW, path=tmp_path / "case.json"), FETCH).value
    w = Play(draft, theme, judges={n: r.judge for n, r in rules().items()}, fetcher=no_fetch)
    w.show()
    w.resize(1280, 800)
    QApplication.processEvents()
    return w


def desk(tmp_path, theme) -> Desk:
    for name in ("nvidia-jev.json", "nvidia.ledger.jsonl"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
    w = Desk(casefile.load(tmp_path / "nvidia-jev.json").value, theme=theme)
    w.show()
    QApplication.processEvents()
    return w


# --- the playground ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_the_playground_lies_on_the_themes_paper(name, tmp_path, app):
    theme = THEMES[name]
    w = playground(tmp_path, theme)
    try:
        assert most(w) == theme.paper
        for tab in range(w.pages.count()):  # every field and table of both tabs, and the judges' table
            w.pages.setCurrentIndex(tab)
            QApplication.processEvents()
            shown = [x for x in (w.state_text, w.items, w.query, w.question_id, w.instructions, w.criteria,
                                 w.table, *w.sent.values()) if x.isVisible()]
            assert shown
            assert {most(x) for x in shown} == {theme.paper}, tab
    finally:
        w.close()


@pytest.mark.parametrize("name", NAMES)
def test_the_playgrounds_note_and_headers_lie_on_the_themes_ground(name, tmp_path, app):
    theme = THEMES[name]
    w = playground(tmp_path, theme)
    try:
        assert most(w.note) == theme.ground
        assert most(w.table.horizontalHeader()) == theme.ground
    finally:
        w.close()


@pytest.mark.parametrize("name", NAMES)
def test_a_button_that_can_be_pressed_is_the_themes_ink(name, tmp_path, app):
    theme = THEMES[name]
    w = playground(tmp_path, theme)
    try:
        assert w.once_button.isEnabled()
        assert most(w.once_button) == theme.ink
    finally:
        w.close()


# --- the desk -------------------------------------------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_the_desk_and_its_pictures_lie_on_the_themes_paper(name, tmp_path, app):
    theme = THEMES[name]
    w = desk(tmp_path, theme)
    try:
        assert most(w) == theme.paper
        assert most(w.facts) == theme.paper
        assert to_hex(w.chart.figure.get_facecolor()) == theme.paper
        assert to_hex(w.strip.figure.get_facecolor()) == theme.paper
    finally:
        w.close()


def test_under_dusk_the_accent_is_dusks_and_on_the_named_facts_only(tmp_path, app):
    w = desk(tmp_path, DUSK)
    try:
        colours = {w.facts.item(r, 1).foreground().color().name() for r in range(w.facts.rowCount())}
        assert colours == {DUSK.accent, DUSK.ink}
        assert QColor(HOUSE.accent).name() not in colours
    finally:
        w.close()


def test_the_desk_opened_from_the_playground_wears_the_playgrounds_theme(tmp_path, app):
    for name in ("nvidia-jev.json", "nvidia.ledger.jsonl"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
    w = Play(d.opened(tmp_path / "nvidia-jev.json").value, DUSK, fetcher=no_fetch)
    opened_desk = w.open_desk()
    try:
        assert isinstance(opened_desk, Desk) and opened_desk.theme == DUSK
        assert DUSK.paper in opened_desk.styleSheet() and HOUSE.paper not in opened_desk.styleSheet()
        assert to_hex(opened_desk.chart.figure.get_facecolor()) == DUSK.paper
    finally:
        opened_desk.close()
        w.close()


# --- which theme a window gets ------------------------------------------------------------------


def test_a_dark_theme_asks_the_platform_for_its_dark_drawing():
    assert scheme(DUSK) == Qt.ColorScheme.Dark
    assert scheme(HOUSE) == Qt.ColorScheme.Light


@pytest.fixture
def opened(tmp_path, app, monkeypatch):
    """`movedby play` and `movedby desk` with their loops returning at once; the windows are closed afterwards."""
    monkeypatch.setattr(play_window, "loop", lambda _: 0)
    monkeypatch.setattr(desk_window, "loop", lambda _: 0)
    monkeypatch.delenv("MOVEDBY_THEME", raising=False)
    for name in ("nvidia-jev.json", "nvidia.ledger.jsonl"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
    yield str(tmp_path / "nvidia-jev.json")
    for module in (play_window, desk_window):
        for w in list(module.OPEN):
            w.close()


@pytest.mark.parametrize("command, module", [("play", play_window), ("desk", desk_window)])
def test_without_a_word_a_window_wears_the_house_theme(command, module, opened):
    assert main([command, opened]) == 0
    assert module.OPEN[-1].theme == HOUSE


@pytest.mark.parametrize("command, module", [("play", play_window), ("desk", desk_window)])
def test_theme_dusk_on_the_command_line_is_the_windows_theme(command, module, opened):
    assert main([command, opened, "--theme", "dusk"]) == 0
    assert module.OPEN[-1].theme == DUSK


@pytest.mark.parametrize("command, module", [("play", play_window), ("desk", desk_window)])
def test_the_environment_names_the_theme_and_the_command_line_wins(command, module, opened, monkeypatch):
    monkeypatch.setenv("MOVEDBY_THEME", "dusk")
    assert main([command, opened]) == 0
    assert module.OPEN[-1].theme == DUSK
    assert main([command, opened, "--theme", "house"]) == 0
    assert module.OPEN[-1].theme == HOUSE


@pytest.mark.parametrize("command, module", [("play", play_window), ("desk", desk_window)])
def test_a_name_that_is_no_theme_opens_nothing_and_says_the_names(command, module, opened, monkeypatch, capsys):
    monkeypatch.setenv("MOVEDBY_THEME", "midnight")
    before = len(module.OPEN)
    assert main([command, opened]) == 1
    assert len(module.OPEN) == before
    said = capsys.readouterr().err
    assert "MOVEDBY_THEME" in said and "midnight" in said and "house" in said and "dusk" in said
