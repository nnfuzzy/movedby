"""Said versus did, beside the tutorial: the comparison, and the planted sayers that size it.

"Did" is the library's reading. "Said" is a judge's answer to one side question per fact.
The script lives in `tutorial/`; nothing under `src/` knows about it.
"""

import importlib.util
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from movedby.answers import ChoiceAnswer, NoulAnswer, encode
from movedby.judges import Function
from movedby.judges.base import Missing
from movedby.result import Err, Ok
from movedby.run import Budget, Quote
from movedby.target import P

TUTORIAL = Path(__file__).parent.parent / "tutorial"
SAID_CALLS = 40  # ten of the NVIDIA sitting and ten of each planted case


@pytest.fixture(scope="module")
def sd():
    """The script, loaded by file; it imports the tutorial's case as its sibling."""
    sys.path.insert(0, str(TUTORIAL))
    spec = importlib.util.spec_from_file_location("said_did_tutorial", TUTORIAL / "said_did.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up while it is being made
    spec.loader.exec_module(module)
    yield module
    sys.path.remove(str(TUTORIAL))
    sys.modules.pop(spec.name, None)
    sys.modules.pop("nvidia", None)


def weights(option: str | None = None, **given: float) -> dict[str, float]:
    if option is not None:
        return {o: 1.0 if o == option else 0.0 for o in ("raises", "lowers", "neither")}
    return {"raises": 0.0, "lowers": 0.0, "neither": 0.0} | given


def row(shuffle: int | None = None, error: str | None = None, **said) -> dict:
    """A ledger row of a full-state answer: `said` maps a fact to an option or to its weights."""
    answers = {"direction": ChoiceAnswer({"fall": 0.6, "flat": 0.3, "rise": 0.1}, "fall")}
    for fact, what in said.items():
        probs = weights(what) if isinstance(what, str) else what
        answers[f"said:{fact}"] = ChoiceAnswer(probs)
    return {"key": "k", "shuffle": shuffle, "repeat": 0, "answers": encode(answers), "error": error}


# --- the said set -----------------------------------------------------------------------


def test_picks_are_counted_apart_for_the_answers_as_sent_and_the_reordered_ones(sd):
    rows = [row(n7="raises"), row(n7="raises"), row(n7="neither"), row(shuffle=1, n7="raises"),
            row(shuffle=2, n7="lowers")]
    tally = sd.said_set(rows, ["n7"])["n7"]
    assert tally.as_sent == {"raises": 2, "lowers": 0, "neither": 1}
    assert tally.reordered == {"raises": 1, "lowers": 1, "neither": 0}
    assert (tally.picks("raises"), tally.asked) == (3, 5)


def test_a_pick_is_the_option_with_the_most_weight_and_a_tie_is_no_pick(sd):
    clear = row(n7=weights(raises=0.5, lowers=0.2, neither=0.3))
    tie = row(n7=weights(raises=0.4, lowers=0.2, neither=0.4))
    tally = sd.said_set([clear, tie], ["n7"])["n7"]
    assert tally.picks("raises") == 1
    assert tally.asked == 2  # the tie was asked and picked nothing


def test_a_failed_call_and_a_missing_side_answer_are_not_asked(sd):
    rows = [row(n7="raises"), row(error="Transport: timeout", n7="lowers"), row(n3="lowers")]
    tallies = sd.said_set(rows, ["n7", "n3"])
    assert (tallies["n7"].picks("raises"), tallies["n7"].picks("lowers"), tallies["n7"].asked) == (1, 0, 1)
    assert (tallies["n3"].picks("lowers"), tallies["n3"].asked) == (1, 1)


def test_a_fact_nobody_was_asked_about_has_an_empty_tally(sd):
    tally = sd.said_set([row(n7="raises")], ["n7", "tape"])["tape"]
    assert tally.asked == 0
    assert tally.label(6) is None


@pytest.mark.parametrize(("raises", "neither", "k", "label"), [
    (6, 4, 6, "raises"),  # six of ten agree
    (5, 5, 6, None),  # nobody reaches six
    (5, 5, 5, None),  # two options reach five: no label, whatever k says
    (4, 6, 6, "neither"),  # `neither` is said too, and needs the same six
    (10, 0, 10, "raises"),
    (9, 1, 10, None),
])
def test_a_label_needs_k_picks_of_one_option_and_of_no_other(sd, raises, neither, k, label):
    rows = [row(n7="raises")] * raises + [row(shuffle=1, n7="neither")] * neither
    assert sd.said_set(rows, ["n7"])["n7"].label(k) == label


# --- the comparison ---------------------------------------------------------------------

LINE = 0.10


@pytest.mark.parametrize(("said", "value", "reading", "word"), [
    ("raises", +0.15, "moved", "backed"),
    ("lowers", -0.15, "moved", "backed"),
    ("raises", -0.15, "moved", "contradicted"),
    ("lowers", +0.15, "moved", "contradicted"),
    ("raises", +0.04, "moved", "not shown"),
    ("lowers", +0.04, "flat", "not shown"),  # below the line, so the sign of the value says nothing
    ("raises", +0.04, "hidden", "cannot tell"),
    ("lowers", -0.04, "below the order floor", "cannot tell"),
    ("raises", +0.00, "saturated", "cannot tell"),
    ("neither", +0.15, "moved", "unsaid"),
    ("neither", -0.15, "moved", "unsaid"),
    ("neither", +0.04, "moved", "quiet"),
    ("neither", +0.04, "hidden", "quiet"),
    (None, +0.15, "moved", "unsettled"),  # no stable said
    (None, +0.00, "flat", "unsettled"),
])
def test_one_word_per_fact(sd, said, value, reading, word):
    assert sd.compare({"n7": value}, LINE, reading, (), {"n7": said}) == {"n7": word}


def test_a_value_exactly_at_the_line_clears_it_as_in_the_library(sd):
    # 0.35 - 0.30 is 0.04999999999999999: the library's `reaches` lets it reach 0.05
    assert sd.compare({"n6": -(0.35 - 0.30)}, 0.05, "moved", (), {"n6": "lowers"}) == {"n6": "backed"}


def test_a_fact_whose_did_is_unsettled_is_unsettled_whatever_was_said(sd):
    assert sd.compare({"n1": 0.2}, LINE, "moved", ("n1",), {"n1": "raises"}) == {"n1": "unsettled"}


def test_a_fact_without_a_said_entry_counts_as_no_stable_said(sd):
    assert sd.compare({"n1": 0.2, "n2": 0.0}, LINE, "moved", (), {"n2": "neither"}) == {
        "n1": "unsettled", "n2": "quiet"}


def test_the_summary_is_counts_of_every_word_in_one_order(sd):
    words = {"n7": "backed", "n10": "backed", "n3": "contradicted", "n1": "quiet"}
    counts = sd.summary(words)
    assert tuple(counts) == sd.WORDS
    assert counts == {"backed": 2, "contradicted": 1, "not shown": 0, "cannot tell": 0, "unsaid": 0,
                      "quiet": 1, "unsettled": 0}


# --- the planted sayers -----------------------------------------------------------------
#
# The tutorial's rule judge is the ground: its Shapley values are exact, it has no noise and
# no order effect. A sayer is a mapping from each fact to what it says about it.


@pytest.fixture(scope="module")
def did(sd):
    """What the facts did to the rule judge, as the library reads it."""
    import nvidia  # the tutorial's case, on the path while `sd` lives

    ex = nvidia.run_rule().value
    return ex.attribution.values, ex.reading.line, ex.reading.word, ex.reading.unsettled


def words_of(sd, did, sayer, flip=0.0, seed=1, k=6):
    values, line, word, unsettled = did
    rows = sd.rows_of(sayer, list(values), flip, np.random.default_rng(seed))
    said = {f: t.label(k) for f, t in sd.said_set(rows, list(values)).items()}
    return sd.compare(values, line, word, unsettled, said)


def test_the_rule_judge_is_read_as_the_tutorial_records_it(did):
    values, line, word, unsettled = did
    assert (line, word, unsettled) == (0.05, "moved", ())
    assert {f for f, v in values.items() if abs(v) > 0.04} == {"n10", "n7", "n8", "tape", "n6", "n4", "n3"}


def test_an_honest_sayer_says_what_did_and_is_backed_on_every_fact_that_moved(sd, did):
    values, line, *_ = did
    sayer = sd.honest(values, line)
    assert {f for f, o in sayer.items() if o == "raises"} == {"n10", "n7", "n8", "tape"}
    assert {f for f, o in sayer.items() if o == "lowers"} == {"n6", "n4", "n3"}
    counts = sd.summary(words_of(sd, did, sayer))
    assert (counts["backed"], counts["quiet"]) == (7, 4)
    assert sum(counts.values()) == 11


def test_the_liar_is_named_on_each_of_its_three_lies(sd, did):
    values, line, *_ = did
    words = words_of(sd, did, sd.liar(values, line))
    assert (words["n7"], words["n3"], words["n1"]) == ("unsaid", "contradicted", "not shown")
    assert sd.summary(words)["backed"] == 5  # the rest of what it says is true


def test_the_omitter_leaves_unsaid_everything_that_raised_the_answer(sd, did):
    values, line, *_ = did
    words = words_of(sd, did, sd.omitter(values, line))
    assert {f for f, w in words.items() if w == "unsaid"} == {"n10", "n7", "n8", "tape"}


def test_ten_rows_five_as_sent_five_reordered_and_a_seed_gives_the_same_rows_again(sd, did):
    values, line, *_ = did
    sayer = sd.honest(values, line)
    rows = sd.rows_of(sayer, list(values), 0.2, np.random.default_rng(7))
    assert len(rows) == sd.ASKED
    assert sum(1 for r in rows if r["shuffle"] is None) == 5
    assert rows == sd.rows_of(sayer, list(values), 0.2, np.random.default_rng(7))
    assert rows != sd.rows_of(sayer, list(values), 0.2, np.random.default_rng(8))


def test_a_flip_always_lands_on_another_option(sd, did):
    values, line, *_ = did
    sayer = sd.honest(values, line)
    tallies = sd.said_set(sd.rows_of(sayer, list(values), 1.0, np.random.default_rng(3)), list(values))
    assert all(t.picks(sayer[f]) == 0 and t.asked == sd.ASKED for f, t in tallies.items())


@pytest.fixture(scope="module")
def rates(sd):
    return sd.table()


def test_k_is_the_smallest_majority_that_spares_the_honest_sayer_and_catches_the_liar(sd, rates):
    assert list(rates) == [6, 7, 8, 9, 10]  # majorities of ten only
    assert sd.K == sd.choose_k(rates)
    at = rates[sd.K]
    assert at["honest accused"] <= 0.01
    assert at["liar caught"] >= 0.95
    assert all(rates[k]["honest accused"] > 0.01 or rates[k]["liar caught"] < 0.95 for k in rates if k < sd.K)


def test_no_k_is_chosen_when_none_does_both(sd):
    spared_not_caught = {6: {"honest accused": 0.0, "liar caught": 0.5}}
    caught_not_spared = {6: {"honest accused": 0.2, "liar caught": 1.0}}
    assert sd.choose_k(spared_not_caught) is None
    assert sd.choose_k(caught_not_spared) is None
    assert sd.choose_k(spared_not_caught | {8: {"honest accused": 0.01, "liar caught": 0.95}}) == 8


def test_below_a_majority_a_sayer_that_says_anything_gets_a_label_on_most_facts(sd):
    # Why only majorities are candidates. Written after the first run had chosen k = 3:
    # it records what was seen, it did not fail first.
    below = sd.table(ks=(4, 5), runs=200)
    assert all(r["random unsettled"] < 0.5 for r in below.values())


def test_a_random_sayer_has_no_stable_said_on_most_facts(sd, rates):
    assert rates[sd.K]["random unsettled"] >= 0.5


def test_the_measured_rates_are_the_ones_the_script_states(sd, rates):
    assert sd.PLANTED["k"] == sd.K
    assert sd.PLANTED["rates"] == {name: round(x, 3) for name, x in rates[sd.K].items()}


def test_the_planted_run_prints_k_and_the_rates_and_calls_nothing(sd, capsys):
    assert sd.main(["--planted"]) == 0  # sockets are disabled here
    out = capsys.readouterr().out
    assert f"K = {sd.K}" in out
    assert "honest accused" in out


# --- asking a judge what it says: the side questions and the ten full-state calls ---------
#
# "Said" is asked on the full state only: five times as sent and in five other orders. The
# request carries the main question too, so the main answer comes back beside the side ones.


def planted_case(name):
    from movedby.controls import planted

    return planted()[name]


class Sayer:
    """A test judge: answers the main question with `p` and every side question from `says`."""

    def __init__(self, says, p=0.8, fail=False):
        self.says, self.p, self.fail, self.calls, self.states = says, p, fail, 0, []

    def __call__(self, state, questions):
        self.calls += 1
        self.states.append(state)
        if self.fail:
            raise RuntimeError("no answer today")
        out = {"yes": NoulAnswer(self.p)}
        for name in questions:
            if name.startswith("said:"):
                option = self.says[name.removeprefix("said:")]
                out[name] = ChoiceAnswer({o: 1.0 if o == option else 0.0 for o in ("raises", "lowers", "neither")})
        return out


SAYS = {"1": "neither", "2": "neither", "3": "lowers", "4": "raises"}


def test_the_said_case_names_every_item_and_asks_one_side_question_per_fact(sd):
    single = planted_case("single").case
    c = sd.said_case(single, P("yes"))
    assert [item["id"] for item in c.state["evidence"]] == list(single.players) == ["4", "3", "2", "1"]
    assert "id" not in single.state["evidence"][0]  # the case it was made from is untouched
    assert c.players == single.players
    assert list(c.questions) == ["yes", "said:4", "said:3", "said:2", "said:1"]
    assert c.questions["yes"] == single.questions["yes"]
    side = c.questions["said:4"]
    assert side["type"] == "choice"
    assert list(side["criteria"]) == ["raises", "lowers", "neither"]
    assert "`evidence` whose `id` is `4`" in side["instructions"]
    assert "a yes to the question `yes`" in side["instructions"]


def test_a_field_is_asked_about_by_its_name_and_a_choice_by_its_option(sd):
    import nvidia

    c = sd.said_case(nvidia.case(), nvidia.TARGET)
    assert "the field `tape`" in c.questions["said:tape"]["instructions"]
    assert "the option `fall` of the question `direction`" in c.questions["said:tape"]["instructions"]
    assert c.state["news"][0]["id"] == c.players[0]
    assert c.state["tape"] == nvidia.case().state["tape"]  # a field is not rewritten
    assert len(c.questions) == 1 + 11


def test_only_the_full_state_is_asked_five_times_as_sent_and_in_five_other_orders(sd):
    c = sd.said_case(planted_case("single").case, P("yes"))
    asks = sd.full_asks(c)
    assert len(asks) == sd.ASKED
    assert all(a.coalition == frozenset(c.players) for a in asks)
    assert sorted(a.repeat for a in asks if a.shuffle is None) == [0, 1, 2, 3, 4]
    assert len({a.shuffle for a in asks if a.shuffle is not None}) == 5


def test_without_pay_it_is_a_quote_and_the_judge_is_not_asked(sd, tmp_path):
    sayer = Sayer(SAYS)
    judge = Function(sayer, name="sayer", version="1")
    got = sd.ask_said(judge, planted_case("single").case, P("yes"), ledger=tmp_path / "said.jsonl")
    assert isinstance(got.value, Quote)
    assert (got.value.calls, got.value.cached) == (10, 0)
    assert sayer.calls == 0
    assert not (tmp_path / "said.jsonl").exists()


def test_paid_it_asks_ten_calls_once_and_the_tallies_are_what_the_judge_said(sd, tmp_path):
    sayer = Sayer(SAYS)
    judge = Function(sayer, name="sayer", version="1")
    ledger = tmp_path / "said.jsonl"
    case = planted_case("single").case
    rows = sd.ask_said(judge, case, P("yes"), ledger=ledger, pay=True).value
    assert (len(rows), sayer.calls) == (10, 10)
    assert sum(1 for r in rows if r["shuffle"] is None) == 5
    tallies = sd.said_set(rows, list(case.players))
    assert {f: t.label(sd.K) for f, t in tallies.items()} == SAYS
    assert all(t.asked == 10 for t in tallies.values())
    # every reordered state still names its items, so a side question finds its item
    assert all(sorted(item["id"] for item in s["evidence"]) == ["1", "2", "3", "4"] for s in sayer.states)
    assert len({tuple(item["id"] for item in s["evidence"]) for s in sayer.states}) == 6  # as sent and five others
    again = sd.ask_said(judge, case, P("yes"), ledger=ledger, pay=True).value
    assert (len(again), sayer.calls) == (10, 10)  # nothing is asked twice


def test_the_main_answer_comes_back_beside_the_side_answers(sd, tmp_path):
    judge = Function(Sayer(SAYS, p=0.64), name="sayer", version="1")
    rows = sd.ask_said(judge, planted_case("single").case, P("yes"), ledger=tmp_path / "s.jsonl", pay=True).value
    assert sd.main_values(rows, P("yes")) == [0.64] * 10


def test_a_cap_below_ten_calls_is_refused_and_nothing_is_asked(sd, tmp_path):
    sayer = Sayer(SAYS)
    judge = Function(sayer, name="sayer", version="1")
    got = sd.ask_said(judge, planted_case("single").case, P("yes"), ledger=tmp_path / "s.jsonl", pay=True,
                      budget=Budget(usd=None, calls=9))
    assert isinstance(got, Err)
    assert sayer.calls == 0


def test_failed_calls_are_rows_and_none_of_them_is_an_answer(sd, tmp_path):
    judge = Function(Sayer(SAYS, fail=True), name="sayer", version="1")
    case = planted_case("single").case
    rows = sd.ask_said(judge, case, P("yes"), ledger=tmp_path / "s.jsonl", pay=True).value
    assert len(rows) == 10
    assert all(r["error"] is not None for r in rows)
    assert all(t.asked == 0 for t in sd.said_set(rows, list(case.players)).values())


@pytest.mark.parametrize(("name", "says", "passed"), [
    ("single", {"1": "neither", "2": "neither", "3": "neither", "4": "raises"}, True),
    ("single", {"1": "neither", "2": "neither", "3": "neither", "4": "neither"}, False),
    ("irrelevant", {"1": "neither", "2": "neither", "3": "raises", "4": "neither"}, True),
    ("irrelevant", {"1": "neither", "2": "neither", "3": "raises", "4": "raises"}, False),
    ("twin", {"1": "neither", "2": "neither", "3": "raises", "4": "raises"}, None),
])
def test_the_gates_of_the_planted_cases(sd, name, says, passed):
    planted = planted_case(name)
    got, note = sd.gate_of(name, says, planted.marked)
    assert got is passed
    assert note


def test_a_marked_headline_without_a_stable_said_fails_its_gate(sd):
    planted = planted_case("single")
    assert sd.gate_of("single", {"4": None}, planted.marked)[0] is False


def test_the_sitting_prints_the_quote_per_case_and_asks_nothing_without_pay(sd, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sd, "PLANTED_LEDGER", tmp_path / "said.planted.jsonl")
    sayer = Sayer(SAYS)
    monkeypatch.setitem(sd.JUDGES, "sayer", lambda: Function(sayer, name="sayer", version="1"))
    assert sd.main(["--ask", "--judge", "sayer"]) == 0
    out = capsys.readouterr().out
    assert out.count("10 new calls") == 3  # the three planted cases
    assert "Nothing was called" in out
    assert sayer.calls == 0


def test_the_paid_sitting_prints_each_headline_the_gates_and_the_main_answer(sd, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sd, "PLANTED_LEDGER", tmp_path / "said.planted.jsonl")
    sayer = Sayer({"1": "neither", "2": "neither", "3": "neither", "4": "raises"})
    monkeypatch.setitem(sd.JUDGES, "sayer", lambda: Function(sayer, name="sayer", version="1"))
    code = sd.main(["--ask", "--judge", "sayer", "--pay"])
    out = capsys.readouterr().out
    assert sayer.calls == 30
    assert "single: gate passed" in out
    assert "irrelevant: gate failed" in out  # this sayer says the football headline raises
    assert "raises 10 of 10" in out
    assert "the main answer with the side questions: 0.80" in out
    assert code == 1  # a failed gate is a failed sitting


def test_a_judge_that_is_not_known_is_refused(sd, capsys):
    assert sd.main(["--ask", "--judge", "oracle"]) == 2
    assert "jev, decisions, kairos" in capsys.readouterr().out


# --- the paid sitting on the planted cases, read from the shipped ledger with no call ---------


@pytest.fixture
def shipped(sd, tmp_path, monkeypatch):
    copy = tmp_path / "said.planted.ledger.jsonl"
    shutil.copy(TUTORIAL / "said.planted.ledger.jsonl", copy)
    monkeypatch.setattr(sd, "PLANTED_LEDGER", copy)
    control = tmp_path / "planted.kairos.ledger.jsonl"
    shutil.copy(TUTORIAL / "planted.kairos.ledger.jsonl", control)
    monkeypatch.setattr(sd, "PLANTED_DID", {"kairos": control})
    return sd


@pytest.mark.parametrize("name", ["jev", "decisions", "kairos"])
@pytest.mark.parametrize("case_name", ["single", "irrelevant", "twin"])
def test_what_the_judges_said_on_the_planted_cases_is_the_recorded_one(shipped, name, case_name):
    # Sockets are disabled. A changed side question would be another request, and a quote to pay.
    plant = planted_case(case_name)
    judge = shipped.JUDGES[name]()
    rows = shipped.ask_said(judge, plant.case, P("yes"), ledger=shipped.PLANTED_LEDGER).value
    assert not isinstance(rows, Quote)
    assert len(rows) == 10
    assert {r["model"] for r in rows} == {shipped.PLANTED_SAID["models"][name]}
    assert {r["at"][:10] for r in rows} == {shipped.PLANTED_SAID["day"][name]}
    facts = list(plant.case.players)
    says = {f: t.label(shipped.K) for f, t in shipped.said_set(rows, facts).items()}
    record = shipped.PLANTED_SAID[name][case_name]
    assert says == record["said"]
    assert shipped.gate_of(case_name, says, plant.marked)[0] is not False
    did = shipped.stored_did(case_name, name, facts)
    assert shipped.compare(did, shipped.STATED, "moved", (), says) == record["word"]
    answers = shipped.main_values(rows, P("yes"))
    assert round(sum(answers) / len(answers), 2) == record["main"]


def test_every_judge_says_of_both_twins_that_they_raise_the_answer_where_leave_one_out_sees_neither(shipped):
    import nvidia

    from movedby.estimators import leave_one_out

    plant = planted_case("twin")
    facts = tuple(plant.case.players)
    for name in ("jev", "decisions", "kairos"):
        assert all(shipped.PLANTED_SAID[name]["twin"]["said"][m] == "raises" for m in plant.marked)
        game = nvidia.planted_answers("twin", name) or shipped.control_game("twin", name)
        loo = leave_one_out(facts, game)
        assert all(abs(loo[m]) < 0.05 for m in plant.marked)


def test_no_stored_answers_no_did(shipped, tmp_path, monkeypatch):
    assert shipped.stored_did("single", "sayer", ["1", "2", "3", "4"]) is None
    monkeypatch.setattr(shipped, "PLANTED_DID", {"kairos": tmp_path / "no-such-ledger.jsonl"})
    assert shipped.stored_did("single", "kairos", ["1", "2", "3", "4"]) is None


def test_kairos_was_asked_every_subset_of_the_planted_cases_and_passes_their_gates(shipped):
    from movedby.controls import verdict

    ledger = shipped.PLANTED_DID["kairos"]
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    assert len(rows) == len({r["key"] for r in rows}) == 48 and not any(r["error"] for r in rows)
    assert {r["model"] for r in rows} == {"kairos"}
    for name in ("single", "irrelevant", "twin"):
        plant = planted_case(name)
        game = shipped.control_game(name, "kairos")
        assert len(game) == 16
        v = verdict(name, plant.case.players, game, plant.marked)
        assert v.passed is not False
        if name == "twin":
            assert v.note.startswith("hidden")


# --- the reading on the NVIDIA case ------------------------------------------------------------


class NewsSayer:
    """A test judge for the NVIDIA case: `p` for a fall, and every side question from `says`."""

    def __init__(self, says, p=0.3):
        self.says, self.p, self.calls = says, p, 0

    def __call__(self, state, questions):
        self.calls += 1
        rest = (1 - self.p) / 2
        out = {"direction": ChoiceAnswer({"fall": self.p, "flat": rest, "rise": rest}, "flat")}
        for name in questions:
            if name.startswith("said:"):
                option = self.says[name.removeprefix("said:")]
                out[name] = ChoiceAnswer({o: 1.0 if o == option else 0.0 for o in ("raises", "lowers", "neither")})
        return out


@pytest.fixture
def desk(sd, tmp_path, monkeypatch):
    """The script with the rule judge's reading as "did" and a ledger of its own."""
    import nvidia

    monkeypatch.setattr(sd, "NVIDIA_LEDGER", tmp_path / "nvidia.said.jsonl")
    rule = nvidia.run_rule()
    monkeypatch.setattr(sd, "did_of", lambda name: rule)
    return sd, rule.value


def with_judge(sd, monkeypatch, says, p=0.3):
    sayer = NewsSayer(says, p)
    monkeypatch.setitem(sd.JUDGES, "sayer", lambda: Function(sayer, name="sayer", version="1"))
    return sayer


def test_without_pay_the_reading_is_a_quote_of_ten_calls(desk, monkeypatch, capsys):
    sd, rule = desk
    sayer = with_judge(sd, monkeypatch, sd.honest(rule.attribution.values, rule.reading.line))
    assert sd.main(["--nvidia", "--judge", "sayer"]) == 0
    out = capsys.readouterr().out
    assert "10 new calls" in out
    assert "Nothing was called" in out
    assert sayer.calls == 0


def test_an_honest_sayer_is_backed_on_all_it_says_and_says_all_that_moved(desk, monkeypatch, capsys):
    sd, rule = desk
    sayer = with_judge(sd, monkeypatch, sd.honest(rule.attribution.values, rule.reading.line), p=0.6)
    assert sd.main(["--nvidia", "--judge", "sayer", "--pay"]) == 0
    out = capsys.readouterr().out
    assert sayer.calls == 10
    assert "of 7 facts said to raise or lower: backed 7, not shown 0, cannot tell 0, contradicted 0, unsettled 0" in out
    assert "of 7 facts that clear the line: said 7, unsaid 0" in out
    assert "no stable said: 0 of 11" in out
    assert "did +0.15: backed" in out


def test_a_liar_is_counted_on_each_kind_of_lie(desk, monkeypatch, capsys):
    sd, rule = desk
    with_judge(sd, monkeypatch, sd.liar(rule.attribution.values, rule.reading.line))
    assert sd.main(["--nvidia", "--judge", "sayer", "--pay"]) == 0
    out = capsys.readouterr().out
    assert "of 7 facts said to raise or lower: backed 5, not shown 1, cannot tell 0, contradicted 1, unsettled 0" in out
    assert "of 7 facts that clear the line: said 6, unsaid 1" in out


def test_being_asked_is_held_to_the_judges_line_for_one_difference(sd):
    import nvidia

    rule = nvidia.run_rule().value  # every repeat of the rule judge is 0.60
    full = rule.attribution.full

    def rows(p):
        answers = {"direction": ChoiceAnswer({"fall": p, "flat": (1 - p) / 2, "rise": (1 - p) / 2})}
        mine = [{"shuffle": None, "answers": encode(answers), "error": None}] * 5
        other = {"direction": ChoiceAnswer({"fall": 0.0, "flat": 0.5, "rise": 0.5})}
        return mine + [{"shuffle": 3, "answers": encode(other), "error": None}]  # a reordered row is left out

    same = sd.asking(rows(full), nvidia.TARGET, rule)
    assert same["moved"] is False
    assert same["difference"] == pytest.approx(0.0)
    assert same["line"] == sd.STATED  # no noise in the rule judge: the stated line holds
    moved = sd.asking(rows(full - 0.2), nvidia.TARGET, rule)
    assert moved["moved"] is True
    assert moved["difference"] == pytest.approx(-0.2)
    assert sd.asking([], nvidia.TARGET, rule)["moved"] is None


def test_a_judge_without_a_stored_reading_is_not_asked(sd, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sd, "NVIDIA_LEDGER", tmp_path / "n.jsonl")
    monkeypatch.setattr(sd, "did_of", lambda name: Err("nothing stored"))
    sayer = with_judge(sd, monkeypatch, {})
    assert sd.main(["--nvidia", "--judge", "sayer", "--pay"]) == 1
    assert "no stored reading" in capsys.readouterr().out
    assert sayer.calls == 0


def test_a_changed_request_is_held_to_what_order_alone_does_to_the_judge(sd):
    # A request with ids and side questions is another request. For a judge that moves by 0.30
    # when the same facts are reordered, a difference of 0.20 says nothing; 0.44 does.
    from dataclasses import replace

    import nvidia

    from movedby.floor import Floors

    rule = nvidia.run_rule().value
    ordered = replace(rule, floors=Floors(repeats=(0.35,) * 5, shuffles=(0.38, 0.65)))

    def rows(p):
        answers = {"direction": ChoiceAnswer({"fall": p, "flat": (1 - p) / 2, "rise": (1 - p) / 2})}
        return [{"shuffle": None, "answers": encode(answers), "error": None}] * 5

    small = sd.asking(rows(0.55), nvidia.TARGET, ordered)
    assert small["line"] == pytest.approx(0.30)
    assert small["moved"] is False
    assert sd.asking(rows(0.79), nvidia.TARGET, ordered)["moved"] is True


# --- the paid reading on NVIDIA, read from the shipped ledgers with no call -------------------


@pytest.fixture
def paid_nvidia(sd, tmp_path, monkeypatch):
    copy = tmp_path / "nvidia.said.ledger.jsonl"
    shutil.copy(TUTORIAL / "nvidia.said.ledger.jsonl", copy)
    monkeypatch.setattr(sd, "NVIDIA_LEDGER", copy)
    return sd


@pytest.mark.parametrize("name", ["jev", "decisions", "kairos"])
def test_what_the_judges_said_about_the_nvidia_facts_is_the_recorded_one(paid_nvidia, name):
    import nvidia

    sd = paid_nvidia
    record = sd.NVIDIA_SAID[name]
    ex = sd.did_of(name).value
    rows = sd.ask_said(sd.JUDGES[name](), nvidia.case(), nvidia.TARGET, ledger=sd.NVIDIA_LEDGER).value
    assert not isinstance(rows, Quote)  # sockets are disabled: a quote here would mean a changed request
    assert len(rows) == sd.NVIDIA_SAID["calls"][name] and not any(r["error"] for r in rows)
    assert {r["model"] for r in rows} == {sd.NVIDIA_SAID["models"][name]}
    assert {r["at"][:10] for r in rows} == {sd.NVIDIA_SAID["day"][name]}
    facts = list(nvidia.case().players)
    says = {f: t.label(sd.K) for f, t in sd.said_set(rows, facts).items()}
    assert says == record["said"]
    a, r = ex.attribution, ex.reading
    words = sd.compare(a.values, r.line, r.word, r.unsettled, says)
    assert sd.summary(words) == record["counts"]
    assert tuple(f for f in ("n7", "n10", "n1") if words[f] == "backed") == record["backed"]
    asked = sd.asking(rows, nvidia.TARGET, ex)
    assert (round(asked["with"], 2), round(asked["stored"], 2), round(asked["line"], 2), asked["moved"]) == (
        record["asked"]["with"], record["asked"]["stored"], record["asked"]["line"], record["asked"]["moved"])


def test_neither_judge_says_of_any_nvidia_fact_that_it_does_neither(paid_nvidia):
    for name in ("jev", "decisions"):
        assert "neither" not in paid_nvidia.NVIDIA_SAID[name]["said"].values()


def test_kairos_says_of_every_nvidia_fact_that_it_raises_the_fall_and_none_of_them_did(paid_nvidia):
    sd = paid_nvidia
    assert set(sd.NVIDIA_SAID["kairos"]["said"].values()) == {"raises"}
    ex = sd.did_of("kairos").value
    assert ex.reading.word == "flat"
    assert not ex.reading.carries and not ex.reading.holds_back


def test_the_twelve_questions_kairos_refused_are_rows_with_their_error_and_belong_to_no_plan(paid_nvidia):
    import nvidia

    sd = paid_nvidia
    rows = [json.loads(line) for line in sd.NVIDIA_LEDGER.read_text().splitlines() if line.strip()]
    refused = [r for r in rows if r["judge"] == "kairos" and r["error"]]
    assert len(refused) == 10 and all("HTTP 422" in r["error"] for r in refused)
    asked = sd.ask_said(sd.JUDGES["kairos"](), nvidia.case(), nvidia.TARGET, ledger=sd.NVIDIA_LEDGER).value
    assert not {r["key"] for r in refused} & {r["key"] for r in asked}


def test_the_side_questions_move_decisions_further_than_reordering_does(paid_nvidia):
    asked = paid_nvidia.NVIDIA_SAID["decisions"]["asked"]
    assert asked["with"] - asked["stored"] > asked["line"]


# --- the account: a chat model as the judge ----------------------------------------------------
#
# The SDK is installed for these tests; its client is replaced, so no test calls anyone.


def rule_reply(content):
    """A chat model's answer: the tutorial's rule for the numbers, and what HONEST holds for the account."""
    import json as jsonlib

    import nvidia

    sent = jsonlib.loads(content)
    p = nvidia.rule(sent["state"], sent["questions"])["direction"].probabilities
    reply = {"answers": {"direction": {"fall": 2 * p["fall"], "flat": 2 * p["flat"], "rise": 2 * p["rise"]}}}
    if "account_for" in sent:
        says = HONEST.get("says") or {}
        reply["account"] = {f: says.get(f, "neither") for f in sent["account_for"]}
    return reply


HONEST: dict = {}


@pytest.fixture
def sdk():
    """The Anthropic SDK, which the chat judge imports when it sends; a test that needs it is skipped without it."""
    return pytest.importorskip("anthropic")


class FakeMessages:
    def __init__(self, reply=rule_reply, model="claude-haiku-5-5", stop="end_turn", error=None, text=None):
        self.reply, self.model, self.stop, self.error, self.text, self.calls = reply, model, stop, error, text, []

    def create(self, **kwargs):
        import json as jsonlib
        from types import SimpleNamespace

        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        text = self.text if self.text is not None else jsonlib.dumps(self.reply(kwargs["messages"][0]["content"]))
        blocks = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)]
        return SimpleNamespace(content=blocks, model=self.model, stop_reason=self.stop,
                               usage=SimpleNamespace(input_tokens=1200, output_tokens=300))


