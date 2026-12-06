"""The guards a paid run rests on: access, the ledger, what counts as spent, and inputs that make no sense.

Each of these was found by review on 2026-11-28 (a silent-failure read and a mutation run),
not by a failing user: none had a test, and most had a bug behind them.
"""

import json
import threading
from concurrent.futures import Future

import pytest

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.estimators import Exact, LeaveOneOut, Orders, Stories
from movedby.judges import Function, Served
from movedby.judges.base import Missing, OutOfRange, Price, Transport
from movedby.ledger import append, load
from movedby.result import Err, Ok
from movedby.run import (
    REPEATS,
    TOKENS_PER_CHAR,
    Budget,
    Explanation,
    Incomplete,
    LedgerTrouble,
    NoAccess,
    OverBudget,
    Quote,
    asks,
    chars,
    explain,
    prepare,
    upper,
)
from movedby.target import P, Policy

HEADS = ["a rises", "b falls", "c flat", "d noise"]
FACTS = tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(4))
CASE = Case({"headlines": HEADS}, FACTS, {"yes": {"type": "noul", "instructions": "?"}})
LOO_PLAN = 6 + (REPEATS - 1) + 5  # both ends, each fact left out, the further repeats, five shuffles


def err(result):
    assert isinstance(result, Err), result
    return result.error


def ok(result):
    assert isinstance(result, Ok), result
    return result.value


class Remote:
    """A judge with the three parts spelled out, so a test can break exactly one of them."""

    name = "remote"
    price = Price(per_call=0.0)

    def __init__(self, send=None, parse=None, usage=None):
        self.sent = []
        self.lock = threading.Lock()
        self.on_send, self.on_parse, self.usage = send, parse, usage

    def request(self, state, questions):
        return {"url": "remote:", "body": {"state": state}}

    def send(self, request):
        with self.lock:
            self.sent.append(request)
        if self.on_send is not None:
            return self.on_send(request)
        return Ok({"n": len(request["body"]["state"]["headlines"]), "usage": {"input_tokens": 50}})

    def parse(self, body):
        if self.on_parse is not None:
            return self.on_parse(body)
        usage = self.usage or body.get("usage", {})
        return Ok(Served({"yes": NoulAnswer(body["n"] / 10)}, "remote-1", usage))


def run(judge, tmp_path, **kw):
    kw.setdefault("line", 0.05)
    kw.setdefault("pay", True)
    estimator = kw.pop("estimator", LeaveOneOut())
    return explain(judge, CASE, P("yes"), estimator, ledger=tmp_path / "l.jsonl", **kw)


def rows(tmp_path):
    path = tmp_path / "l.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


# --- access: a call that never reached the model is no row -------------------------------


REFUSALS = [Missing("REMOTE_API_KEY"), Transport(401, "bad key"), Transport(403, "no")]


@pytest.mark.parametrize("refusal", REFUSALS)
def test_no_access_stops_at_the_first_call_and_writes_nothing(refusal, tmp_path):
    judge = Remote(send=lambda request: Err(refusal))
    problem = err(run(judge, tmp_path, workers=8))
    assert isinstance(problem, NoAccess)
    assert len(judge.sent) == 1  # one call went out before fanning out; no more followed
    assert rows(tmp_path) == []


def test_after_the_key_is_fixed_the_same_run_asks_everything(tmp_path):
    err(run(Remote(send=lambda request: Err(Missing("REMOTE_API_KEY"))), tmp_path))
    fixed = Remote()
    assert isinstance(ok(run(fixed, tmp_path)), Explanation)
    assert len(fixed.sent) == LOO_PLAN  # nothing was left behind as "failed before"


def test_a_server_error_is_a_row_and_is_asked_again_only_when_told(tmp_path):
    problem = err(run(Remote(send=lambda request: Err(Transport(500, "down"))), tmp_path, workers=1))
    assert isinstance(problem, Incomplete)
    assert len(rows(tmp_path)) == LOO_PLAN
    again = Remote()
    assert isinstance(err(run(again, tmp_path)), Incomplete)
    assert again.sent == []
    assert isinstance(ok(run(again, tmp_path, retry_failed=True)), Explanation)


# --- the ledger: a row that cannot be written stops the paying ---------------------------


