"""The playground's case while it is put together: plain values, no window, and no call.

A state is taken from text or a file, news is ticked into it, one question is written, and
the result is a case file. Sockets are disabled; nothing here asks a judge or a provider.
"""

import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from desk_cases import TUTORIAL
from play_cases import FETCH, RAW

from movedby import casefile
from movedby.estimators import LeaveOneOut
from movedby.judges import Decisions, Function, Kairos, Price, TypeSafe
from movedby.play import draft as d
from movedby.play import news
from movedby.play.draft import Draft
from movedby.play.model import Row
from movedby.result import Err, Ok
from movedby.run import REPEATS, Quote, asks, prepare
from movedby.target import Choice, Expected, P

CHOICE = "fall: closes more than 3% lower\nflat: closes within 3% either way\nrise: closes more than 3% higher"


def keys(spec, judge=None) -> set[str]:
    judge = judge or spec.judge
    return {k for _, _, k in prepare(judge, spec.case, asks(spec.case, LeaveOneOut(), REPEATS, 5))}


def ok(result):
    assert isinstance(result, Ok), result
    return result.value


# --- a state comes in -------------------------------------------------------------------------------------


def test_a_blank_draft_has_no_place_and_names_what_it_lacks():
    blank = d.blank()
    assert blank.path is None and blank.fetch is None
    match d.spec(blank):
        case Err(bad):
            assert "no facts to remove" in bad.problems
        case other:
            raise AssertionError(other)


def test_a_bare_state_becomes_a_case_whose_fields_are_its_facts():
    taken = ok(d.taken(d.blank(), '{"tape": "closed at 10", "headlines": ["a rises", "b falls"]}'))
    spec = ok(d.spec(taken))
    assert spec.case.state == {"tape": "closed at 10", "headlines": ["a rises", "b falls"]}
    assert set(spec.case.players) == {"tape", "headlines_0", "headlines_1"}
    assert "facts" in taken.said


def test_a_pasted_case_file_brings_its_question_its_target_and_its_plan(tmp_path):
    shutil.copy(TUTORIAL / "nvidia-jev.json", tmp_path / "nvidia-jev.json")
    text = (TUTORIAL / "nvidia-jev.json").read_text()
    taken = ok(d.taken(replace(d.blank(), path=tmp_path / "nvidia-jev.json"), text))
    assert taken.raw == json.loads(text)
    assert ok(d.spec(taken)) == casefile.load(tmp_path / "nvidia-jev.json").value


@pytest.mark.parametrize("text", ["[1, 2]", '"a state in a sentence"', "{", ""])
def test_text_that_is_no_json_object_is_refused(text):
    assert isinstance(d.taken(d.blank(), text), Err)


def test_a_new_state_drops_the_facts_and_the_fetch_of_the_old_one():
    first = ok(d.fetched(ok(d.taken(d.blank(), '{"tape": "x"}')), FETCH))
    second = ok(d.taken(first, '{"other": "y"}'))
    assert second.fetch is None
    assert set(ok(d.spec(second)).case.players) == {"other"}


def test_opening_a_case_file_finds_the_fetch_saved_beside_it(tmp_path):
    path = tmp_path / "case.json"
    saved = ok(d.save(ok(d.fetched(Draft(RAW, path=path), FETCH))))
    again = ok(d.opened(path))
    assert again.raw == saved.raw and again.path == path
    assert again.fetch == saved.fetch


def test_a_fetch_saved_under_a_name_of_its_own_is_found_when_it_holds_the_cases_news(tmp_path):
    # `movedby news fetch --out` lets the reader name the file; the case's news says which fetch is its own
    path = tmp_path / "case.json"
    path.write_text(d.text(ok(d.fetched(Draft(RAW), FETCH))))
    (tmp_path / "nvda.fetch.json").write_text(news.dump(FETCH))
    other = replace(FETCH, query="another invented query", items=FETCH.items[:1])
    (tmp_path / "other.fetch.json").write_text(news.dump(other))
    found = ok(d.opened(path))
    assert found.fetch == FETCH
    assert "nvda.fetch.json" in found.said and "case.fetch.json" in found.said