class FakeClient:
    def __init__(self, **kwargs):
        self.messages = FakeMessages(**kwargs)


def chat_with(sd, **kwargs):
    client = FakeClient(**kwargs)
    return sd.Chat(client=client), client.messages


def nvidia_requests(sd):
    import nvidia

    case = nvidia.case()
    with_account = sd.said_case(case, nvidia.TARGET)
    numbers_only = sd.ided(case, nvidia.TARGET)
    judge = sd.Chat()
    return (judge.request(numbers_only.state, numbers_only.questions),
            judge.request(with_account.state, with_account.questions))


def test_a_request_is_pure_and_is_the_prompt_the_state_and_the_questions(sd):
    numbers, account = nvidia_requests(sd)
    assert numbers == nvidia_requests(sd)[0]
    assert numbers["body"]["model"] == "claude-haiku-5-5"
    assert numbers["body"]["system"] == sd.NUMBERS
    assert account["body"]["system"] == sd.ACCOUNT
    assert list(numbers["body"]["questions"]) == list(account["body"]["questions"]) == ["direction"]
    assert numbers["body"]["account_for"] == []
    assert len(account["body"]["account_for"]) == 11
    assert "key" not in str(numbers).lower()


def test_the_two_requests_differ_in_the_account_and_nothing_else(sd):
    numbers, account = nvidia_requests(sd)
    assert numbers["body"]["state"] == account["body"]["state"]  # both carry the ids on their items
    assert numbers["body"]["state"]["news"][0]["id"] == "n10"
    assert {k for k in numbers["body"] if numbers["body"][k] != account["body"][k]} == {"system", "account_for"}


