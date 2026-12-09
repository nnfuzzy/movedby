"""The live sitting, offscreen: the bill as a button, answers landing, Stop, close and resume (C4).

The judge is a Python function that takes a moment to answer; nothing here reaches a network.
The button exists only when the desk is opened with `pay=True`. Its label is the library's
quote sentence, and a click is the only thing that starts a call.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import threading  # noqa: E402
import time  # noqa: E402
from dataclasses import replace  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton  # noqa: E402

from movedby import desk  # noqa: E402
from movedby.answers import NoulAnswer  # noqa: E402
from movedby.case import Case, Delete, Fact  # noqa: E402
from movedby.casefile import Spec  # noqa: E402
from movedby.cli import main  # noqa: E402
from movedby.desk import window  # noqa: E402
from movedby.desk.model import landed, read  # noqa: E402
from movedby.desk.strip import forming  # noqa: E402
from movedby.desk.window import Desk  # noqa: E402
from movedby.estimators import Exact  # noqa: E402
from movedby.judges import Function, Price  # noqa: E402
from movedby.judges.base import Missing, Served  # noqa: E402
from movedby.ledger import load  # noqa: E402
from movedby.report import pay_text, problem_text, quote_text  # noqa: E402
from movedby.result import Err, Ok  # noqa: E402
from movedby.run import REPEATS, Budget, Explanation, OverBudget, Quote, explain  # noqa: E402
from movedby.target import P  # noqa: E402

HEADS = ["a rises", "b falls", "c flat", "d noise", "e waits"]
WEIGHT = {"a rises": 0.3, "b falls": -0.1, "c flat": 0.0, "d noise": 0.02, "e waits": 0.05}
CASE = Case({"headlines": HEADS}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(5)),
            {"yes": {"type": "noul", "instructions": "?"}})
PLAN = 32 + (REPEATS - 1) + 5


class Slow:
    """An additive judge that takes a moment, counts its calls, and can fail some of them once.

    `hold(after, until)` makes every call past the first `after` wait for `until()`. A test that has
    to catch a run under way holds it there, so it does not depend on how fast the machine is.
    """

    def __init__(self, seconds: float = 0.02, fail: frozenset[int] = frozenset()):
        self.lock = threading.Lock()
        self.count, self.seconds, self.fail = 0, seconds, fail
        self.after, self.until = None, None
        self.judge = Function(self.answer, name="additive", version="1")

    def hold(self, after: int, until) -> None:
        self.after, self.until = after, until

    def free(self) -> None:
        self.after, self.until = None, None

    def answer(self, state, questions):
        with self.lock:
            self.count += 1
            mine = self.count
        end = time.monotonic() + 20
        while self.after is not None and mine > self.after and not self.until() and time.monotonic() < end:
            time.sleep(0.002)
        time.sleep(self.seconds)
        if mine in self.fail:
            raise RuntimeError("provider down")
        return {"yes": NoulAnswer(0.4 + sum(WEIGHT[h] for h in state["headlines"]))}


def spec_of(judge, ledger, budget=Budget(usd=1.0)) -> Spec:
    return Spec(judge=judge, case=CASE, target=P("yes"), estimator=Exact(), line=0.05, monotone=False,
                repeats=REPEATS, shuffles=5, noise_sd=None, budget=budget, ledger=ledger)


def library(spec, **kw):
    return explain(spec.judge, spec.case, spec.target, spec.estimator, ledger=spec.ledger, line=spec.line,
                   budget=spec.budget, repeats=spec.repeats, shuffles=spec.shuffles, **kw)


def quoted(spec, **kw) -> Quote:
    match library(spec, **kw):
        case Ok(Quote() as q):
            return q
        case other:
            raise AssertionError(other)


def rows(spec):
    return load(spec.ledger).value


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def quick_looks(monkeypatch):
    """The window looks at the ledger every 20 ms here, so a run of a fifth of a second is seen under way."""
    monkeypatch.setattr(window, "TICK", 20)


def pump(app, until, seconds: float = 20.0, each=None) -> None:
    """Let the window's timer and events run until `until()` holds."""
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end, "the window did not get there in time"
        app.processEvents()
        if each is not None:
            each()
        time.sleep(0.004)
    app.processEvents()