def test_a_fetch_that_does_not_hold_the_cases_news_is_not_taken_for_it(tmp_path):
    path = tmp_path / "case.json"
    path.write_text(d.text(ok(d.fetched(Draft(RAW), FETCH))))
    (tmp_path / "other.fetch.json").write_text(news.dump(replace(FETCH, items=FETCH.items[:1])))
    assert ok(d.opened(path)).fetch is None
    for name in ("a.fetch.json", "b.fetch.json"):  # two that both hold it: neither is picked
        (tmp_path / name).write_text(news.dump(FETCH))
    assert ok(d.opened(path)).fetch is None


def test_opening_a_bare_state_file_gives_a_case_without_a_place(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"headlines": ["a rises"]}')
    opened = ok(d.opened(path))
    assert opened.path is None  # a bare state is not a case file: nothing is written over it
    assert opened.raw["state"] == {"headlines": ["a rises"]}


def test_a_file_that_cannot_be_read_is_a_reason_and_not_a_crash(tmp_path):
    assert isinstance(d.opened(tmp_path / "missing.json"), Err)
    (tmp_path / "broken.json").write_text("{")
    assert isinstance(d.opened(tmp_path / "broken.json"), Err)


# --- C2: the same bytes ---------------------------------------------------------------------------------------


def test_a_case_put_together_step_by_step_has_the_ledger_keys_of_the_same_case_written_by_hand(tmp_path):
    step = ok(d.taken(d.blank(), '{"tape": "closed at 10"}'))
    step = ok(d.fetched(step, FETCH))
    step = ok(d.asked(step, "direction", "choice", "Where does it close?", CHOICE, "fall"))
    by_hand = {
        "judge": {"kind": "jev"},
        "state": {"tape": "closed at 10", "news": news.state(FETCH)["news"]},
        "facts": [{"id": "tape", "path": ["tape"], "replace": "not given"}],
        "list_facts": [{"path": ["news"], "prefix": "n"}],
        "questions": {"direction": {"type": "choice", "instructions": "Where does it close?",
                                    "criteria": {"fall": "closes more than 3% lower",
                                                 "flat": "closes within 3% either way",
                                                 "rise": "closes more than 3% higher"}}},
        "target": {"choice": "direction", "option": "fall"},
        "estimator": "loo",
        "line": 0.05,
    }
    (tmp_path / "hand.json").write_text(json.dumps(by_hand))
    hand = casefile.load(tmp_path / "hand.json").value
    built = ok(d.spec(step))
    assert built.target == hand.target == Choice("direction", "fall")
    for judge in (TypeSafe(), Kairos(), Decisions()):
        assert keys(built, judge) == keys(hand, judge)