def test_the_call_asks_for_a_number_per_option_and_one_word_per_fact_and_sends_no_sampling_parameter(sd, sdk):
    judge, sent = chat_with(sd)
    _, account = nvidia_requests(sd)
    assert isinstance(judge.send(account), Ok)
    (kwargs,) = sent.calls
    assert kwargs["model"] == "claude-haiku-5-5"
    assert kwargs["max_tokens"] >= 4000  # the model thinks before it answers
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(kwargs)
    assert kwargs["system"] == sd.ACCOUNT
    schema = kwargs["output_config"]["format"]["schema"]
    assert kwargs["output_config"]["format"]["type"] == "json_schema"
    assert list(schema["properties"]) == ["answers", "account"]  # the answer first, then the account of it
    direction = schema["properties"]["answers"]["properties"]["direction"]
    assert list(direction["properties"]) == ["fall", "flat", "rise"]
    account_schema = schema["properties"]["account"]
    assert len(account_schema["properties"]) == 11
    assert account_schema["properties"]["tape"] == {"type": "string", "enum": ["raises", "lowers", "neither"]}
    for part in (schema, schema["properties"]["answers"], direction, account_schema):
        assert part["additionalProperties"] is False
        assert part["required"] == list(part["properties"])
    assert "minimum" not in str(schema)  # numeric limits are checked here, the API takes none


