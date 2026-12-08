"""Who made the window: the theme's signature, shown once in each window and nowhere else.

The playground's title is its name, so the signature stands beside it. The desk's title is
the case's target, so the signature is a line above it. It is words in the soft ink: no
picture, no link, nothing fetched. A chart carries none: a figure someone saves is theirs.
A theme with an empty signature shows none.

Offscreen; the judges are Python rules and nothing is asked.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import shutil  # noqa: E402
from dataclasses import replace  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

from desk_cases import TUTORIAL  # noqa: E402
from play_cases import FETCH, RAW, rules  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from movedby import casefile  # noqa: E402
from movedby.desk.window import Desk  # noqa: E402
from movedby.play import draft as d  # noqa: E402
from movedby.play.draft import Draft  # noqa: E402
from movedby.play.window import Play  # noqa: E402
from movedby.plot import bars, waterfall  # noqa: E402
from movedby.theme import DUSK, HOUSE, THEMES  # noqa: E402

LAB = "targeting.ai lab"


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


def no_fetch(*args, **kwargs):
    raise AssertionError("the window asked a news provider")


def playground(tmp_path, theme=HOUSE) -> Play:
    draft = d.fetched(Draft(RAW, path=tmp_path / "case.json"), FETCH).value
    w = Play(draft, theme, judges={n: r.judge for n, r in rules().items()}, fetcher=no_fetch)
    w.show()
    w.resize(1280, 800)
    QApplication.processEvents()
    return w


def desk(tmp_path, theme=HOUSE) -> Desk:
    for name in ("nvidia-jev.json", "nvidia.ledger.jsonl"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
    w = Desk(casefile.load(tmp_path / "nvidia-jev.json").value, theme=theme)
    w.show()
    QApplication.processEvents()
    return w


def at(window, widget) -> tuple[int, int, int, int]:
    """A widget's left, top, right and bottom in its window."""
    corner = widget.mapTo(window, QPoint(0, 0))
    return corner.x(), corner.y(), corner.x() + widget.width(), corner.y() + widget.height()


def words(fig) -> str:
    out = [t.get_text() for t in fig.texts]
    for ax in fig.axes:
        out += [ax.get_title(), ax.get_xlabel(), ax.get_ylabel(), *(t.get_text() for t in ax.texts)]
        legend = ax.get_legend()
        out += [t.get_text() for t in legend.get_texts()] if legend is not None else []
    return " ".join(out)


def test_both_themes_carry_the_labs_name():
    assert {name: theme.signature for name, theme in THEMES.items()} == {"house": LAB, "dusk": LAB}


@pytest.mark.parametrize("name", sorted(THEMES))
def test_the_playground_is_signed_beside_its_title(name, tmp_path, app):
    w = playground(tmp_path, THEMES[name])
    try:
        assert w.by.text() == LAB and w.by.isVisible()
        title, by, place, tabs = at(w, w.title), at(w, w.by), at(w, w.place), at(w, w.pages)
        assert title[2] <= by[0] and by[2] <= place[0]  # after the title, before the case's place
        assert title[1] <= by[1] and by[3] <= title[3]  # on the title's line
        assert by[3] <= tabs[1]  # above the tabs: apart from every judge's name
        assert by[2] <= w.width()
    finally:
        w.close()


@pytest.mark.parametrize("name", sorted(THEMES))
def test_the_desk_is_signed_on_a_line_above_its_title(name, tmp_path, app):
    w = desk(tmp_path, THEMES[name])
    try:
        assert w.by.text() == f"The desk · {LAB}" and w.by.isVisible()
        assert at(w, w.by)[3] <= at(w, w.title)[1]
        assert LAB not in w.title.text()
        assert all(LAB not in value.text() for value in w.head.values())  # the judge's row says the judge, only
    finally:
        w.close()


def test_the_desk_stays_signed_when_the_target_is_switched(tmp_path, app):
    w = desk(tmp_path)
    try:
        w.choose(0)  # lays the page out again
        QApplication.processEvents()
        assert w.by.text() == f"The desk · {LAB}" and w.by.isVisible()
    finally:
        w.close()


def test_the_signature_is_words_in_the_soft_ink_and_no_link(tmp_path, app):
    w = playground(tmp_path, DUSK)
    try:
        assert w.by.objectName() == "by"
        assert f"QLabel#by {{ color: {DUSK.ink_soft};" in " ".join(w.styleSheet().split())
        assert "<" not in w.by.text() and not w.by.openExternalLinks()
    finally:
        w.close()


def test_a_theme_without_a_signature_shows_none(tmp_path, app):
    bare = replace(HOUSE, signature="")
    w = playground(tmp_path, bare)
    try:
        assert not w.by.isVisible()
    finally:
        w.close()
    other = tmp_path / "desk"
    other.mkdir()
    k = desk(other, bare)
    try:
        assert k.by.text() == "The desk"
    finally:
        k.close()


def test_a_chart_carries_no_signature(tmp_path, app):
    w = desk(tmp_path)
    try:
        ex, case = w.view.explanation, w.view.spec.case
        for fig in (w.chart.figure, w.strip.figure, bars(ex, case), waterfall(ex, case)):
            assert "targeting" not in words(fig).lower()
    finally:
        w.close()
