"""The NVIDIA case for the tutorial: ten dated news items, the tape, one typed question.

As of the close on 2026-11-25, after the fortnight in which Jensen Huang resigned (Nov 12),
Nvidia reported (Nov 17) and the board reinstated him (Nov 23). The question asks where NVDA
closes five trading days later, on 2026-12-03 (Thanksgiving closes the market on Nov 26):
more than 3% lower, within 3%, or more than 3% higher. The target is p(fall).

The news is in our own words (`data/nvidia-2026-11-25.json` names each source). The tape is
one sentence about the price, made on 2026-11-26 from NVDA's daily closes (source: Twelve Data);
the sentence ships, the closes do not. Every paid answer is in `nvidia.ledger.jsonl`, so the
notebook runs without a key and pays nothing.
"""

import json
import tempfile
from pathlib import Path

from movedby.answers import ChoiceAnswer
from movedby.case import Case, Delete, Fact, Replace
from movedby.estimators import Exact, Orders
from movedby.judges import Function
from movedby.run import Budget, explain
from movedby.target import Choice

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "nvidia-2026-11-25.json"
LEDGER = HERE / "nvidia.ledger.jsonl"
ORDERS = Orders(pairs=10, seed=20261126)
PAID_REPEATS = 3  # the ledger was paid on 2026-11-26, when three repeats were the default (five now)
TARGET = Choice("direction", "fall")
QUESTIONS = {
    "direction": {
        "type": "choice",
        "instructions": "Where does NVDA close on 2026-12-03, five trading days after the close in `tape`, "
                        "compared with that close, given `news`?",
        "criteria": {
            "fall": "NVDA closes more than 3% lower",
            "flat": "NVDA closes within 3% either way",
            "rise": "NVDA closes more than 3% higher",
        },
    }
}


# What the runs gave on 2026-11-26 (the paid ones are in the ledger), read with the noise line of
# 2026-11-28. The asserts compare with it.
RECORD = {
    "rule": {
        "shapley": {"n10": 0.15, "n7": 0.15, "n8": 0.10, "tape": 0.10, "n6": -0.05,
                    "n4": -0.075, "n3": -0.075},
        "loo": {"n8": 0.10, "tape": 0.10, "n6": -0.05},
    },
    "jev": {
        "calls": 177, "ends": (0.06, 0.60), "repeat_spread": 0.02, "order_floor": 0.10, "noise_line": 0.11,
        "line": 0.11, "loo_line": 0.24, "word": "moved", "carries": ("n7", "n10", "n1"),
        "hidden_from_loo": ("n7", "n10", "n1"), "unsettled": ("n1",),
    },
    "decisions": {"calls": 177, "ends": (0.02, 0.35), "repeat_spread": 0.0, "order_floor": 0.30,
                  "noise_line": 0.13, "line": 0.30, "word": "hidden", "carries": (), "largest_loo": -0.44},
}
GOLDEN = HERE.parent / "tests" / "golden" / "control-2026-11-21.jsonl"


def near(x: float, y: float, tol: float = 0.005) -> bool:
    return abs(x - y) <= tol


def planted_answers(case_name: str, judge: str) -> dict:
    """betlab101's stored answers to every subset of one planted case (2026-11-21), as a game."""
    rows = [json.loads(line) for line in GOLDEN.read_text().splitlines()]
    mine = (r for r in rows if r["event"] == case_name and r["arm"] == judge)
    return {frozenset(str(i) for i in r["subset"]): r["p"] for r in mine}


def load() -> dict:
    return json.loads(DATA.read_text())


def tape(data: dict) -> str:
    """The price in words, as desk101 writes it for a judge that is weak at arithmetic.

    The sentence was computed once from the daily closes and is kept as it was sent: the
    last close and the two days before it, the low and the high of the period, the move
    over twenty sessions, and how large the daily moves were against their usual size.
    One changed character would be another request, and none of the stored answers.
    """
    return data["tape"]


def case(data: dict | None = None) -> Case:
    """The state a judge reads, and its eleven facts: ten news items and the tape."""
    data = data or load()
    news = sorted(data["news"], key=lambda n: n["date"], reverse=True)  # newest first, as the desk sends them
    state = {"asset": "NVIDIA (NVDA), a US stock", "tape": tape(data),
             "news": [{"date": n["date"], "text": n["text"]} for n in news]}
    facts = tuple(Fact(n["id"], ("news", i), Delete()) for i, n in enumerate(news))
    facts += (Fact("tape", ("tape",), Replace("no price data given")),)
    return Case(state, facts, QUESTIONS)


def case_file(kind: str) -> dict:
    """The case as a case file for `kind` ("jev" or "decisions"): what `movedby desk` opens.

    The same state, facts, questions and plan as `run`, so the shipped ledger answers it and
    nothing is left to ask. `tutorial/nvidia-jev.json` and `nvidia-decisions.json` are this,
    written by `tools/case_files.py`; a test holds them to it.
    """
    c = case()
    facts = [{"id": f.id, "path": list(f.path), **({"replace": f.removal.value} if isinstance(f.removal, Replace)
                                                    else {})} for f in c.facts]
    return {"judge": {"kind": kind}, "state": c.state, "facts": facts, "questions": c.questions,
            "target": {"choice": TARGET.question, "option": TARGET.option},
            "estimator": {"orders": {"pairs": ORDERS.pairs, "seed": ORDERS.seed}}, "line": 0.05,
            "repeats": PAID_REPEATS, "budget": {"usd": 0.10}, "ledger": LEDGER.name}


def rule(state: dict, questions: dict) -> dict:
    """A judge you can read, for the part that needs no key. Two pairs of twins on purpose."""
    news = " ".join(n["text"].lower() for n in state["news"])
    p = 0.25
    p += 0.30 if "fell" in news else 0.0  # n7 and n10 both say it: either is enough
    p += 0.10 if "testify" in news else 0.0  # n8
    p -= 0.15 if "revenue" in news else 0.0  # n3 and n4 both say it
    p -= 0.05 if "rose more than 30%" in news else 0.0  # n6
    p += 0.10 if "below its close" in state["tape"] else 0.0  # the tape, when it is there
    rest = (1 - p) / 2
    probabilities = {"fall": p, "flat": rest, "rise": rest}
    return {"direction": ChoiceAnswer(probabilities, choice="fall" if p > rest else "flat")}


def run_rule(estimator=None):
    """The rule judge on the case, every coalition (2,057 calls of a Python function, free)."""
    ledger = Path(tempfile.mkdtemp()) / "rule.jsonl"
    judge = Function(rule, name="rule")
    return explain(judge, case(), TARGET, estimator or Exact(most=11), ledger=ledger, line=0.05, pay=True,
                   workers=1)


def run(judge, pay: bool = False, estimator=ORDERS, target=TARGET):
    """A real judge on the case: the quote without `pay`, or the explanation once the ledger has it all."""
    budget = Budget(usd=0.10)
    return explain(judge, case(), target, estimator, ledger=LEDGER, line=0.05, budget=budget, pay=pay,
                   repeats=PAID_REPEATS)