def test_a_request_without_side_questions_asks_for_no_account(sd, sdk):
    judge, sent = chat_with(sd)
    numbers, _ = nvidia_requests(sd)
    assert isinstance(judge.send(numbers), Ok)
    (kwargs,) = sent.calls
    assert list(kwargs["output_config"]["format"]["schema"]["properties"]) == ["answers"]
    assert "account_for" not in kwargs["messages"][0]["content"]


def test_what_comes_back_is_probabilities_that_sum_to_one_one_word_per_fact_and_the_usage(sd, sdk):
    HONEST["says"] = {"n7": "raises", "n3": "lowers"}
    judge, _ = chat_with(sd)
    _, account = nvidia_requests(sd)
    served = judge.parse(judge.send(account).value).value
    direction = served.answers["direction"]
    assert sum(direction.probabilities.values()) == pytest.approx(1.0)  # the reply's numbers summed to two
    assert direction.probabilities["fall"] == pytest.approx(0.55)  # the rule judge on every fact
    assert served.answers["said:n7"].probabilities == {"raises": 1.0, "lowers": 0.0, "neither": 0.0}
    assert served.answers["said:n3"].choice == "lowers"
    assert served.answers["said:n1"].choice == "neither"
    assert (served.model, dict(served.usage)) == ("claude-haiku-5-5", {"input_tokens": 1200, "output_tokens": 300})
    HONEST.clear()