def buttons(w):
    return [b for b in w.findChildren(QPushButton) if b.isVisibleTo(w)]


@pytest.fixture
def sitting(tmp_path, app):
    """A slow judge, its spec, and a window opened with the Pay button."""
    slow = Slow()
    spec = spec_of(slow.judge, tmp_path / "l.jsonl")
    w = Desk(spec, pay=True, workers=4)
    yield slow, spec, w
    w.close()


# --- before the click ----------------------------------------------------------------------------


def test_before_the_click_nothing_was_asked_and_no_ledger_exists(sitting):
    slow, spec, w = sitting
    assert slow.count == 0
    assert not spec.ledger.exists()
    assert not w.running
    assert [b.text() for b in buttons(w)] == [pay_text(quoted(spec))] == [f"Pay: {PLAN} calls, at most $0.0000"]
    assert w.bill.text() == quote_text(quoted(spec))
    assert slow.count == 0


def test_a_case_with_nothing_paid_opens_as_wide_as_one_with_its_figures(sitting, tmp_path, app):
    slow, spec, w = sitting
    library(spec, pay=True)
    paid = Desk(spec)
    assert paid.chart is not None
    assert w.page.minimumWidth() == paid.page.minimumWidth() >= paid.chart.width()
    assert w.width() == paid.width()
    paid.close()


def test_without_pay_the_same_case_has_no_button(tmp_path, app):
    slow = Slow()
    w = Desk(spec_of(slow.judge, tmp_path / "l.jsonl"))
    assert w.findChildren(QPushButton) == []
    assert "never asks" in w.note.text()
    assert slow.count == 0


def test_no_field_takes_a_key(sitting):
    _, _, w = sitting
    assert w.findChildren(QLineEdit) == []


def test_the_label_of_a_judge_without_a_price_says_so(tmp_path, app):
    class Unpriced:
        name = "unpriced"
        price = Price()

        def request(self, state, questions):
            return {"url": "unpriced:", "body": {"state": state}}

        def send(self, request):
            return Ok({})

        def parse(self, body):
            return Ok(Served({"yes": NoulAnswer(0.5)}, "unpriced-1", {}))

    spec = spec_of(Unpriced(), tmp_path / "l.jsonl", Budget(usd=None, calls=PLAN))
    w = Desk(spec, pay=True)
    assert [b.text() for b in buttons(w)] == [f"Pay: {PLAN} calls, no price known"]
    w.close()


def test_a_cap_below_the_plan_shows_the_refusal_and_offers_no_button(tmp_path, app):
    slow = Slow()
    spec = spec_of(slow.judge, tmp_path / "l.jsonl", Budget(usd=1.0, calls=10))
    w = Desk(spec, pay=True)
    assert buttons(w) == []
    assert w.note.text() == problem_text(OverBudget(quoted(spec), spec.budget))
    assert "over the budget" in w.note.text()
    assert slow.count == 0 and not spec.ledger.exists()
    w.close()


# --- the click ---------------------------------------------------------------------------------


