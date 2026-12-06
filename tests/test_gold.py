"""The gold tutorial: two cases, a judge you can read, and plans that quote before they pay.

Sockets are disabled here, so nothing in this file can reach a provider.
"""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

from movedby import Explanation
from movedby.case import validate
from movedby.judges import Decisions, Kairos, TypeSafe
from movedby.result import Ok
from movedby.run import Quote
from movedby.target import Choice, Loss

TUTORIAL = Path(__file__).parent.parent / "tutorial"
LIVE = TUTORIAL / "data" / "gold-2026-12-02.json"
BACK = TUTORIAL / "data" / "gold-2026-11-05.json"


@pytest.fixture
def gold(tmp_path, monkeypatch):
    """The tutorial's module, writing to a ledger of its own so that no test can change the shipped one."""
    spec = importlib.util.spec_from_file_location("gold_tutorial", TUTORIAL / "gold.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "LEDGER", tmp_path / "gold.ledger.jsonl")
    yield module
    sys.modules.pop(spec.name, None)


# --- the data ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", [LIVE, BACK], ids=["live", "back"])
def test_no_price_series_ships_and_every_item_names_its_source(path):
    data = json.loads(path.read_text())
    assert "closes" not in data
    assert not any(isinstance(v, list) and v and isinstance(v[0], dict) and "close" in v[0] for v in data.values())
    assert data["tape"].startswith("Gold (XAU/USD) closed at $") and data["last_close"] in data["tape"]
    assert "Twelve Data" in data["note"]
    assert all(n["source"].startswith("https://") for n in data["news"])
    assert all(n["date"] <= data["as_of"] for n in data["news"])  # nothing from after the day of the case
    assert len({n["id"] for n in data["news"]}) == len(data["news"])


def test_the_earlier_case_says_that_it_was_written_with_the_end_known_and_what_the_end_was():
    data = json.loads(BACK.read_text())
    assert "end already known" in data["note"]
    assert data["outcome"] == {"date": "2026-11-16", "close": 3864.44, "change_pct": -6.1, "direction": "fall"}


# --- the cases --------------------------------------------------------------------------


def test_the_live_case_has_ten_news_items_newest_first_and_the_tape(gold):
    c = gold.case()
    assert c.players == ("ubs-dec", "ism", "odds", "hormuz", "dollar", "specs", "ubs-nov", "waller", "goldman",
                         "central-banks", "tape")
    assert [n["date"] for n in c.state["news"]] == sorted((n["date"] for n in c.state["news"]), reverse=True)
    assert set(c.state["news"][0]) == {"date", "text"}  # a judge is not sent ids or sources
    assert isinstance(validate(c), Ok)


def test_the_earlier_case_has_five_news_items_and_the_tape(gold):
    c = gold.case("back")
    assert c.players == ("goldman", "odds", "funds", "central-banks", "fed-hike", "tape")
    assert "2026-11-16" in c.questions["direction"]["instructions"]
    assert isinstance(validate(c), Ok)


def test_the_live_case_with_stories_groups_the_banks_the_fed_and_the_holders(gold):
    c = gold.case(stories=True)
    assert c.stories == (("ubs-dec", "ubs-nov", "goldman"), ("ism", "odds", "dollar", "waller"),
                         ("specs", "central-banks"))
    assert isinstance(validate(c), Ok)


# --- the judge you can read ---------------------------------------------------------------


def test_the_rule_judge_is_read_as_the_tutorial_records_it(gold):
    ex = gold.run_rule().value
    R = gold.RECORD["rule"]
    assert (round(ex.attribution.none, 3), round(ex.attribution.full, 3)) == R["ends"]
    assert all(gold.near(ex.attribution.values[k], R["shapley"].get(k, 0.0)) for k in gold.case().players)
    assert all(gold.near(ex.attribution.loo[k], R["loo"].get(k, 0.0)) for k in gold.case().players)
    assert gold.near(ex.attribution.gap, 0.0)


def test_three_banks_that_each_suffice_are_hidden_from_leave_one_out(gold):
    ex = gold.run_rule().value
    assert set(ex.reading.hidden_from_loo) >= {"ubs-dec", "ubs-nov", "goldman"}
    assert all(ex.attribution.loo[k] == 0 for k in ("ubs-dec", "ubs-nov", "goldman"))


def test_left_out_as_one_story_the_banks_show_their_whole_weight(gold):
    ex = gold.run_rule(stories=True).value
    assert gold.near(ex.attribution.values["ubs-dec+ubs-nov+goldman"], gold.RECORD["rule"]["banks"])


# --- the dial -----------------------------------------------------------------------------


def test_the_dial_as_published_is_the_live_state_and_a_planted_dose_changes_one_item_only(gold):
    live = gold.case().state
    assert gold.dial("as published").state == live
    for dose in ("planted: raised", "planted: slashed"):
        state = gold.dial(dose).state
        changed = [i for i, (a, b) in enumerate(zip(state["news"], live["news"], strict=True)) if a != b]
        assert changed == [0]
        assert state["news"][0]["date"] == live["news"][0]["date"]
        assert state["tape"] == live["tape"]
    assert gold.dial("as published").players == ("ubs-dec",)


def test_every_dose_that_is_not_the_published_one_is_named_as_planted(gold):
    assert [d for d in gold.DOSES if not d.startswith("planted")] == ["as published"]


# --- the plans quote before they pay ------------------------------------------------------


@pytest.mark.parametrize("judge", [TypeSafe(), Decisions(), Kairos()], ids=["jev", "decisions", "kairos"])
def test_without_pay_every_part_is_a_quote_and_the_parts_share_what_they_can(gold, judge):
    quotes = gold.quotes(judge)
    assert list(quotes) == list(gold.PARTS)
    assert all(isinstance(q, Quote) for q in quotes.values())
    new = gold.new_calls(judge)
    assert new == gold.RECORD["calls"][judge.name]
    assert sum(new.values()) == gold.RECORD["total"][judge.name]
    assert all(new[part] <= quotes[part].calls for part in gold.PARTS)  # a part never adds more than it asks
    assert not gold.LEDGER.exists()  # a quote writes nothing


def test_what_one_part_would_pay_the_next_does_not_pay_again(gold):
    # The story plan asks the live plan's requests and three more: each story left out at once.
    # The published dose is the live full state, and the dial's other end is the live state without
    # that item, which leave-one-out already asks.
    new = gold.new_calls(TypeSafe())
    assert new["the banks as one voice"] == 3
    assert new["the dial: as published"] == 0
    assert new["the dial: planted: raised"] == new["the dial: planted: slashed"] == 10


def test_the_script_without_pay_prints_the_quotes_and_calls_nothing(gold, capsys):
    assert gold.main(["--judge", "jev"]) == 0
    out = capsys.readouterr().out
    assert "Nothing was called" in out
    assert str(gold.RECORD["total"]["jev"]) in out
    assert not gold.LEDGER.exists()


def test_a_judge_that_is_not_one_of_the_three_is_refused(gold, capsys):
    assert gold.main(["--judge", "oracle"]) == 2
    assert "jev, decisions, kairos" in capsys.readouterr().out


# --- the paid answers, read from the shipped ledger with no call ----------------------------


@pytest.fixture
def paid(gold, tmp_path, monkeypatch):
    """The module reading a copy of the shipped ledger."""
    copy = tmp_path / "paid.ledger.jsonl"
    shutil.copy(TUTORIAL / "gold.ledger.jsonl", copy)
    monkeypatch.setattr(gold, "LEDGER", copy)
    return gold


PRICED = [TypeSafe(), Decisions()]
ASKED = [TypeSafe(), Decisions(), Kairos()]
NAMES = ["jev", "decisions", "kairos"]


@pytest.mark.parametrize("judge", ASKED, ids=NAMES)
def test_every_answer_the_notebook_needs_is_in_the_shipped_ledger(paid, judge):
    # Sockets are disabled. One changed byte of a state and its requests would be a quote to pay.
    for part in paid.PARTS:
        ex = paid.run(judge, part).value
        assert isinstance(ex, Explanation), f"{judge.name}, {part}: {ex}"
        assert ex.quote.calls == 0
        assert ex.models == (paid.RECORD["paid"]["models"][judge.name],)


@pytest.mark.parametrize("judge", ASKED, ids=NAMES)
@pytest.mark.parametrize("option", ["rise", "fall"])
def test_the_live_reading_is_the_recorded_one(paid, judge, option):
    R = paid.RECORD["paid"][judge.name][option]
    ex = paid.run(judge, "live", target=Choice("direction", option)).value
    assert (round(ex.attribution.none, 2), round(ex.attribution.full, 2)) == R["ends"]
    assert paid.near(ex.floors.order_floor, R["order_floor"])
    assert paid.near(ex.reading.line, R["line"])
    assert ex.reading.word == R["word"]
    assert tuple(k for k, _ in ex.reading.carries) == R["carries"]
    assert tuple(k for k, _ in ex.reading.holds_back) == R["holds_back"]


def test_decisions_never_leaves_zero_for_a_rise_whatever_it_is_given(paid):
    judge = Decisions()
    for part in paid.PARTS:
        ex = paid.run(judge, part).value
        assert ex.reading.word == "saturated"
        assert max(ex.attribution.none, ex.attribution.full, *ex.floors.repeats, *ex.floors.shuffles) <= 0.02


def test_decisions_moves_more_by_order_than_by_all_the_news_on_a_fall(paid):
    ex = paid.run(Decisions(), "live", target=paid.FALL).value
    assert len(set(ex.floors.repeats)) == 1  # the same request, the same answer, five times
    assert (min(ex.floors.shuffles), max(ex.floors.shuffles)) == (0.12, 0.84)
    assert ex.floors.order_floor >= abs(ex.attribution.full - ex.attribution.none)


@pytest.mark.parametrize("judge", ASKED, ids=NAMES)
def test_the_banks_as_one_voice_and_the_dial_are_the_recorded_ones(paid, judge):
    R = paid.RECORD["paid"][judge.name]
    story = paid.run(judge, "the banks as one voice").value
    assert paid.near(story.attribution.values[paid.BANKS], R["banks"])
    assert paid.near(story.reading.line, R["banks_line"])
    for dose in paid.DOSES:
        ex = paid.run(judge, f"the dial: {dose}").value
        assert paid.near(ex.attribution.none, R["dial"]["without"])
        assert (round(ex.attribution.full, 2), ex.reading.word) == R["dial"][dose]


def test_jev_follows_the_dial_down_when_the_bank_slashes_and_up_when_it_raises(paid):
    full = {dose: paid.run(TypeSafe(), f"the dial: {dose}").value.attribution.full for dose in paid.DOSES}
    assert full["planted: slashed"] < full["as published"] < full["planted: raised"]


@pytest.mark.parametrize("judge", ASKED, ids=NAMES)
def test_the_settled_case_is_the_recorded_one(paid, judge):
    R = paid.RECORD["paid"][judge.name]["back"]
    for option in ("rise", "fall", "flat"):
        ex = paid.run(judge, "four weeks earlier", target=Choice("direction", option)).value
        assert round(ex.attribution.full, 2) == R[option]
    fall = paid.run(judge, "four weeks earlier", target=paid.FALL).value
    assert (fall.reading.word, tuple(k for k, _ in fall.reading.carries)) == (R["word"], R["carries"])
    loss = paid.run(judge, "four weeks earlier", target=Loss(paid.FALL, 1.0)).value
    assert paid.near(loss.attribution.none, R["loss"][0]) and paid.near(loss.attribution.full, R["loss"][1])


def test_kairos_was_asked_its_whole_plan_once_and_no_call_failed(paid):
    rows = [json.loads(line) for line in paid.LEDGER.read_text().splitlines() if line.strip()]
    mine = [r for r in rows if r["judge"] == "kairos"]
    assert len(mine) == len({r["key"] for r in mine}) == paid.RECORD["total"]["kairos"] == 62
    assert not any(r["error"] for r in mine)
    assert {r["model"] for r in mine} == {paid.RECORD["paid"]["models"]["kairos"]}
    assert {r["at"][:10] for r in mine} == {paid.RECORD["paid"]["day"]["kairos"]}


def test_kairos_puts_the_fall_first_on_both_cases_and_the_rate_odds_are_its_largest_item(paid):
    for part in ("live", "four weeks earlier"):
        said = {o: paid.run(Kairos(), part, target=Choice("direction", o)).value for o in ("fall", "flat", "rise")}
        assert max(said, key=lambda o: said[o].attribution.full) == "fall"
        values = said["fall"].attribution.values
        assert max(values, key=lambda k: abs(values[k])) == "odds"


def test_left_out_alone_the_strait_and_the_central_banks_move_jev_and_kairos_in_opposite_directions(paid):
    jev = paid.run(TypeSafe(), "live", target=paid.FALL).value.attribution.loo
    kairos = paid.run(Kairos(), "live", target=paid.FALL).value.attribution.loo
    for item in ("hormuz", "central-banks"):
        assert jev[item] < -0.05 and kairos[item] > 0.05  # like for like: each fact left out alone


def test_show_prints_a_quote_as_not_paid_yet_and_an_explanation_as_its_report(gold, capsys):
    gold.show(gold.run(TypeSafe()), gold.case())
    assert "not paid yet" in capsys.readouterr().out
    rule = gold.run_rule()
    assert isinstance(rule.value, Explanation)
    gold.show(rule, gold.case())
    assert "central-banks" in capsys.readouterr().out


@pytest.mark.parametrize("name", NAMES)
def test_with_the_shipped_ledger_the_script_says_that_nothing_is_left_to_ask(paid, capsys, name):
    assert paid.main(["--judge", name]) == 0
    out = capsys.readouterr().out
    assert out.count("all in the ledger") == len(paid.PARTS)
    assert "to ask" not in out


def test_without_a_ledger_the_script_says_how_many_calls_each_part_would_ask(gold, capsys):
    assert gold.main(["--judge", "jev"]) == 0
    out = capsys.readouterr().out
    assert "179 to ask" in out  # the live part on its own
    assert "all in the ledger" not in out
