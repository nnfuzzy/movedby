"""Stopping a paid run: `explain(..., stop=...)`.

`stop` is asked before each call starts. Once it says yes, no further call starts, the calls
on their way finish and are written, and the result is `Err(Stopped(written, left))`. Running
again asks exactly what was left, and the reading is that of a run nobody stopped.
"""

import threading
import time

import pytest

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.estimators import Exact, LeaveOneOut
from movedby.judges import Function, Price
from movedby.judges.base import Served
from movedby.ledger import load
from movedby.report import problem_text
from movedby.result import Err, Ok
from movedby.run import REPEATS, Budget, Explanation, Quote, Stopped, explain
from movedby.target import P

HEADS = ["a rises", "b falls", "c flat", "d noise", "e waits"]
WEIGHT = {"a rises": 0.3, "b falls": -0.1, "c flat": 0.0, "d noise": 0.02, "e waits": 0.05}
CASE = Case({"headlines": HEADS}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(5)),
            {"yes": {"type": "noul", "instructions": "?"}})
PLAN = 32 + (REPEATS - 1) + 5  # every coalition, the further repeats of the full state, five other orders
WORKERS = [1, 4]


class Counting:
    """An additive judge that counts its calls; `slow` makes a call take a moment, `fail_on` fails one."""

    def __init__(self, slow: float = 0.0, fail_on: int | None = None):
        self.lock = threading.Lock()
        self.count = 0
        self.slow, self.fail_on = slow, fail_on
        self.judge = Function(self.answer, name="additive", version="1")

    def answer(self, state, questions):
        with self.lock:
            self.count += 1
            mine = self.count
        if self.slow:
            time.sleep(self.slow)
        if mine == self.fail_on:
            raise RuntimeError("provider down")
        return {"yes": NoulAnswer(0.4 + sum(WEIGHT[h] for h in state["headlines"]))}


class After:
    """A `stop` that says no `n` times and yes from then on, and counts how often it was asked."""

    def __init__(self, n: int):
        self.lock = threading.Lock()
        self.n, self.asked = n, 0

    def __call__(self) -> bool:
        with self.lock:
            self.asked += 1
            return self.asked > self.n


def run(judge, ledger, pay=True, **kw):
    return explain(judge, CASE, P("yes"), Exact(), ledger=ledger, line=0.05, pay=pay, **kw)


def stopped(result) -> Stopped:
    assert isinstance(result, Err), result
    assert isinstance(result.error, Stopped), result.error
    return result.error


def rows(ledger):
    return load(ledger).value


# --- C3 --------------------------------------------------------------------------------------


def test_the_plan_has_the_size_the_tests_count_with(tmp_path):
    assert run(Counting().judge, tmp_path / "l.jsonl", pay=False).value.calls == PLAN == 41


@pytest.mark.parametrize("workers", WORKERS)
def test_stop_before_the_first_call_asks_nothing_and_writes_no_ledger(workers, tmp_path):
    counting, ledger = Counting(), tmp_path / "l.jsonl"
    halt = stopped(run(counting.judge, ledger, stop=lambda: True, workers=workers))
    assert halt == Stopped(written=0, left=PLAN)
    assert counting.count == 0
    assert not ledger.exists()


@pytest.mark.parametrize("workers", WORKERS)
@pytest.mark.parametrize("n", [1, 5, 30])
def test_no_call_starts_once_stop_has_said_yes(workers, n, tmp_path):
    counting, ledger, stop = Counting(), tmp_path / "l.jsonl", After(n)
    halt = stopped(run(counting.judge, ledger, stop=stop, workers=workers))
    assert counting.count == n  # as many calls as stop said no to
    assert halt == Stopped(written=n, left=PLAN - n)
    assert len(rows(ledger)) == n  # every call that was asked is a row
    assert stop.asked == n + 1  # after its yes it is not asked again


@pytest.mark.parametrize("workers", WORKERS)
def test_a_second_run_asks_exactly_what_was_left_and_reads_as_a_run_nobody_stopped(workers, tmp_path):
    counting, ledger = Counting(), tmp_path / "l.jsonl"
    halt = stopped(run(counting.judge, ledger, stop=After(7), workers=workers))
    match run(counting.judge, ledger, pay=False):
        case Ok(Quote() as q):
            assert (q.calls, q.cached) == (halt.left, halt.written)
        case other:
            raise AssertionError(other)
    resumed = run(counting.judge, ledger, workers=workers).value
    assert isinstance(resumed, Explanation)
    assert counting.count == PLAN  # nothing asked twice
    keys = [r["key"] for r in rows(ledger)]
    assert len(keys) == len(set(keys)) == PLAN
    whole = run(Counting().judge, tmp_path / "whole.jsonl", workers=workers).value
    assert (resumed.attribution, resumed.floors, resumed.reading, resumed.game) == (
        whole.attribution, whole.floors, whole.reading, whole.game)


