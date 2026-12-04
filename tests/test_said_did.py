"""Said versus did, beside the tutorial: the comparison, and the planted sayers that size it.

"Did" is the library's reading. "Said" is a judge's answer to one side question per fact.
The script lives in `tutorial/`; nothing under `src/` knows about it.
"""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

from movedby.answers import ChoiceAnswer, encode

TUTORIAL = Path(__file__).parent.parent / "tutorial"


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