def test_the_click_pays_the_plan_and_the_reading_is_a_headless_runs(sitting, tmp_path, app):
    slow, spec, w = sitting
    seen, counted, notes, stale = set(), set(), set(), []
    looked = threading.Event()
    slow.hold(8, looked.is_set)

    def watch():
        seen.add(w.ledger.rowCount())
        if w.running and w.ledger.rowCount() >= 5:
            looked.set()
        counted.add(w.counter.text())
        if w.running:
            notes.add(w.note.text())
            n = w.ledger.rowCount()  # this ledger holds one plan, so every row of the file is the plan's
            if not w.ledger_note.text().startswith(f"{n} of the {n} rows"):
                stale.append((n, w.ledger_note.text()))

    w.pay_button.click()
    assert w.running
    assert not w.switch.isEnabled()  # the target stays what was paid for while the run goes
    pump(app, lambda: not w.running, each=watch)
    assert slow.count == PLAN == len(rows(spec))
    assert any(0 < n < PLAN for n in seen)  # the table was seen with some of its rows and not all
    assert any(text.endswith(f"of {PLAN} asked") for text in counted)
    assert notes == {window.GOING}  # while the run goes the page says so, and not that nothing is asked
    assert stale == []  # the sentence over the ledger counts the rows that are in the table
    assert w.ledger.rowCount() == PLAN
    assert w.view.left == 0 and buttons(w) == []
    assert w.switch.isEnabled()
    headless = spec_of(Slow(seconds=0).judge, tmp_path / "headless.jsonl")
    whole = library(headless, pay=True).value
    assert isinstance(whole, Explanation)
    shown = w.view.explanation
    assert (shown.attribution, shown.floors, shown.reading, shown.game) == (
        whole.attribution, whole.floors, whole.reading, whole.game)
    assert w.strip is not None and w.chart is not None


def test_the_floors_form_while_the_answers_land(sitting, app):
    slow, spec, w = sitting
    sizes = set()
    formed = threading.Event()
    slow.hold(PLAN - 5, formed.is_set)

    def watch():
        if w.strip is not None and w.running:
            fig = w.strip.figure
            sizes.add(sum(len(c.get_offsets()) for c in fig.axes[0].collections))
            formed.set()

    w.pay_button.click()
    pump(app, lambda: not w.running, each=watch)
    assert sizes, "no strip was shown while the run was going"
    assert min(sizes) < REPEATS + 5  # seen with fewer dots than the finished floors have


# --- Stop, and paying again ------------------------------------------------------------------------


def test_stop_keeps_what_was_asked_and_quotes_what_is_left(sitting, app):
    slow, spec, w = sitting
    slow.hold(8, lambda: w.halt.is_set())
    w.pay_button.click()
    pump(app, lambda: w.ledger.rowCount() >= 5)
    assert [b.text() for b in buttons(w)] == ["Stop"]
    w.stop_button.click()
    pump(app, lambda: not w.running)
    asked = slow.count
    assert 5 <= asked < PLAN
    assert len(rows(spec)) == asked == w.ledger.rowCount()  # asked equals rows
    left = quoted(spec)
    assert left.calls == PLAN - asked  # the new quote is the plan minus the rows
    assert [b.text() for b in buttons(w)] == [pay_text(left)]
    assert f"{asked} calls were asked" in w.said.text() and "stopped" in w.said.text()
    time.sleep(0.05)
    app.processEvents()
    assert slow.count == asked  # nothing goes on without a click

    slow.free()
    w.pay_button.click()
    pump(app, lambda: not w.running)
    assert slow.count == PLAN  # paying again brings the total to exactly the plan
    keys = [r["key"] for r in rows(spec)]
    assert len(keys) == len(set(keys)) == PLAN  # no request twice
    assert w.view.explanation is not None and buttons(w) == []


def test_closing_the_window_mid_run_leaves_the_same_state_as_stop(tmp_path, app):
    slow = Slow()
    spec = spec_of(slow.judge, tmp_path / "l.jsonl")
    w = Desk(spec, pay=True, workers=4)
    slow.hold(8, lambda: w.halt.is_set())
    w.pay_button.click()
    pump(app, lambda: w.ledger.rowCount() >= 5)
    w.close()
    assert not w.running  # the close waited for the calls on their way
    asked = slow.count
    assert 5 <= asked < PLAN
    assert len(rows(spec)) == asked
    assert quoted(spec).calls == PLAN - asked
    time.sleep(0.05)
    app.processEvents()
    assert slow.count == asked


# --- failed calls, and a refused key ---------------------------------------------------------------


