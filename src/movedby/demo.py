"""The first run as a case of its own: four headlines and an invented rule. No key, no network, no model.

`movedby demo` prints its reading and `movedby demo --window` opens the desk on it. The rule
is a Python function that stands in for a judge, so that a first look costs nothing and sends
nothing. It is the README's first run, and a test holds the two to the same reading.
"""

from collections.abc import Mapping
from pathlib import Path

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.estimators import Exact
from movedby.judges import Function
from movedby.report import text
from movedby.result import Result
from movedby.run import Explanation, Problem, Quote, explain
from movedby.target import P

HEADS = ("Yields rise", "Fed holds", "Bonds slide", "Tech rallies")
WEIGHT = {"Yields rise": 0.35, "Fed holds": -0.05, "Bonds slide": 0.25, "Tech rallies": 0.0}
QUESTION = "Does at least one headline push the trade the other way?"
TARGET = P("against")
ESTIMATOR = Exact()
LINE = 0.05
OPENING = ("An invented rule answers here, not a model: no key, nothing is sent, nothing is paid.",
           f'Four headlines and one question: "{QUESTION}"')
NEXT = ('Next: movedby demo --window (needs pip install "movedby[desk]"), or a case of your own on a real judge:',
        "https://github.com/nnfuzzy/movedby#readme")


def rule(state: Mapping, questions: Mapping) -> dict:
    """ "At least one": the strongest headline counts, so a second strong one hides behind the first."""
    return {"against": NoulAnswer(0.1 + max((WEIGHT[h] for h in state["headlines"]), default=0.0))}


# Named for what it is, so the window says it too. A version, so a ledger of its answers is read like a pinned model's.
JUDGE = Function(rule, name="invented rule", version="demo-1")


def case() -> Case:
    return Case({"headlines": list(HEADS)},
                tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(len(HEADS))),
                {"against": {"type": "noul", "instructions": QUESTION}})


def explanation(ledger: Path) -> Result[Quote | Explanation, Problem]:
    """The demo's reading, with its answers written to `ledger`: 25 calls to the rule, none to anyone else."""
    return explain(JUDGE, case(), TARGET, ESTIMATOR, ledger=ledger, line=LINE, pay=True, monotone=True)


def page(ex: Explanation) -> str:
    """What `movedby demo` prints: who answered, the reading as `report.text` gives it, and what it shows."""
    a = ex.attribution
    shows = (f'"{HEADS[2]}" carries {a.values["h2"]:.2f} by Shapley value and {a.loo["h2"]:.2f} left out alone: '
             f'"{HEADS[0]}" covers for it.',
             "A probe that takes out one fact at a time misses it. That is the first thing movedby is for.")
    return "\n".join([*OPENING, "", text(ex, case()), "", *shows, "", *NEXT])
