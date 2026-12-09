"""`movedby demo --window`, offscreen: the desk on the demo's case, with every answer in and no way to ask.

These tests need the `desk` extra (PySide6); without it they are skipped.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

from PySide6.QtWidgets import QApplication  # noqa: E402

from movedby.cli import main  # noqa: E402
from movedby.desk import window  # noqa: E402
from movedby.theme import DUSK, HOUSE  # noqa: E402


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def opened(app, monkeypatch, tmp_path):
    """Run the command with the window's loop cut short, and hand back the desk it opened."""
    monkeypatch.setattr(window, "loop", lambda _: 0)
    monkeypatch.chdir(tmp_path)

    def run(*args: str):
        assert main(["demo", "--window", *args]) == 0
        (desk,) = window.OPEN
        return desk

    yield run
    for desk in list(window.OPEN):
        desk.close()


def test_the_demo_window_reads_a_full_ledger_and_cannot_ask(opened, tmp_path):
    desk = opened()
    assert desk.isVisible()
    assert desk.view.left == 0 and desk.view.explanation is not None  # the reading is there at once
    assert desk.pay_button is None  # a view: nothing in it can start a call
    assert desk.view.report["judge"] == "invented rule"  # the window has no opening line: the name says it
    assert desk.view.report["reading"]["word"] == "moved"
    assert desk.view.report["reading"]["hidden_from_loo"] == ["h2"]  # "Bonds slide", as the command prints
    assert list(tmp_path.iterdir()) == []  # the ledger it reads is not the reader's to clean up


def test_the_demo_window_wears_the_theme_it_is_given(opened):
    assert opened().theme == HOUSE
    window.OPEN[0].close()
    assert opened("--theme", "dusk").theme == DUSK