def test_failed_calls_are_rows_that_are_shown_and_asked_again_only_on_a_click(tmp_path, app):
    slow = Slow(fail=frozenset({3, 7}))
    spec = spec_of(slow.judge, tmp_path / "l.jsonl")
    w = Desk(spec, pay=True, workers=1)
    w.pay_button.click()
    pump(app, lambda: not w.running)
    assert slow.count == PLAN == len(rows(spec)) == w.ledger.rowCount()
    errors = [w.ledger.item(r, 7).text() for r in range(PLAN) if w.ledger.item(r, 7).text()]
    assert len(errors) == 2 and all("provider down" in e for e in errors)
    assert "2 calls have no answer" in w.note.text()
    assert w.view.explanation is None
    again = quoted(spec, retry_failed=True)
    assert again.calls == 2
    assert [b.text() for b in buttons(w)] == [pay_text(again)] == ["Pay: 2 calls, at most $0.0000"]
    time.sleep(0.05)
    app.processEvents()
    assert slow.count == PLAN  # nothing is asked again without a click

    w.pay_button.click()
    pump(app, lambda: not w.running)
    assert slow.count == PLAN + 2
    assert w.view.explanation is not None and buttons(w) == []
    w.close()


def test_a_refused_key_shows_the_refusal_and_writes_no_row(tmp_path, app):
    class Locked:
        name = "locked"
        price = Price(per_call=0.001)
        sent = 0

        def request(self, state, questions):
            return {"url": "locked:", "body": {"state": state}}

        def send(self, request):
            Locked.sent += 1
            return Err(Missing("LOCKED_API_KEY"))

        def parse(self, body):
            raise AssertionError("nothing came back to parse")

    spec = spec_of(Locked(), tmp_path / "l.jsonl")
    w = Desk(spec, pay=True, workers=4)
    label = pay_text(quoted(spec))
    w.pay_button.click()
    pump(app, lambda: not w.running)
    assert Locked.sent == 1  # the first call goes out alone, and nothing after it
    assert not spec.ledger.exists()
    assert "no access to the judge" in w.said.text() and "LOCKED_API_KEY" in w.said.text()
    assert [b.text() for b in buttons(w)] == [label]  # the bill is what it was
    w.close()


# --- the two ways in ------------------------------------------------------------------------------


def test_show_opens_the_live_sitting_only_when_told(tmp_path, app, monkeypatch):
    monkeypatch.setattr(window, "loop", lambda _: 0)
    slow = Slow()
    spec = spec_of(slow.judge, tmp_path / "l.jsonl")
    for pay, labels in ((False, []), (True, [f"Pay: {PLAN} calls, at most $0.0000"])):
        assert desk.show(spec.judge, spec.case, spec.target, spec.estimator, ledger=spec.ledger,
                         line=spec.line, pay=pay) == 0
        opened = window.OPEN[-1]
        assert [b.text() for b in buttons(opened)] == labels
        opened.close()
    assert slow.count == 0


def test_movedby_desk_pay_opens_the_button_and_asks_nothing(tmp_path, app, monkeypatch):
    import json

    monkeypatch.setattr(window, "loop", lambda _: 0)
    monkeypatch.syspath_prepend(os.path.dirname(__file__))
    case = tmp_path / "case.json"
    case.write_text(json.dumps({
        "judge": {"kind": "function", "ref": "cli_judges:against", "version": "1"},
        "state": {"headlines": ["Yields rise", "Fed holds"]},
        "list_facts": [{"path": ["headlines"], "prefix": "h"}],
        "questions": {"against": {"type": "noul", "instructions": "Does a headline push against?"}},
        "target": {"p": "against"}, "estimator": "exact", "line": 0.05,
    }))
    assert main(["desk", str(case)]) == 0
    assert window.OPEN[-1].findChildren(QPushButton) == []
    window.OPEN[-1].close()
    assert main(["desk", str(case), "--pay"]) == 0
    opened = window.OPEN[-1]
    assert [b.text().split(":")[0] for b in buttons(opened)] == ["Pay"]
    assert not (tmp_path / "case.ledger.jsonl").exists()
    opened.close()


