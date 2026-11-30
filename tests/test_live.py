"""Opt-in and paid: `pytest -m live`. The planted `single` case on the real judges, 16 calls each.

About 0.3 US cents for Jev and Decisions (Jev 16 calls at the pilot's rate, Decisions about
10,000 input tokens), once per session: both tests read one ledger. Kairos has no measured
price, so its 16 calls run under a call cap. Skipped without the provider's key.
"""

import json
import os
from pathlib import Path

import pytest

from movedby.controls import planted, verdict
from movedby.estimators import Exact
from movedby.judges import Decisions, Kairos, TypeSafe
from movedby.result import Err, Ok
from movedby.run import Budget, explain
from movedby.target import P

pytestmark = [pytest.mark.live, pytest.mark.enable_socket]
GOLDEN = Path(__file__).parent / "golden" / "control-2026-11-21.jsonl"
KEYS = {"jev": "TYPESAFE_API_KEY", "kairos": "KAIROS_API_KEY", "decisions": "OPENAI_API_KEY"}


@pytest.fixture(scope="module")
def ledger(tmp_path_factory):
    return tmp_path_factory.mktemp("live") / "live.jsonl"


def single_on(judge, ledger):
    if not os.environ.get(KEYS[judge.name]):
        pytest.skip(f"{KEYS[judge.name]} is not set")
    single = planted()["single"]
    result = explain(judge, single.case, P("yes"), Exact(), ledger=ledger, line=0.05,
                     budget=Budget(usd=0.01 if judge.price.known else None, calls=16), pay=True,
                     repeats=1, shuffles=0)
    match result:
        case Ok(ex):
            return single, ex
        case Err(problem):
            raise AssertionError(problem)


@pytest.mark.parametrize("judge", [TypeSafe(), Kairos(), Decisions()], ids=["jev", "kairos", "decisions"])
def test_the_single_gate_passes_on_the_real_judge(judge, ledger):
    single, ex = single_on(judge, ledger)
    got = verdict("single", single.case.players, ex.game, single.marked)
    print(f"{judge.name}: {got.note} {got.numbers}, served {ex.models}, {ex.calls} calls")
    # Kairos is asked as one id and answers as another; the others answer as they are asked
    assert ex.models == (getattr(judge, "answers_as", judge.model),)
    assert got.passed, got


def test_decisions_gives_betlab101s_stored_answers_back_exactly(ledger):
    # Decisions answers identical bytes identically. Equal answers on all 16 subsets mean the
    # renderer rebuilt the requests betlab101 sent on 2026-11-21, byte for byte.
    _, ex = single_on(Decisions(), ledger)
    rows = [json.loads(line) for line in GOLDEN.read_text().splitlines()]
    stored = {frozenset(str(i) for i in r["subset"]): r["p"]
              for r in rows if r["event"] == "single" and r["arm"] == "decisions"}
    assert ex.game == stored
