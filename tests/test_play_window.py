"""The playground's window, offscreen: a state, one question, three judges side by side, the desk a click away.

The judges are Python rules that count their calls; the news provider is a function that
returns an invented fetch. Sockets are disabled. Opening, importing, pasting, ticking and
typing ask nothing; a button asks what its label says.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

from desk_cases import TUTORIAL, Sealed  # noqa: E402
from play_cases import FETCH, FLOORS, ONCE, RAW, rules  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from movedby import casefile  # noqa: E402
from movedby.cli import main  # noqa: E402
from movedby.desk import window as desk_window  # noqa: E402
from movedby.desk.window import Desk  # noqa: E402
from movedby.judges import Decisions, Kairos, TypeSafe  # noqa: E402
from movedby.ledger import load  # noqa: E402
from movedby.play import draft as d  # noqa: E402
from movedby.play import model, news  # noqa: E402
from movedby.play import window as play_window  # noqa: E402
from movedby.play.draft import Draft  # noqa: E402
from movedby.play.window import ITEM_COLUMNS, Play  # noqa: E402
from movedby.result import Err, Ok  # noqa: E402


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def quick_looks(monkeypatch):
    monkeypatch.setattr(play_window, "TICK", 20)


def pump(app, until, seconds: float = 20.0) -> None:
    """Let the window's timer and events run until `until()` holds."""
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end, "the window did not get there in time"
        app.processEvents()
        time.sleep(0.004)
    app.processEvents()


def cells(table):
    return [tuple(table.item(r, c).text() for c in range(table.columnCount())) for r in range(table.rowCount())]


def headers(table):
    return tuple(table.horizontalHeaderItem(c).text() for c in range(table.columnCount()))


def rows(w):
    return load(d.spec(w.draft).value.ledger).value


def no_fetch(*args, **kwargs):
    raise AssertionError("the window asked a news provider")


@pytest.fixture
def sitting(tmp_path, app):
    """Three counting rules, a small case with a place, and the window on it."""
    the_rules = rules()
    draft = Draft(RAW, path=tmp_path / "case.json")
    w = Play(draft, judges={n: r.judge for n, r in the_rules.items()}, fetcher=no_fetch, workers=2)
    yield the_rules, w
    w.close()


def counts(the_rules):
    return [r.count for r in the_rules.values()]


def library(w, **kw):
    spec = d.spec(w.draft).value
    return model.compare(list(w.judges.values()), spec.case, spec.target, ledger=spec.ledger, budget=spec.budget,
                         repeats=spec.repeats, shuffles=spec.shuffles, **kw)


# --- C1: nothing without a click ----------------------------------------------------------------------------


def test_opening_importing_pasting_ticking_and_typing_ask_nothing(sitting, tmp_path):
    the_rules, w = sitting
    w.state_text.setPlainText('{"headlines": ["a rises", "b falls"], "tape": "flat"}')
    w.take()
    assert w.draft.raw["state"] == {"headlines": ["a rises", "b falls"], "tape": "flat"}
    w.use(d.fetched(w.draft, FETCH).value)
    w.items.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    w.instructions.setPlainText("Does it rise this week?")
    w.apply()
    assert w.draft.raw["questions"]["yes"]["instructions"] == "Does it rise this week?"
    shutil.copy(TUTORIAL / "nvidia-jev.json", tmp_path / "nvidia-jev.json")
    w.open_path(tmp_path / "nvidia-jev.json")
    assert w.draft.raw == json.loads((TUTORIAL / "nvidia-jev.json").read_text())
    assert counts(the_rules) == [0, 0, 0]
    assert not w.running


def test_no_field_takes_a_key(sitting):
    _, w = sitting
    for field in w.findChildren(QLineEdit):
        assert field.echoMode() == QLineEdit.EchoMode.Normal
        assert "key" not in (field.objectName() + field.placeholderText()).lower()
    assert sorted(f.objectName() for f in w.findChildren(QLineEdit)) == [
        "as of", "count", "from", "query", "question id", "to"]