@pytest.mark.parametrize("workers", WORKERS)
def test_a_run_can_be_stopped_more_than_once(workers, tmp_path):
    counting, ledger = Counting(), tmp_path / "l.jsonl"
    first = stopped(run(counting.judge, ledger, stop=After(10), workers=workers))
    second = stopped(run(counting.judge, ledger, stop=After(10), workers=workers))
    assert (first, second) == (Stopped(10, PLAN - 10), Stopped(10, PLAN - 20))
    assert isinstance(run(counting.judge, ledger, workers=workers).value, Explanation)
    assert counting.count == PLAN


def test_calls_on_their_way_finish_and_are_written(tmp_path):
    counting, ledger, flag = Counting(slow=0.02), tmp_path / "l.jsonl", threading.Event()

    def watched(state, questions):
        answer = counting.answer(state, questions)
        if counting.count >= 6:
            flag.set()  # someone presses Stop while calls are on their way
        return answer

    judge = Function(watched, name="additive", version="1")
    halt = stopped(run(judge, ledger, stop=flag.is_set, workers=4))
    assert 6 <= counting.count <= 6 + 4  # the calls that were on their way, and none after them
    assert halt.written == len(rows(ledger)) == counting.count
    assert halt.left == PLAN - counting.count
    assert all(r["error"] is None for r in rows(ledger))


@pytest.mark.parametrize("workers", WORKERS)
def test_a_stop_that_never_says_yes_changes_nothing(workers, tmp_path):
    counting = Counting()
    told = run(counting.judge, tmp_path / "l.jsonl", stop=lambda: False, workers=workers).value
    plain = run(Counting().judge, tmp_path / "plain.jsonl", workers=workers).value
    assert isinstance(told, Explanation)
    assert counting.count == PLAN
    assert (told.attribution, told.floors, told.reading) == (plain.attribution, plain.floors, plain.reading)


def test_a_stop_that_says_yes_after_the_last_call_started_is_no_stop(tmp_path):
    result = run(Counting().judge, tmp_path / "l.jsonl", stop=After(PLAN), workers=1)
    assert isinstance(result.value, Explanation)


def test_a_failed_call_is_a_row_and_not_part_of_what_is_left(tmp_path):
    counting, ledger = Counting(fail_on=2), tmp_path / "l.jsonl"
    halt = stopped(run(counting.judge, ledger, stop=After(4), workers=1))
    assert halt == Stopped(written=4, left=PLAN - 4)
    assert [r["error"] is None for r in rows(ledger)] == [True, False, True, True]
    q = run(counting.judge, ledger, pay=False).value
    assert (q.calls, q.skipped_failed) == (halt.left, 1)


def test_without_pay_stop_is_never_asked(tmp_path):
    def never():
        raise AssertionError("stop was asked although nothing is paid")

    assert isinstance(run(Counting().judge, tmp_path / "l.jsonl", pay=False, stop=never).value, Quote)


def test_with_nothing_left_to_ask_stop_is_never_asked(tmp_path):
    counting, ledger = Counting(), tmp_path / "l.jsonl"
    run(counting.judge, ledger)

    def never():
        raise AssertionError("stop was asked although every answer is in the ledger")

    assert isinstance(run(counting.judge, ledger, stop=never).value, Explanation)
    assert counting.count == PLAN


# --- a judge priced by the token is asked in two parts; stop holds in both --------------------


class Wordy:
    """A per-token judge: the first 20 calls are asked, measured, and the rest gated again."""

    name = "wordy"
    price = Price(per_input_token=1e-9)

    def __init__(self):
        self.count = 0

    def request(self, state, questions):
        return {"url": "wordy:", "body": {"state": state}}

    def send(self, request):
        self.count += 1
        return Ok({})

    def parse(self, body):
        return Ok(Served({"yes": NoulAnswer(0.5)}, "wordy-1", {"input_tokens": 30}))


def wordy_run(judge, ledger, **kw):
    heads = [f"h{i}" for i in range(38)]
    case = Case({"headlines": heads}, tuple(Fact(h, ("headlines", i), Delete()) for i, h in enumerate(heads)),
                CASE.questions)
    return explain(judge, case, P("yes"), LeaveOneOut(), ledger=ledger, line=0.05, budget=Budget(usd=1.0),
                   repeats=1, shuffles=0, workers=1, **kw)


@pytest.mark.parametrize("n", [5, 20, 27])
def test_a_stop_in_either_part_of_a_per_token_run_counts_the_whole_plan(n, tmp_path):
    judge, ledger = Wordy(), tmp_path / "w.jsonl"
    assert wordy_run(judge, ledger).value.calls == 40
    halt = stopped(wordy_run(judge, ledger, pay=True, stop=After(n)))
    assert halt == Stopped(written=n, left=40 - n)
    assert judge.count == n == len(rows(ledger))
    assert isinstance(wordy_run(judge, ledger, pay=True).value, Explanation)
    assert judge.count == 40


# --- the words ---------------------------------------------------------------------------------


def test_a_stopped_run_says_what_was_written_what_is_left_and_how_to_go_on():
    said = problem_text(Stopped(written=12, left=29))
    assert "12 calls" in said and "29" in said
    assert "run again" in said
    assert "1 call was" in problem_text(Stopped(written=1, left=40))