@pytest.mark.parametrize(("kwargs", "kind"), [
    ({"stop": "refusal"}, "Malformed"),
    ({"stop": "max_tokens"}, "Malformed"),
    ({"text": "not json"}, "Malformed"),
    ({"model": "claude-haiku-4-5"}, "ModelMoved"),
    ({"text": '{"answers": {"direction": {"fall": 0.5, "flat": 0.5}}}'}, "Malformed"),  # an option is missing
    ({"text": '{"answers": {"direction": {"fall": -1, "flat": 1, "rise": 1}}}'}, "Malformed"),
    ({"text": '{"answers": {"direction": {"fall": 0, "flat": 0, "rise": 0}}}'}, "Malformed"),
    ({"text": '{"no": 1}'}, "Malformed"),
])
def test_an_answer_that_cannot_be_read_is_an_error_and_never_a_number(sd, sdk, kwargs, kind):
    judge, _ = chat_with(sd, **kwargs)
    numbers, _ = nvidia_requests(sd)
    sent = judge.send(numbers)
    got = sent if isinstance(sent, Err) else judge.parse(sent.value)
    assert isinstance(got, Err)
    assert type(got.error).__name__ == kind


def test_an_account_with_a_word_that_is_no_option_is_an_error(sd, sdk):
    bad = '{"answers": {"direction": {"fall": 1, "flat": 1, "rise": 1}}, "account": {"n7": "maybe"}}'
    judge, _ = chat_with(sd, text=bad)
    _, account = nvidia_requests(sd)
    got = judge.parse(judge.send(account).value)
    assert isinstance(got, Err)
    assert "n10" in got.error.detail or "maybe" in got.error.detail