def test_a_judge_or_a_provider_without_its_key_cannot_be_chosen(tmp_path, app, monkeypatch):
    for name in ("TYPESAFE_API_KEY", "KAIROS_API_KEY", "OPENAI_API_KEY", "SERPER_API_KEY", "TAVILY_API_KEY",
                 "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    w = Play(Draft(RAW, path=tmp_path / "case.json"), fetcher=no_fetch)
    try:
        assert list(w.asked_of) == ["jev", "kairos", "decisions"]
        for name, box in w.asked_of.items():
            assert not box.isEnabled() and not box.isChecked(), name
            assert box.text() == name and "no key in the environment" in box.toolTip()
        assert "No key in the environment for jev (TYPESAFE_API_KEY)" in w.keys_note.text()
        assert "TYPESAFE_API_KEY" in w.asked_of["jev"].toolTip()
        assert not w.once_button.isEnabled() and not w.floors_button.isEnabled()
        offered = {w.provider.itemText(i): bool(w.provider.model().item(i).isEnabled())
                   for i in range(w.provider.count())}
        assert [name.split(" ")[0] for name in offered] == ["serper", "tavily", "firecrawl", "hn"]
        assert list(offered.values()) == [False, False, False, True]
        assert w.provider.currentText() == "hn"  # the one that needs no key
    finally:
        w.close()


def test_with_its_key_in_the_environment_a_judge_can_be_ticked(tmp_path, app, monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "invented")
    monkeypatch.delenv("KAIROS_API_KEY", raising=False)
    w = Play(Draft(RAW, path=tmp_path / "case.json"), fetcher=no_fetch)
    try:
        assert w.asked_of["jev"].isEnabled() and w.asked_of["jev"].isChecked()
        assert not w.asked_of["kairos"].isEnabled()
        assert w.once_button.isEnabled() and w.once_button.text().startswith("Ask once · Pay: 1 call, at most $")
    finally:
        w.close()


def test_nothing_can_be_asked_or_fetched_before_the_case_has_a_place(app):
    the_rules = rules()
    w = Play(Draft(RAW), judges={n: r.judge for n, r in the_rules.items()}, fetcher=no_fetch)
    try:
        assert not w.once_button.isEnabled() and not w.floors_button.isEnabled()
        assert not w.fetch_button.isEnabled() and not w.desk_button.isEnabled()
        assert "place" in w.note.text()
        w.ask(floors=False)
        assert counts(the_rules) == [0, 0, 0]
    finally:
        w.close()


def test_a_case_with_a_problem_says_it_and_offers_nothing_to_pay(sitting):
    the_rules, w = sitting
    w.state_text.setPlainText("{}")
    w.take()
    assert "no facts to remove" in w.note.text()
    assert not w.once_button.isEnabled() and not w.floors_button.isEnabled()
    w.state_text.setPlainText("{ not json")
    w.take()
    assert "not JSON" in w.note.text()
    assert w.draft.raw["state"] == {}  # the draft stays what it was


# --- C10: the window is a mirror ----------------------------------------------------------------------------


def test_every_cell_of_the_judges_table_is_compares(sitting):
    the_rules, w = sitting
    assert headers(w.table) == model.COLUMNS
    assert cells(w.table) == model.cells(library(w, floors=True))[0]
    library(w, pay=True)  # one call a judge, from the library
    library(w, floors=True, pay=True)
    w.refresh()
    said = cells(w.table)
    assert said == model.cells(library(w, floors=True))[0]
    assert [line[0] for line in said] == ["one", "two", "three"]
    assert all(line[2] == "0.62" for line in said)
    assert all(line[5] == "0 new calls, 10 cached" for line in said)


def test_the_items_are_the_loaders_rows(sitting):
    _, w = sitting
    w.use(d.fetched(w.draft, FETCH).value)
    assert headers(w.items) == ITEM_COLUMNS
    assert [line[1:] for line in cells(w.items)] == [
        (i.published, i.dated_by, i.source, i.title) for i in FETCH.items]
    marks = [line[0] for line in cells(w.items)]
    assert marks == ["", "", "after the as-of date", ""]
    ticked = [w.items.item(r, 0).checkState() == Qt.CheckState.Checked for r in range(4)]
    assert ticked == [True, True, False, True]
    blocked = w.items.item(2, 0)
    assert not blocked.flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert w.draft.raw["state"]["news"] == news.state(FETCH)["news"]


def test_a_tick_changes_the_state_and_the_saved_fetch(sitting, tmp_path):
    _, w = sitting
    w.use(d.fetched(w.draft, FETCH).value)
    w.items.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
    assert [i["title"] for i in w.draft.raw["state"]["news"]] == ["Invented headline 1", "Invented headline 4"]
    saved = news.load(d.fetch_file(tmp_path / "case.json")).value
    assert [i.kept for i in saved.items] == [True, False, False, True]
    assert json.loads(w.state_text.toPlainText()) == w.draft.raw["state"]


def test_an_earlier_as_of_day_unticks_what_lies_after_it(sitting):
    _, w = sitting
    w.use(d.fetched(w.draft, FETCH).value)
    w.as_of.setText("2026-01-05")
    w.regard()
    assert [line[0] for line in cells(w.items)] == ["", "after the as-of date", "after the as-of date", ""]
    assert [i["title"] for i in w.draft.raw["state"]["news"]] == ["Invented headline 1", "Invented headline 4"]


def test_what_each_judge_is_sent_is_shown_and_follows_the_question(sitting):
    _, w = sitting
    assert list(w.sent) == ["one", "two", "three"]
    expected = dict(d.sent(w.draft, w.judges))
    assert {name: box.toPlainText() for name, box in w.sent.items()} == expected
    w.instructions.setPlainText("Does it fall?")
    w.apply()
    assert json.loads(w.sent["one"].toPlainText())["questions"]["yes"]["instructions"] == "Does it fall?"


def test_the_question_fields_show_the_first_question_and_say_when_there_are_more(tmp_path, app):
    shutil.copy(TUTORIAL / "nvidia-jev.json", tmp_path / "nvidia-jev.json")
    w = Play(d.opened(tmp_path / "nvidia-jev.json").value,
             judges={"jev": Sealed(TypeSafe()), "kairos": Sealed(Kairos()), "decisions": Sealed(Decisions())},
             fetcher=no_fetch)
    try:
        assert w.question_id.text() == "direction" and w.kind.currentText() == "choice"
        assert w.criteria.toPlainText().splitlines()[0] == "fall: NVDA closes more than 3% lower"
        assert [w.option.itemText(i) for i in range(w.option.count())] == ["fall", "flat", "rise"]
        assert w.option.currentText() == "fall"
        assert not w.more.isVisibleTo(w)
        w.option.setCurrentText("rise")
        w.apply()
        assert w.draft.raw["target"] == {"choice": "direction", "option": "rise"}
    finally:
        w.close()


# --- C6: the shipped gold ledger through the window, no call ------------------------------------------------


def test_the_gold_case_shows_three_judges_from_the_shipped_ledger_and_asks_nothing(tmp_path, app):
    for name in ("gold-jev.json", "gold.ledger.jsonl"):
        shutil.copy(TUTORIAL / name, tmp_path / name)
    before = (tmp_path / "gold.ledger.jsonl").read_bytes()
    sealed = {"jev": Sealed(TypeSafe()), "kairos": Sealed(Kairos()), "decisions": Sealed(Decisions())}
    w = Play(d.opened(tmp_path / "gold-jev.json").value, judges=sealed, fetcher=no_fetch)
    try:
        said = cells(w.table)
        assert said == model.cells(library(w, floors=True))[0]
        assert [(line[0], line[2]) for line in said] == [("jev", "0.25"), ("kairos", "0.27"), ("decisions", "0.00")]
        assert all(line[5] == "0 new calls, 10 cached" for line in said)
        assert not w.once_button.isEnabled() and "nothing left to ask" in w.once_button.text()
        assert all(j.asked == [] for j in sealed.values())
        assert (tmp_path / "gold.ledger.jsonl").read_bytes() == before
    finally:
        w.close()


# --- C11: a button asks what its label says -----------------------------------------------------------------


def test_ask_once_on_three_judges_asks_three_calls_and_writes_three_rows(sitting, app, tmp_path):
    the_rules, w = sitting
    assert w.once_button.text() == "Ask once · Pay: 3 calls, at most $0.0000"
    assert w.floors_button.text() == "The floors · Pay: 30 calls, at most $0.0000"
    w.once_button.click()
    pump(app, lambda: not w.running)
    assert counts(the_rules) == [ONCE, ONCE, ONCE]
    assert len(rows(w)) == 3
    assert casefile.load(tmp_path / "case.json").value.case == d.spec(w.draft).value.case  # what was asked is on disk
    assert not w.once_button.isEnabled() and "nothing left to ask" in w.once_button.text()
    assert w.floors_button.text() == "The floors · Pay: 27 calls, at most $0.0000"
    assert [line[2] for line in cells(w.table)] == ["0.62", "0.62", "0.62"]


def test_the_floors_ask_nine_more_a_judge(sitting, app):
    the_rules, w = sitting
    w.once_button.click()
    pump(app, lambda: not w.running)
    w.floors_button.click()
    pump(app, lambda: not w.running)
    assert counts(the_rules) == [FLOORS, FLOORS, FLOORS]
    assert len(rows(w)) == 30
    assert cells(w.table) == model.cells(library(w, floors=True))[0]
    assert "order floor" in cells(w.table)[0][4]
    assert not w.floors_button.isEnabled()


def test_only_the_ticked_judges_are_asked(sitting, app):
    the_rules, w = sitting
    w.asked_of["two"].setChecked(False)
    assert w.once_button.text() == "Ask once · Pay: 2 calls, at most $0.0000"
    w.once_button.click()
    pump(app, lambda: not w.running)
    assert counts(the_rules) == [1, 0, 1]
    assert [line[0] for line in cells(w.table)] == ["one", "two", "three"]  # the row stays; it reads the ledger


def test_stop_leaves_the_rest_quoted(sitting, app):
    the_rules, w = sitting
    the_rules["one"].hold(2, lambda: w.halt.is_set())
    w.floors_button.click()
    pump(app, lambda: the_rules["one"].count >= 3)
    assert w.running and w.stop_button.isVisibleTo(w)
    assert not w.state_text.isEnabled()  # the case cannot change under a run
    w.stop_button.click()
    pump(app, lambda: not w.running)
    written = len(rows(w))
    assert 2 <= written < 30
    assert counts(the_rules)[1:] == [0, 0]  # no further call started
    assert w.floors_button.text() == f"The floors · Pay: {30 - written} calls, at most $0.0000"
    assert "stopped" in w.note.text().lower()
    assert w.state_text.isEnabled()


def test_closing_the_window_mid_run_ends_it_and_keeps_what_was_asked(tmp_path, app):
    the_rules = rules()
    w = Play(Draft(RAW, path=tmp_path / "case.json"), judges={n: r.judge for n, r in the_rules.items()},
             fetcher=no_fetch, workers=2)
    the_rules["one"].hold(2, lambda: w.halt.is_set())
    w.floors_button.click()
    pump(app, lambda: the_rules["one"].count >= 3)
    w.close()
    assert not w.running
    written = len(load(tmp_path / "case.ledger.jsonl").value)
    assert 2 <= written < 30
    again = Play(d.opened(tmp_path / "case.json").value, judges={n: r.judge for n, r in the_rules.items()},
                 fetcher=no_fetch)
    try:
        assert again.floors_button.text() == f"The floors · Pay: {30 - written} calls, at most $0.0000"
    finally:
        again.close()


def test_a_click_after_the_case_changed_shows_the_new_quote_and_asks_nothing(sitting, app):
    the_rules, w = sitting
    w.once_button.click()
    pump(app, lambda: not w.running)
    assert "nothing left to ask" in w.once_button.text()
    w.instructions.setPlainText("Does it fall?")  # typed, and not yet taken in
    w.ask(floors=True)
    assert not w.running and counts(the_rules) == [1, 1, 1]
    assert w.floors_button.text() == "The floors · Pay: 30 calls, at most $0.0000"  # a new question: nothing is cached
    assert "changed" in w.note.text()
    w.floors_button.click()
    pump(app, lambda: not w.running)
    assert counts(the_rules) == [11, 11, 11]


# --- the news, fetched from the window ----------------------------------------------------------------------


class Provider:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def __call__(self, provider, query, start, end, count, *, as_of=None):
        self.asked.append((provider, query, start, end, count, as_of))
        return self.answer


def fill(w, query="invented query"):
    w.query.setText(query)
    w.start.setText("2026-01-01")
    w.end.setText("2026-01-07")
    w.as_of.setText("2026-01-07")
    w.count.setText("4")


def test_fetch_asks_the_provider_once_saves_the_file_and_fills_the_items(tmp_path, app):
    provider = Provider(Ok(FETCH))
    w = Play(Draft(RAW, path=tmp_path / "case.json"), judges={n: r.judge for n, r in rules().items()},
             fetcher=provider)
    try:
        fill(w)
        assert w.fetch_button.text() == "Fetch · 1 request to hn"
        assert provider.asked == []
        w.fetch_button.click()
        pump(app, lambda: not w.running)
        assert provider.asked == [("hn", "invented query", "2026-01-01", "2026-01-07", 4, "2026-01-07")]
        assert news.load(d.fetch_file(tmp_path / "case.json")).value == FETCH
        assert len(cells(w.items)) == 4
        assert w.draft.raw["state"]["news"] == news.state(FETCH)["news"]
        assert casefile.load(tmp_path / "case.json").value.case.state["news"] == news.state(FETCH)["news"]
        assert "Kept: 3 of 4" in w.items_note.text()
    finally:
        w.close()


def test_a_fetch_that_fails_says_why_and_changes_nothing(tmp_path, app):
    provider = Provider(Err("hn: HTTP 503: invented outage"))
    w = Play(Draft(RAW, path=tmp_path / "case.json"), judges={n: r.judge for n, r in rules().items()},
             fetcher=provider)
    try:
        fill(w)
        w.fetch_button.click()
        pump(app, lambda: not w.running)
        assert "HTTP 503" in w.note.text()
        assert w.draft.fetch is None and not d.fetch_file(tmp_path / "case.json").exists()
    finally:
        w.close()


def test_a_range_that_is_no_range_is_refused_before_the_provider_is_asked(tmp_path, app):
    provider = Provider(Ok(FETCH))
    w = Play(Draft(RAW, path=tmp_path / "case.json"), judges={n: r.judge for n, r in rules().items()},
             fetcher=provider)
    try:
        fill(w)
        w.end.setText("yesterday")
        w.fetch_button.click()
        assert not w.running and provider.asked == []
        assert "YYYY-MM-DD" in w.note.text()
    finally:
        w.close()


# --- out of the window --------------------------------------------------------------------------------------


def test_a_case_saved_from_the_window_is_a_case_file_and_opens_in_the_desk(sitting, app, tmp_path):
    the_rules, w = sitting
    w.use(d.fetched(w.draft, FETCH).value)
    w.once_button.click()
    pump(app, lambda: not w.running)
    there = tmp_path / "kept" / "nvda.json"
    w.save_as(there)
    assert w.draft.path == there and str(there) in w.place.text()
    spec = casefile.load(there).value
    assert spec.case == d.spec(w.draft).value.case
    assert len(load(spec.ledger).value) == 3  # the ledger came along
    assert news.load(d.fetch_file(there)).value == w.draft.fetch

    w.desk_judge.setCurrentText("two")
    desk = w.open_desk()
    try:
        assert isinstance(desk, Desk) and desk.pay
        assert desk.spec.judge is the_rules["two"].judge
        assert desk.spec.case == spec.case and desk.spec.ledger == spec.ledger
        assert desk.pay_button is not None and desk.pay_button.text().startswith("Pay: ")
        assert counts(the_rules) == [1, 1, 1]  # opening the desk asks nothing
    finally:
        desk.close()


def test_the_desks_judge_is_the_case_files_judge(tmp_path, app, monkeypatch):
    for name in ("TYPESAFE_API_KEY", "KAIROS_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "invented")
    w = Play(Draft(RAW, path=tmp_path / "case.json"), fetcher=no_fetch)
    try:
        assert w.desk_judge.currentText() == "jev"
        w.desk_judge.setCurrentText("decisions")
        assert w.draft.raw["judge"] == {"kind": "decisions"}
        assert d.spec(w.draft).value.judge == Decisions()
    finally:
        w.close()


def test_movedby_play_opens_the_window_and_asks_nothing(tmp_path, app, monkeypatch, capsys):
    monkeypatch.setattr(play_window, "loop", lambda _: 0)
    monkeypatch.setattr(desk_window, "loop", lambda _: 0)
    shutil.copy(TUTORIAL / "nvidia-jev.json", tmp_path / "nvidia-jev.json")
    shutil.copy(TUTORIAL / "nvidia.ledger.jsonl", tmp_path / "nvidia.ledger.jsonl")
    before = (tmp_path / "nvidia.ledger.jsonl").read_bytes()
    try:
        assert main(["play", str(tmp_path / "nvidia-jev.json")]) == 0
        opened = play_window.OPEN[-1]
        assert opened.draft.path == tmp_path / "nvidia-jev.json"
        assert main(["play"]) == 0
        assert play_window.OPEN[-1].draft.path is None
        assert main(["play", str(tmp_path / "new" / "case.json")]) == 0  # a place that does not exist yet
        assert play_window.OPEN[-1].draft.path == tmp_path / "new" / "case.json"
        assert not (tmp_path / "new").exists()  # nothing is written by opening
    finally:
        for w in list(play_window.OPEN):
            w.close()
    assert (tmp_path / "nvidia.ledger.jsonl").read_bytes() == before
    (tmp_path / "broken.json").write_text("{")
    assert main(["play", str(tmp_path / "broken.json")]) == 1
    assert "not JSON" in capsys.readouterr().err