@pytest.mark.parametrize("workers", [1, 8])
def test_a_ledger_that_cannot_be_written_stops_after_one_call(workers, tmp_path):
    (tmp_path / "file").write_text("in the way")  # a file where the ledger's directory should be
    judge = Remote()
    result = explain(judge, CASE, P("yes"), LeaveOneOut(), ledger=tmp_path / "file" / "l.jsonl", line=0.05,
                     pay=True, workers=workers)
    problem = err(result)
    assert isinstance(problem, LedgerTrouble)
    assert "1 answer" in problem.detail
    assert len(judge.sent) == 1


def test_a_ledger_that_fails_mid_run_cancels_what_is_still_queued(tmp_path, monkeypatch):
    import movedby.run as run_module

    written = []
    started = []
    lock = threading.Lock()
    cancelled = threading.Event()
    cancels = []
    free, plan = 4, 25  # four calls answer at once; the plan has 25, so 24 go through the pool

    def flaky(path, row):
        if len(written) >= 3:
            return Err("disk full")
        written.append(row)
        return append(path, row)

    def held(request):
        # No clock in this test: every call after the first four waits until the run has
        # cancelled its whole queue, so what was queued then can never have started.
        with lock:
            started.append(request)
            mine = len(started)
        if mine > free:
            assert cancelled.wait(timeout=30), "the queue was never cancelled"
        return Ok({"n": len(request["body"]["state"]["headlines"])})

    cancel = Future.cancel

    def counted(future):
        done = cancel(future)
        cancels.append(future)
        if len(cancels) >= plan - 1:  # the run has gone through its whole queue once
            cancelled.set()
        return done

    monkeypatch.setattr(run_module, "append", flaky)
    monkeypatch.setattr(Future, "cancel", counted)
    judge = Remote(send=held)
    workers = 2
    problem = err(run(judge, tmp_path, estimator=Exact(), workers=workers))
    assert isinstance(problem, LedgerTrouble)
    assert "disk full" in problem.detail
    # the four free calls, and at most one held call per worker that was already on its way
    assert free <= len(judge.sent) <= free + workers
    assert len(rows(tmp_path)) == 3
    lost = len(judge.sent) - 3
    assert ("1 answer was" if lost == 1 else f"{lost} answers were") in problem.detail


def test_a_row_that_is_not_a_row_is_an_err_naming_its_line(tmp_path):
    path = tmp_path / "l.jsonl"
    path.write_text('{"key": "k1", "error": null}\n[1, 2]\n{"error": null}\n')
    problem = err(load(path))
    assert "line 2" in problem
    path.write_text('{"key": "k1", "error": null}\n{"error": null}\n')
    assert "line 2" in err(load(path))


def test_a_half_written_last_line_is_skipped_and_the_next_append_removes_it(tmp_path):
    path = tmp_path / "l.jsonl"
    path.write_text('{"key": "k1", "error": null}\n{"key": "k2", "err')  # killed mid-write
    assert load(path) == Ok([{"key": "k1", "error": None}])
    assert append(path, {"key": "k3", "error": None}) == Ok(None)
    assert load(path) == Ok([{"key": "k1", "error": None}, {"key": "k3", "error": None}])
    assert path.read_text().endswith("\n")


def test_append_to_a_place_that_cannot_exist_is_an_err(tmp_path):
    (tmp_path / "file").write_text("x")
    assert isinstance(append(tmp_path / "file" / "l.jsonl", {"key": "k"}), Err)


# --- what a judge hands back cannot break the run ----------------------------------------


def test_a_judge_whose_parse_raises_is_one_failed_row(tmp_path):
    def boom(body):
        raise KeyError("probabilities")

    problem = err(run(Remote(parse=boom), tmp_path, workers=8))
    assert isinstance(problem, Incomplete)
    assert "KeyError" in problem.errors[0]
    assert "raised" in problem.errors[0]
    assert len(rows(tmp_path)) == LOO_PLAN


def test_a_usage_block_that_is_not_numbers_is_dropped_not_raised(tmp_path):
    odd = {"input_tokens": "n/a", "details": {"cached": 1}, "output_tokens": 3}
    got = ok(run(Remote(usage=odd), tmp_path))
    assert got.input_tokens == 0
    assert all(r["usage"] == {"output_tokens": 3} for r in rows(tmp_path))


