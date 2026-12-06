"""A first quote is an upper bound: no billed call in a shipped ledger cost more than it was quoted.

A per-token judge is quoted from the size of its requests. What the judge then billed for the
same requests is in the ledgers under `tutorial/`, with the tokens of every call. So the bound
is held against each of those calls: the ones a shipped case file rebuilds.
"""

from pathlib import Path

import pytest

from movedby import casefile
from movedby.judges.base import Price
from movedby.judges.decisions import Decisions
from movedby.judges.typesafe import TypeSafe
from movedby.ledger import load
from movedby.result import Ok
from movedby.run import TOKENS_PER_CHAR, asks, chars, prepare, tokens_of, upper

TUTORIAL = Path(__file__).parent.parent / "tutorial"
CASES = {"nvidia-jev.json": 177, "nvidia-decisions.json": 177, "gold-jev.json": 179}


def billed(name: str):
    """The judge of a shipped case file, and each request of its plan with the tokens it was billed."""
    match casefile.load(TUTORIAL / name):
        case Ok(spec):
            pass
        case other:
            raise AssertionError(other)
    prepared = prepare(spec.judge, spec.case, asks(spec.case, spec.estimator, spec.repeats, spec.shuffles))
    match load(spec.ledger):
        case Ok(rows):
            pass
        case other:
            raise AssertionError(other)
    tokens = {r["key"]: tokens_of(r) for r in rows if r.get("error") is None and tokens_of(r) > 0}
    return spec.judge, [(request, tokens[k]) for _, request, k in prepared if k in tokens]


@pytest.mark.parametrize("name", CASES)
def test_no_call_in_a_shipped_ledger_was_billed_more_than_its_quote(name):
    judge, calls = billed(name)
    assert len(calls) == CASES[name]
    per_token = judge.price.per_input_token
    over = [(chars(request), tokens) for request, tokens in calls if per_token * tokens > upper(judge, [request])]
    assert over == [], f"{len(over)} of {len(calls)} calls were billed more than quoted (characters, tokens)"


@pytest.mark.parametrize("name", CASES)
def test_a_shipped_plan_as_a_whole_was_billed_less_than_its_quote(name):
    judge, calls = billed(name)
    cost = judge.price.per_input_token * sum(tokens for _, tokens in calls)
    assert cost <= upper(judge, [request for request, _ in calls])


def test_a_price_says_what_a_call_bills_on_top_of_its_characters():
    plain = Price(per_input_token=1e-6)
    assert (plain.tokens_per_call, plain.tokens_per_char) == (0.0, TOKENS_PER_CHAR)
    # Jev bills a fixed part with every call; Decisions is far under the default and keeps it.
    assert TypeSafe().price.tokens_per_call > 0
    assert (Decisions().price.tokens_per_call, Decisions().price.tokens_per_char) == (0.0, TOKENS_PER_CHAR)