def test_a_shipped_case_opened_and_written_again_unchanged_keeps_its_content(tmp_path):
    for name in ("nvidia-jev.json", "gold-jev.json"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
        opened = ok(d.opened(tmp_path / name))
        q = d.question(opened)
        same = ok(d.asked(opened, q.id, q.kind, q.instructions, q.criteria, q.option))
        assert same.raw == opened.raw == json.loads((TUTORIAL / name).read_text())
        assert keys(ok(d.spec(same))) == keys(casefile.load(tmp_path / name).value)


# --- the question ---------------------------------------------------------------------------------------------


def test_the_question_of_a_draft_is_its_first_and_says_how_many_more_there_are():
    two = Draft({**RAW, "questions": {**RAW["questions"], "second": {"type": "noul", "instructions": "?"}}})
    q = d.question(two)
    assert (q.id, q.kind, q.instructions, q.criteria, q.others) == ("yes", "noul", "Does it rise?", "", 1)
    edited = ok(d.asked(two, "yes", "noul", "Does it rise this week?", "", ""))
    assert list(edited.raw["questions"]) == ["yes", "second"]
    assert edited.raw["questions"]["yes"]["instructions"] == "Does it rise this week?"
    assert edited.raw["questions"]["second"] == {"type": "noul", "instructions": "?"}


def test_the_target_follows_the_question():
    start = Draft(RAW)
    assert ok(d.spec(ok(d.asked(start, "up", "noul", "Up?", "", "")))).target == P("up")
    choice = ok(d.asked(start, "dir", "choice", "Where?", CHOICE, "rise"))
    assert ok(d.spec(choice)).target == Choice("dir", "rise")
    assert d.question(choice).option == "rise"
    score = ok(d.asked(start, "heat", "score", "How hot?", "cold\nwarm\nhot", ""))
    assert score.raw["questions"]["heat"]["criteria"] == ["cold", "warm", "hot"]
    assert ok(d.spec(score)).target == Expected("heat")


def test_a_target_that_carries_more_than_the_window_edits_is_kept_while_the_question_stays():
    gap = Draft({**RAW, "target": {"p": "yes", "reference": 0.5}})
    same = ok(d.asked(gap, "yes", "noul", "Does it rise today?", "", ""))
    assert same.raw["target"] == {"p": "yes", "reference": 0.5}
    assert ok(d.asked(gap, "no", "noul", "Does it fall?", "", "")).raw["target"] == {"p": "no"}


@pytest.mark.parametrize(("qid", "kind", "criteria", "option", "word"), [
    ("", "noul", "", "", "id"),
    ("dir", "choice", "", "", "option"),
    ("dir", "choice", "fall closes lower", "", "option: what it means"),
    ("dir", "choice", "fall: a\nfall: b", "", "twice"),
    ("dir", "choice", CHOICE, "sideways", "sideways"),
    ("heat", "score", "", "", "level"),
    ("up", "noul", "maybe: perhaps", "", "true"),
    ("up", "essay", "", "", "essay"),
])
def test_a_question_that_cannot_be_asked_is_refused_with_its_reason(qid, kind, criteria, option, word):
    match d.asked(Draft(RAW), qid, kind, "?", criteria, option):
        case Err(reason):
            assert word in reason
        case other:
            raise AssertionError(other)


# --- the news: ticks and the as-of guard -----------------------------------------------------------------------


def test_ticks_decide_what_the_state_holds_and_each_kept_item_is_a_fact():
    with_news = ok(d.fetched(Draft(RAW), FETCH))
    assert [i["title"] for i in with_news.raw["state"]["news"]] == [
        "Invented headline 2", "Invented headline 1", "Invented headline 4"]  # newest first, the undated last
    one = ok(d.ticked(with_news, [1]))
    assert [i["title"] for i in one.raw["state"]["news"]] == ["Invented headline 1"]
    assert set(ok(d.spec(one)).case.players) == {"h0", "h1", "h2", "h3", "n0"}
    assert [i.kept for i in one.fetch.items] == [True, False, False, False]


def test_an_item_after_the_as_of_day_cannot_be_ticked_and_the_draft_stays():
    with_news = ok(d.fetched(Draft(RAW), FETCH))
    match d.ticked(with_news, [1, 3]):
        case Err(reason):
            assert "2026-01-09" in reason and "as of" in reason
        case other:
            raise AssertionError(other)
    assert isinstance(d.ticked(Draft(RAW), [1]), Err)  # nothing was fetched


def test_an_earlier_as_of_day_takes_the_later_items_out_of_the_state():
    with_news = ok(d.fetched(Draft(RAW), FETCH))
    earlier = ok(d.regarded(with_news, "2026-01-05"))
    assert earlier.fetch.as_of == "2026-01-05"
    assert [i["title"] for i in earlier.raw["state"]["news"]] == ["Invented headline 1", "Invented headline 4"]
    assert isinstance(d.regarded(with_news, "the fifth"), Err)


# --- C4: rebuilt byte for byte ---------------------------------------------------------------------------------


def test_a_saved_case_and_its_fetch_come_back_with_the_same_bytes(tmp_path):
    path = tmp_path / "case.json"
    saved = ok(d.save(ok(d.ticked(ok(d.fetched(Draft(RAW, path=path), FETCH)), [1, 2]))))
    case_bytes, fetch_bytes = path.read_bytes(), d.fetch_file(path).read_bytes()
    again = ok(d.save(ok(d.opened(path))))
    assert (path.read_bytes(), d.fetch_file(path).read_bytes()) == (case_bytes, fetch_bytes)
    assert again.raw["state"]["news"] == news.state(again.fetch)["news"] == news.state(saved.fetch)["news"]


def test_moving_a_case_takes_its_three_files_along(tmp_path):
    path = tmp_path / "here" / "case.json"
    here = ok(d.save(ok(d.fetched(Draft(RAW, path=path), FETCH))))
    ledger = ok(d.spec(here)).ledger
    ledger.write_text('{"key": "k"}\n')
    there = ok(d.moved(here, tmp_path / "there" / "kept.json"))
    assert there.path == tmp_path / "there" / "kept.json"
    assert json.loads(there.path.read_text()) == dict(here.raw)
    assert d.fetch_file(there.path).read_bytes() == d.fetch_file(path).read_bytes()
    assert ok(d.spec(there)).ledger.read_text() == '{"key": "k"}\n'
    assert ok(d.opened(there.path)).fetch == here.fetch
    assert path.exists() and ledger.exists()  # the old place is left as it was


def test_a_case_without_a_place_cannot_be_saved():
    assert isinstance(d.save(Draft(RAW)), Err)


def test_a_new_fetch_does_not_write_over_the_one_before(tmp_path):
    path = tmp_path / "case.json"
    first = ok(d.save(ok(d.fetched(Draft(RAW, path=path), FETCH))))
    later = replace(FETCH, query="another invented query", fetched_at="2026-01-09T09:00:00Z")
    ok(d.save(ok(d.fetched(first, later))))
    kept = sorted(p.name for p in tmp_path.glob("case.fetch*.json"))
    assert len(kept) == 2
    assert news.load(d.fetch_file(path)).value.query == "another invented query"
    older = next(p for p in tmp_path.glob("case.fetch*.json") if p != d.fetch_file(path))
    assert news.load(older).value == FETCH


# --- what each judge is sent, and who can be asked -------------------------------------------------------------


def test_what_a_judge_is_sent_is_the_body_of_the_plans_own_full_state_call():
    draft = Draft(RAW)
    spec = ok(d.spec(draft))
    judges = {"jev": TypeSafe(), "kairos": Kairos(), "decisions": Decisions()}
    sent = dict(d.sent(draft, judges))
    for name, judge in judges.items():
        assert json.loads(sent[name]) == judge.request(spec.case.state, spec.case.questions)["body"]
    assert "input" in json.loads(sent["decisions"]) and "state" in json.loads(sent["jev"])  # Decisions is translated


def test_a_judge_that_cannot_take_the_question_is_shown_its_rule_instead():
    many = "\n".join(f"o{i}: option {i}" for i in range(27))
    draft = ok(d.asked(Draft(RAW), "pick", "choice", "Which?", many, "o0"))
    sent = dict(d.sent(draft, {"jev": TypeSafe(), "kairos": Kairos()}))
    assert sent["kairos"].startswith("not asked: Kairos takes 2 to 26 options")
    assert json.loads(sent["jev"])["questions"]["pick"]["type"] == "choice"


def test_a_judge_or_a_provider_without_its_key_says_which_name_is_missing(monkeypatch):
    for name in ("TYPESAFE_API_KEY", "SERPER_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert d.needs(TypeSafe()) == "TYPESAFE_API_KEY"
    assert d.provider_needs("serper") == "SERPER_API_KEY"
    assert d.provider_needs("hn") is None
    assert d.needs(Function(lambda s, q: {}, name="rule")) is None
    monkeypatch.setenv("TYPESAFE_API_KEY", "invented")
    monkeypatch.setenv("SERPER_API_KEY", "invented")
    assert d.needs(TypeSafe()) is None and d.provider_needs("serper") is None


def test_the_label_of_a_pay_button_adds_the_judges_quotes_and_says_what_has_no_price():
    def row(calls, usd):
        return Row("j", quote=Quote(calls=calls, cached=0, skipped_failed=0, upper_usd=usd))

    assert d.pay_label([row(1, 0.0001), row(1, 0.0002)]) == "Pay: 2 calls, at most $0.0003"
    assert d.pay_label([row(1, 0.0001)]) == "Pay: 1 call, at most $0.0001"
    assert d.pay_label([row(9, None)]) == "Pay: 9 calls, no price known"
    assert d.pay_label([row(9, 0.0009), row(9, None)]) == "Pay: 18 calls, at most $0.0009 for 9, no price known for 9"
    assert d.pay_label([row(0, None), row(0, 0.0)]) == "Pay: 0 calls, at most $0.0000"
    assert Price().known is False  # the row without a price above is what an unpriced judge quotes


# --- C9: the core stays the core -------------------------------------------------------------------------------

PROBE = """
import sys
import movedby.play, movedby.play.draft
from movedby.play import draft
draft.spec(draft.blank())
loaded = sorted({m.split(".")[0] for m in sys.modules} & {"matplotlib", "PySide6", "shiboken6"})
print(loaded)
sys.exit(1 if loaded else 0)
"""


def test_the_draft_loads_neither_qt_nor_matplotlib():
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).parent)}
    done = subprocess.run([sys.executable, "-c", PROBE], env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "[]" in done.stdout