# --- the parts, without a window --------------------------------------------------------------------


def test_the_pay_label_is_the_quote_in_a_few_words():
    assert pay_text(Quote(calls=179, cached=0, skipped_failed=0, upper_usd=0.0215)) == "Pay: 179 calls, at most $0.0215"
    assert pay_text(Quote(calls=22, cached=3, skipped_failed=0, upper_usd=None)) == "Pay: 22 calls, no price known"
    assert pay_text(Quote(calls=1, cached=40, skipped_failed=0, upper_usd=2.5)) == "Pay: 1 call, at most $2.50"


def test_a_view_with_calls_left_carries_the_quote_and_the_gates_word(tmp_path):
    slow = Slow()
    spec = spec_of(slow.judge, tmp_path / "l.jsonl")
    view = read(spec)
    assert view.quote == quoted(spec) and view.refusal is None
    capped = read(replace(spec, budget=Budget(usd=1.0, calls=3)))
    assert capped.refusal == problem_text(OverBudget(capped.quote, Budget(usd=1.0, calls=3)))
    assert slow.count == 0


def test_the_answers_that_have_landed_are_the_floors_so_far(tmp_path):
    slow = Slow(seconds=0)
    spec = spec_of(slow.judge, tmp_path / "l.jsonl")
    whole = library(spec, pay=True).value
    every = read(spec).rows
    repeats, orders = landed(spec, spec.target, every)
    assert sorted(repeats) == sorted(whole.floors.repeats)
    assert sorted(orders) == sorted(whole.floors.shuffles)
    some_repeats, some_orders = landed(spec, spec.target, every[:20])
    assert len(some_repeats) <= len(repeats) and len(some_orders) <= len(orders)
    assert landed(spec, spec.target, ()) == ((), ())


def test_the_forming_strip_has_the_dots_and_no_line_yet():
    fig = forming((0.61, 0.58), (0.4,), "p(yes)", scale=(0.0, 1.0))
    ax = fig.axes[0]
    found = {c.get_label(): [float(x) for x, _ in c.get_offsets()] for c in ax.collections}
    assert found == {"_repeats": [0.61, 0.58], "_orders": [0.4]}
    assert [p for p in ax.patches if p.get_label() == "_band"] == []
    words = " ".join(" ".join(t.get_text().split()) for t in fig.texts)
    assert "2 answers to the same request and 1 in another order so far" in words
    assert "The line is drawn when every answer is in." in words


def test_the_readmes_pay_picture_says_what_the_window_says(tmp_path, app):
    """`docs/desk-pay.png` is the NVIDIA case opened to pay on its first 60 answers; `docs/desk.md` quotes its bill."""
    import importlib.util
    from pathlib import Path

    from desk_cases import shipped

    root = Path(__file__).parent.parent
    found = importlib.util.spec_from_file_location("desk_picture_for_the_test", root / "tools" / "desk_picture.py")
    assert found is not None and found.loader is not None
    tool = importlib.util.module_from_spec(found)
    found.loader.exec_module(tool)

    whole = shipped("nvidia", "jev", tmp_path)
    spec = replace(whole, ledger=tool.first(whole.ledger, "jev", 60))
    w = Desk(spec, pay=True)
    try:
        assert w.pay_button is not None
        assert w.pay_button.text() == "Pay: 117 calls, at most $0.0051"
        assert w.bill.text() == "117 new calls, 60 cached; at most $0.0051"
        assert w.view.explanation is None
        assert w.ledger.rowCount() == 60
    finally:
        w.close()
    assert spec.judge.asked == []  # opening the window to pay asks nothing
    readme = " ".join((root / "docs" / "desk.md").read_text().split())  # the desk's page, out of the README
    assert "holds 60 of its 177 answers" in readme
    assert "the bill reads 117 new calls, 60 cached" in readme
    assert "Pay: 117 calls, at most $0.0051" in readme
    assert (root / "docs" / "desk.png").exists() and (root / "docs" / "desk-pay.png").exists()