def test_usage_stays_on_a_row_whose_answer_was_rejected(tmp_path):
    problem = err(run(Remote(parse=lambda body: Err(OutOfRange("yes", 1.2))), tmp_path, workers=1))
    assert isinstance(problem, Incomplete)
    assert all(r["usage"] == {"input_tokens": 50} and r["error"] for r in rows(tmp_path))


def test_a_per_token_judge_that_reports_no_tokens_has_no_known_cost(tmp_path):
    judge = Remote(usage={"output_tokens": 0})
    judge.price = Price(per_input_token=1e-6)
    got = ok(run(judge, tmp_path, budget=Budget(usd=None)))
    assert got.cost_usd is None


def test_a_policy_that_raises_or_is_not_a_number_is_unreadable_not_a_crash(tmp_path):
    def broken(answers):
        raise ZeroDivisionError("no margin")

    from movedby.run import Unreadable

    for policy, part in ((Policy(broken, "margin"), "ZeroDivisionError"),
                         (Policy(lambda a: float("nan"), "margin"), "not a finite number"),
                         (Policy(lambda a: None, "margin"), "margin")):
        result = explain(Remote(), CASE, policy, LeaveOneOut(), ledger=tmp_path / "p.jsonl", line=0.05,
                         pay=True)
        problem = err(result)
        assert isinstance(problem, Unreadable)
        assert part in problem.reason


# --- the quote and the re-quote ------------------------------------------------------------


class PerToken(Remote):
    """Bills by the input token; reports `ratio` tokens for each character it is sent."""

    name = "per-token"
    price = Price(per_input_token=1e-6)

    def __init__(self, ratio):
        super().__init__()
        self.ratio = ratio

    def send(self, request):
        with self.lock:
            self.sent.append(request)
        tokens = round(self.ratio * chars(request))
        return Ok({"n": len(request["body"]["state"]["headlines"]), "usage": {"input_tokens": tokens}})


BIG = Case({"headlines": [f"headline number {i}" for i in range(38)]},
           tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(38)), CASE.questions)


def big(judge, tmp_path, **kw):
    return explain(judge, BIG, P("yes"), LeaveOneOut(), ledger=tmp_path / "big.jsonl", line=0.05, repeats=1,
                   shuffles=0, workers=1, **kw)


def test_the_first_quote_assumes_half_a_token_a_character(tmp_path):
    judge = PerToken(0.25)
    q = ok(big(judge, tmp_path))
    assert isinstance(q, Quote)
    plan = asks(BIG, LeaveOneOut(), repeats=1, shuffles=0)
    requests = [request for _, request, _ in prepare(judge, BIG, plan)]
    assert len(requests) == 40
    assert TOKENS_PER_CHAR == 0.5
    assert q.upper_usd == pytest.approx(1e-6 * TOKENS_PER_CHAR * sum(chars(r) for r in requests))


def test_the_first_quote_adds_what_a_judge_bills_with_every_call(tmp_path):
    judge = PerToken(0.25)
    judge.price = Price(per_input_token=1e-6, tokens_per_call=100, tokens_per_char=0.4)
    q = ok(big(judge, tmp_path))
    requests = [request for _, request, _ in prepare(judge, BIG, asks(BIG, LeaveOneOut(), repeats=1, shuffles=0))]
    assert q.upper_usd == pytest.approx(1e-6 * (100 * 40 + 0.4 * sum(chars(r) for r in requests)))


def test_a_measured_ratio_stands_in_for_the_whole_bound():
    # Tokens per character, measured on billed calls, already hold what a call bills on top.
    judge = PerToken(0.25)
    judge.price = Price(per_input_token=1e-6, tokens_per_call=100, tokens_per_char=0.4)
    requests = [request for _, request, _ in prepare(judge, BIG, asks(BIG, LeaveOneOut(), repeats=1, shuffles=0))]
    assert upper(judge, requests, 0.7) == pytest.approx(1e-6 * 0.7 * sum(chars(r) for r in requests))


def test_the_requote_uses_the_tokens_per_character_it_measured(tmp_path):
    # The judge bills two tokens a character, four times the assumption. The first 20 calls are the
    # smallest requests (the empty state first), so their token counts alone would understate the rest.
    first = ok(big(PerToken(2.0), tmp_path))
    budget = Budget(usd=first.upper_usd * 1.5)  # the first quote fits with room; the true cost is 4 times it
    judge = PerToken(2.0)
    problem = err(big(judge, tmp_path, pay=True, budget=budget))
    assert isinstance(problem, OverBudget)
    assert len(judge.sent) == 20