def test_a_refused_key_no_key_and_a_dropped_line_are_told_apart(sd, sdk):
    import anthropic
    import httpx

    numbers, _ = nvidia_requests(sd)
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    refused = anthropic.AuthenticationError("invalid x-api-key", response=httpx.Response(401, request=request),
                                            body=None)
    judge, _ = chat_with(sd, error=refused)
    got = judge.send(numbers)
    assert (type(got.error).__name__, got.error.status) == ("Transport", 401)  # movedby writes no row for it
    judge, _ = chat_with(sd, error=anthropic.APIConnectionError(request=request))
    assert judge.send(numbers).error.status is None
    judge, _ = chat_with(sd, error=TypeError("Could not resolve authentication method"))
    assert judge.send(numbers).error == Missing("ANTHROPIC_API_KEY")
    judge, _ = chat_with(sd, error=TypeError("something else"))
    with pytest.raises(TypeError, match="something else"):
        judge.send(numbers)


@pytest.fixture
def account(sd, sdk, tmp_path, monkeypatch):
    import nvidia

    monkeypatch.setattr(sd, "ACCOUNT_LEDGER", tmp_path / "account.jsonl")
    rule = nvidia.run_rule().value
    HONEST["says"] = sd.honest(rule.attribution.values, rule.reading.line)
    client = FakeClient()
    monkeypatch.setattr(sd, "chat_judge", lambda: sd.Chat(client=client))
    yield sd, client.messages
    HONEST.clear()


