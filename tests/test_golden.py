"""betlab101's planted control, reproduced from its 96 stored answers without a call.

The expected numbers are betlab101's `RECORD_B2` (kit.py), at its two-decimal rounding.
"""

import json
from pathlib import Path

import pytest

from movedby.estimators import Exact, attribute, leave_one_out, shapley, steps

HERE = Path(__file__).parent / "golden"
JUDGES = ("jev", "decisions")
PLAYERS = ("1", "2", "3", "4")

RECORD_B2 = {
    "rows": 96,
    "ends": {
        "single": {"jev": (0.38, 0.98), "decisions": (0.5, 1.0)},
        "irrelevant": {"jev": (0.3, 0.51), "decisions": (0.5, 0.58)},
        "twin": {"jev": (0.41, 0.98), "decisions": (0.5, 1.0)},
    },
    "twin_loo": {"jev": {3: 0.0, 4: -0.01}, "decisions": {3: 0.01, 4: 0.0}},
    "twin_shapley": {"jev": {3: 0.27, 4: 0.26}, "decisions": {3: 0.28, 4: 0.27}},
    "marked_shapley": {
        "single": {"jev": 0.54, "decisions": 0.49},
        "irrelevant": {"jev": -0.04, "decisions": -0.01},
    },
    "handed_out": {"loo": 0.31, "shapley": 0.08},
    "football_steps": {
        "jev": [-0.06, -0.02, -0.05, -0.06, -0.04, -0.02, -0.01, -0.02],
        "decisions": [0.0, 0.0, 0.0, 0.07, 0.0, -0.2, -0.05, 0.01],
    },
}


def rows():
    return [json.loads(line) for line in (HERE / "control-2026-11-21.jsonl").read_text().splitlines()]


def game(case, judge):
    """One case and judge as a game: coalition of headline ids -> the judge's answer."""
    mine = (r for r in rows() if r["event"] == case and r["arm"] == judge)
    return {frozenset(str(i) for i in r["subset"]): r["p"] for r in mine}


def r2(x):
    return round(x + 0.0, 2)  # + 0.0 turns -0.0 into 0.0


def test_the_fixture_is_whole():
    all_rows = rows()
    assert len(all_rows) == RECORD_B2["rows"]
    assert all(r["error"] is None for r in all_rows)
    assert {r["model"] for r in all_rows} == {"jev-1.14.0", "gpt-6-luna"}
    for case in RECORD_B2["ends"]:
        for judge in JUDGES:
            assert len(game(case, judge)) == 16


@pytest.mark.parametrize("case", list(RECORD_B2["ends"]))
@pytest.mark.parametrize("judge", JUDGES)
def test_both_ends(case, judge):
    got = attribute(Exact(), PLAYERS, game(case, judge))
    assert (got.none, got.full) == RECORD_B2["ends"][case][judge]


@pytest.mark.parametrize("judge", JUDGES)
def test_the_twins_hide_from_leave_one_out_and_not_from_shapley(judge):
    v = game("twin", judge)
    loo, phi = leave_one_out(PLAYERS, v), shapley(PLAYERS, v)
    assert {int(p): r2(loo[p]) for p in ("3", "4")} == RECORD_B2["twin_loo"][judge]
    assert {int(p): r2(phi[p]) for p in ("3", "4")} == RECORD_B2["twin_shapley"][judge]


@pytest.mark.parametrize("case", ["single", "irrelevant"])
@pytest.mark.parametrize("judge", JUDGES)
def test_the_marked_headline(case, judge):
    assert r2(shapley(PLAYERS, game(case, judge))["4"]) == RECORD_B2["marked_shapley"][case][judge]


def test_leave_one_out_hands_out_more_than_the_move_and_shapley_exactly_the_move():
    got = attribute(Exact(), PLAYERS, game("irrelevant", "decisions"))
    assert r2(sum(got.loo.values())) == RECORD_B2["handed_out"]["loo"]
    assert r2(sum(got.values.values())) == RECORD_B2["handed_out"]["shapley"]
    assert abs(got.gap) < 1e-12


@pytest.mark.parametrize("judge", JUDGES)
def test_every_step_of_the_football_headline(judge):
    every_step = steps("4", PLAYERS, game("irrelevant", judge))
    ordered = sorted(every_step, key=lambda s: (len(s), sorted(int(i) for i in s)))
    assert [r2(every_step[s]) for s in ordered] == RECORD_B2["football_steps"][judge]