def test_a_judge_cheaper_than_assumed_runs_to_the_end(tmp_path):
    first = ok(big(PerToken(0.25), tmp_path))
    judge = PerToken(0.25)
    assert isinstance(ok(big(judge, tmp_path, pay=True, budget=Budget(usd=first.upper_usd))), Explanation)
    assert len(judge.sent) == 40


# --- inputs that make no sense are refused before anything is quoted ---------------------


def test_repeats_and_shuffles_must_make_sense(tmp_path):
    problems = err(run(Remote(), tmp_path, repeats=0, shuffles=-1)).problems
    assert any("repeats" in p for p in problems)
    assert any("shuffles" in p for p in problems)


def test_sampled_orders_need_at_least_one_pair():
    with pytest.raises(ValueError, match="pairs"):
        Orders(pairs=0)


def test_a_story_naming_an_unknown_fact_is_refused(tmp_path):
    judge = Remote()
    problems = err(run(judge, tmp_path, estimator=Stories((("h0", "h9"), ("h0", "h1"))))).problems
    assert any("'h9'" in p for p in problems)
    assert any("'h0' is in two stories" in p for p in problems)
    assert judge.sent == []


def test_stories_default_to_the_cases_own(tmp_path):
    case = Case(CASE.state, FACTS, CASE.questions, stories=(("h0", "h1"),))
    got = ok(explain(Remote(), case, P("yes"), Stories(), ledger=tmp_path / "s.jsonl", line=0.05, pay=True))
    assert set(got.attribution.values) == {"h0+h1", "h2", "h3"}
    problems = err(run(Remote(), tmp_path, estimator=Stories())).problems  # CASE declares none
    assert any("stories" in p for p in problems)


# --- what explain is told reaches the reading --------------------------------------------


def test_a_stated_noise_sd_and_a_monotone_question_reach_the_reading(tmp_path):
    def judge(state, questions):  # a deletion raises it: the opposite of "at least one"
        return {"yes": NoulAnswer(0.9 - 0.2 * len(state["headlines"]))}

    got = ok(run(Function(judge), tmp_path, monotone=True, noise_sd=0.001))
    assert got.floors.noise_sd == 0.001
    assert got.floors.noise_from == "a stated noise sd"
    assert [k for k, _ in got.reading.violations] == ["h0", "h1", "h2", "h3"]
    assert ok(explain(Function(judge), CASE, P("yes"), LeaveOneOut(), ledger=tmp_path / "m.jsonl", line=0.05,
                      pay=True)).reading.violations == ()


def test_a_probability_at_the_edge_reads_saturated_and_a_score_does_not(tmp_path):
    def sure(state, questions):
        return {"yes": NoulAnswer(0.99)}

    assert ok(run(Function(sure), tmp_path)).reading.word == "saturated"
    margin = Policy(lambda answers: answers["yes"].p, "margin")
    got = ok(explain(Function(sure), CASE, margin, LeaveOneOut(), ledger=tmp_path / "f.jsonl", line=0.05,
                     pay=True))
    assert got.reading.word == "flat"  # no known scale: nothing to be at the edge of


# --- a function is not a pinned model: its answers are not reused unless it is versioned ---


def test_a_function_judge_is_asked_afresh_by_every_new_instance(tmp_path):
    calls = []

    def fn(state, questions):
        calls.append(1)
        return {"yes": NoulAnswer(0.5)}

    ok(run(Function(fn, name="rule"), tmp_path))
    # The function may have changed between the two runs: nothing is taken from the ledger.
    ok(run(Function(fn, name="rule"), tmp_path))
    assert len(calls) == 2 * LOO_PLAN


def test_a_versioned_function_judge_is_cached_like_a_pinned_model(tmp_path):
    calls = []

    def fn(state, questions):
        calls.append(1)
        return {"yes": NoulAnswer(0.5)}

    ok(run(Function(fn, name="rule", version="2026-11-28"), tmp_path))
    ok(run(Function(fn, name="rule", version="2026-11-28"), tmp_path))
    assert len(calls) == LOO_PLAN
    ok(run(Function(fn, name="rule", version="2026-11-29"), tmp_path))
    assert len(calls) == 2 * LOO_PLAN