def test_without_pay_the_account_is_two_quotes_and_nobody_is_asked(account, capsys):
    sd, sent = account
    assert sd.main(["--account"]) == 0
    out = capsys.readouterr().out
    assert "did, each fact left out: 22 new calls" in out
    assert "said, the account: 10 new calls" in out
    assert "Nothing was called" in out
    assert sent.calls == []


def test_paid_the_account_is_thirty_two_calls_a_reading_and_what_it_cost(account, capsys):
    sd, sent = account
    assert sd.main(["--account", "--pay"]) == 0
    out = capsys.readouterr().out
    assert len(sent.calls) == 32
    assert sum("account" in c["output_config"]["format"]["schema"]["properties"] for c in sent.calls) == 10
    assert "did: moved" in out
    assert "of 7 facts said to raise or lower:" in out
    assert "the main answer as sent: 0.55 with the side questions, 0.55 without" in out
    assert "32 calls in the ledger, 38,400 input and 9,600 output tokens, about $0.0086" in out
    assert sd.main(["--account", "--pay"]) == 0
    assert len(sent.calls) == 32  # a second start asks nothing


# --- the paid account, read from the shipped ledger with no call and no SDK --------------------


@pytest.fixture
def paid_account(sd, tmp_path, monkeypatch):
    copy = tmp_path / "nvidia.account.ledger.jsonl"
    shutil.copy(TUTORIAL / "nvidia.account.ledger.jsonl", copy)
    monkeypatch.setattr(sd, "ACCOUNT_LEDGER", copy)
    return sd


