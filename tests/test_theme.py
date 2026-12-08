"""One theme for every picture: the tokens, their contrast, and the caption a figure carries.

Nothing here needs matplotlib: the theme and the caption are part of the core.
"""

import re
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.estimators import Exact
from movedby.floor import Floors
from movedby.judges import Function
from movedby.report import caption
from movedby.run import explain
from movedby.target import P
from movedby.theme import DUSK, HOUSE, THEMES, Theme, contrast, dark

SRC = Path(__file__).parent.parent / "src" / "movedby"
HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")

# --- the tokens ---------------------------------------------------------------------------


def test_no_colour_is_written_outside_the_theme():
    found = {p.name: HEX.findall(p.read_text()) for p in SRC.rglob("*.py") if p.name != "theme.py"}
    assert {name: hits for name, hits in found.items() if hits} == {}


def test_the_house_theme_carries_the_house_tokens():
    assert (HOUSE.paper, HOUSE.ink, HOUSE.accent) == ("#fafafa", "#1a1a1a", "#2a5be6")
    assert HOUSE.font[0] == "Inter"
    assert HOUSE.display[0] == "Newsreader"


def test_contrast_is_the_ratio_of_the_two_luminances():
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast("#ffffff", "#000000") == pytest.approx(21.0)  # the order does not matter
    assert contrast("#777777", "#777777") == pytest.approx(1.0)


def test_the_themes_have_names():
    assert THEMES == {"house": HOUSE, "dusk": DUSK}


@pytest.mark.parametrize("name", sorted(THEMES))
def test_text_and_marks_can_be_read_on_what_they_lie_on(name):
    theme = THEMES[name]
    assert contrast(theme.ink, theme.paper) >= 7
    assert contrast(theme.ink_soft, theme.paper) >= 7
    assert contrast(theme.accent, theme.paper) >= 4.5
    # a bar lies on the paper or on the band of the line
    for mark in (theme.accent, theme.quiet):
        assert contrast(mark, theme.paper) >= 3
        assert contrast(mark, theme.ground) >= 3
    assert contrast(theme.ground, theme.paper) > 1.1  # the band can be told from the paper
    # a window also sets words on the ground: its note, a table's header, a tab that is not chosen
    assert contrast(theme.ink, theme.ground) >= 7
    assert contrast(theme.ink_soft, theme.ground) >= 4.5
    assert contrast(theme.hairline, theme.paper) >= 1.5  # a field's border can be seen


def test_dusk_is_dark_and_a_long_way_from_black():
    assert dark(DUSK) and not dark(HOUSE)
    assert contrast(DUSK.paper, "#000000") >= 1.6  # slate, not night: a black window's paper is under 1.3
    assert contrast(DUSK.ink, DUSK.paper) <= 12  # and its words are not white on black (that would be near 21)
    assert (DUSK.font, DUSK.display) == (HOUSE.font, HOUSE.display)


def test_a_theme_is_a_value_and_another_is_one_field_away():
    with pytest.raises(FrozenInstanceError):
        HOUSE.accent = "#000000"  # type: ignore[misc]
    mine = replace(HOUSE, accent="#b85c41")
    assert (mine.accent, mine.paper) == ("#b85c41", HOUSE.paper)
    assert isinstance(mine, Theme)


# --- the caption ----------------------------------------------------------------------------

HEADS = ["Yields rise", "Fed holds", "Bonds slide", "Tech rallies"]
CASE = Case({"headlines": HEADS}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(4)),
            {"against": {"type": "noul"}})
WEIGHT = {"Yields rise": 0.35, "Fed holds": -0.08, "Bonds slide": 0.25, "Tech rallies": 0.0}


def judge(state, questions):
    return {"against": NoulAnswer(0.1 + sum(WEIGHT[h] for h in state["headlines"]))}


@pytest.fixture
def moved(tmp_path):
    return explain(Function(judge), CASE, P("against"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05,
                   pay=True).value


def test_a_reading_that_names_facts_says_how_many_which_and_the_line(moved):
    text = caption(moved)
    assert text.startswith("3 facts clear the line of 0.05: h0, h2, h1.")
    assert "The line is the stated one." in text


def test_one_fact_is_singular(moved):
    one = replace(moved, reading=replace(moved.reading, carries=moved.reading.carries[:1], holds_back=()))
    assert caption(one).startswith("1 fact clears the line of 0.05: h0.")


def test_more_than_four_named_facts_are_counted_not_listed(moved):
    many = tuple((f"f{i}", 0.2) for i in range(6))
    text = caption(replace(moved, reading=replace(moved.reading, carries=many, holds_back=())))
    assert text.startswith("6 facts clear the line of 0.05: f0, f1, f2, f3 and 2 more.")


def test_when_order_set_the_line_the_caption_says_by_how_much(moved):
    floors = Floors(repeats=(0.42,) * 5, shuffles=(0.30, 0.54))
    by_order = replace(moved, floors=floors, reading=replace(moved.reading, line=floors.order_floor))
    assert "Order alone moves this answer by 0.12, which sets the line." in caption(by_order)


def test_when_the_judges_noise_set_the_line_the_caption_says_so(moved):
    floors = Floors(repeats=(0.40, 0.50, 0.45, 0.55, 0.35), shuffles=(0.45,))
    assert floors.noise_line > floors.order_floor
    noisy = replace(moved, floors=floors, reading=replace(moved.reading, line=floors.noise_line))
    assert "The judge's own noise sets the line." in caption(noisy)


@pytest.mark.parametrize(("word", "says"), [
    ("saturated", "No fact is named: the answer is at the same edge of the scale with no fact (0.10) and with "
                  "every fact (0.62)."),
    ("flat", "No fact is named: from no fact to every fact the answer moves by 0.52, less than the line of 0.05."),
    ("below the order floor", "No fact is named: the facts together move the answer by 0.52, and their order "
                              "alone moves it by 0.00."),
    ("hidden", "No single fact clears the line of 0.05, although the facts together move the answer by 0.52."),
])
def test_a_reading_that_names_nothing_says_why(moved, word, says):
    nothing = replace(moved, reading=replace(moved.reading, word=word, carries=(), holds_back=()))
    assert caption(nothing).startswith(says)


def test_a_caption_is_one_line_of_plain_words(moved):
    assert "\n" not in caption(moved)
    assert caption(moved).endswith(".")