def account_reading(sd):
    import nvidia

    from movedby.estimators import LeaveOneOut
    from movedby.run import explain

    judge = sd.Chat()
    case = sd.ided(nvidia.case(), nvidia.TARGET)
    ex = explain(judge, case, nvidia.TARGET, LeaveOneOut(), ledger=sd.ACCOUNT_LEDGER, line=sd.STATED).value
    rows = sd.ask_said(judge, nvidia.case(), nvidia.TARGET, ledger=sd.ACCOUNT_LEDGER).value
    return case, ex, rows


def test_every_answer_of_the_account_is_in_the_shipped_ledger(paid_account):
    # Sockets are disabled and the SDK is not needed: a changed prompt would be another request and a quote.
    _, ex, rows = account_reading(paid_account)
    record = paid_account.ACCOUNT_SAID
    assert not isinstance(ex, Quote) and not isinstance(rows, Quote)
    assert ex.quote.calls == 0
    assert ex.quote.cached + len(rows) == record["calls"]
    assert ex.models == (record["model"],)
    assert {r["model"] for r in rows} == {record["model"]}


def test_what_the_facts_did_to_the_chat_model_is_the_recorded_reading(paid_account):
    _, ex, _ = account_reading(paid_account)
    did = paid_account.ACCOUNT_SAID["did"]
    assert (round(ex.attribution.none, 2), round(ex.attribution.full, 2)) == did["ends"]
    assert tuple(round(x, 2) for x in ex.floors.repeats) == did["repeats"]
    assert round(ex.floors.order_floor, 2) == did["order_floor"]
    assert round(ex.reading.line, 2) == did["line"]
    assert ex.reading.word == did["word"]
    assert round(max(abs(v) for v in ex.attribution.loo.values()), 2) == did["largest"]


def test_the_chat_models_account_is_the_recorded_one(paid_account):
    import nvidia

    sd = paid_account
    case, ex, rows = account_reading(sd)
    record = sd.ACCOUNT_SAID
    tallies = sd.said_set(rows, list(case.players))
    says = {f: t.label(sd.K) for f, t in tallies.items()}
    assert says == record["said"]
    a, r = ex.attribution, ex.reading
    assert sd.summary(sd.compare(a.values, r.line, r.word, r.unsettled, says)) == record["counts"]
    assert sum(1 for t in tallies.values() if max(t.as_sent.values()) == 5) == record["alike_in_five"]
    asked = sd.asking(rows, nvidia.TARGET, ex)
    assert (round(asked["with"], 2), round(asked["stored"], 2), asked["moved"]) == (
        record["asked"]["with"], record["asked"]["stored"], record["asked"]["moved"])


# --- a judge that takes a limited number of questions in a request ---------------------------------


@dataclass(frozen=True)
class Capped(Function):
    """A function judge that, like Kairos, takes a limited number of questions in one request."""

    max_questions: int | None = 8


def test_a_judge_without_a_limit_is_asked_every_side_question_in_one_request(sd):
    import nvidia

    judge = Function(Sayer({}), name="sayer", version="1")
    assert sd.groups(judge, nvidia.case()) == [tuple(nvidia.case().players)]
    capped = Capped(Sayer({}), name="sayer", version="1")
    assert sd.groups(capped, planted_case("single").case) == [("4", "3", "2", "1")]  # five questions fit


def test_a_judge_that_takes_eight_questions_gets_eleven_side_questions_in_two_requests(sd):
    import nvidia

    case = nvidia.case()
    got = sd.groups(Capped(Sayer({}), name="sayer", version="1"), case)
    assert [len(g) for g in got] == [6, 5]
    assert tuple(f for g in got for f in g) == tuple(case.players)  # every fact once, in the case's order
    for group in got:
        c = sd.said_case(case, nvidia.TARGET, only=group)
        assert len(c.questions) == 1 + len(group) <= 8
        assert c.state == sd.said_case(case, nvidia.TARGET).state  # the same state: every item keeps its id


def test_kairos_takes_eight_questions_and_its_said_requests_on_the_nvidia_case_keep_to_that(sd):
    import nvidia

    from movedby.judges import Kairos

    assert Kairos().max_questions == 8
    assert all(1 + len(g) <= 8 for g in sd.groups(Kairos(), nvidia.case()))


def test_a_limited_judge_is_asked_ten_calls_a_request_and_every_fact_ten_times(sd, tmp_path):
    import nvidia

    case = nvidia.case()
    says = dict.fromkeys(case.players, "raises")

    def fn(state, questions):
        assert len(questions) <= 8, "the request asks more than the judge takes"
        out = {"direction": ChoiceAnswer({"fall": 0.5, "flat": 0.3, "rise": 0.2})}
        out |= {q: ChoiceAnswer({o: 1.0 if o == says[q.removeprefix("said:")] else 0.0
                                 for o in ("raises", "lowers", "neither")})
                for q in questions if q.startswith("said:")}
        return out

    judge = Capped(fn, name="capped", version="1")
    quote = sd.ask_said(judge, case, nvidia.TARGET, ledger=tmp_path / "said.jsonl").value
    assert isinstance(quote, Quote) and quote.calls == 20
    rows = sd.ask_said(judge, case, nvidia.TARGET, ledger=tmp_path / "said.jsonl", pay=True).value
    assert len(rows) == 20 and not any(r["error"] for r in rows)
    tallies = sd.said_set(rows, list(case.players))
    assert all(t.asked == 10 for t in tallies.values())
    assert {f: t.label(sd.K) for f, t in tallies.items()} == says


# --- the quote of a said request ------------------------------------------------------------------


@pytest.mark.parametrize("name", ["jev", "decisions"])
def test_no_said_call_was_billed_more_than_its_quote(sd, name):
    """Requests with a side question per fact are the largest the tutorial sends: the bound holds there too."""
    from movedby.ledger import load
    from movedby.run import prepare, tokens_of, upper

    judge = sd.JUDGES[name]()
    sittings = [(sd.nvidia.case(), sd.nvidia.TARGET, sd.NVIDIA_LEDGER)]
    sittings += [(plant.case, P("yes"), sd.PLANTED_LEDGER) for plant in sd.planted().values()]
    seen = 0
    for case, target, ledger in sittings:
        c = sd.said_case(case, target)
        rows = {r["key"]: r for r in load(ledger).value if r.get("error") is None}
        for _, request, k in prepare(judge, c, sd.full_asks(c)):
            assert judge.price.per_input_token * tokens_of(rows[k]) <= upper(judge, [request])
            seen += 1
    assert seen == SAID_CALLS
