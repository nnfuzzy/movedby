"""Kairos on the NVIDIA case: the third judge, asked what the other two were asked.

    python tutorial/kairos.py                 # the small step, read from the shipped ledger: no key, nothing called
    python tutorial/kairos.py --full          # the quote for the tutorial's whole plan (157 calls more)
    python tutorial/kairos.py --full --pay    # asks them; what the small step paid is not paid again

The small step is 20 calls: no fact, every fact three times, the same facts in five other
orders, and each fact left out. It was paid on 2026-11-30 and its answers are in
`nvidia.kairos.ledger.jsonl`, beside the tutorial's ledger and apart from it.

Kairos has no measured price, so the budget is a call cap and no dollar figure is printed.
The key is read from the environment (`KAIROS_API_KEY`), never from a file.

The question is the tutorial's, written once for all three judges and not tuned for Kairos.
What the answers say is about this case.
"""

import sys
from pathlib import Path

import nvidia

from movedby.estimators import LeaveOneOut
from movedby.judges import Kairos
from movedby.report import problem_text, quote_text, text
from movedby.result import Err, Ok
from movedby.run import Budget, Explanation, Quote, explain

LEDGER = Path(__file__).resolve().parent / "nvidia.kairos.ledger.jsonl"
SMALL, FULL = 20, 177  # the calls of each step; the cap is the step's own size, so nothing more is asked

# What the small step gave on 2026-11-30 (the answers are in the ledger). The test compares with it.
# Every one of the 20 answers lies between 0.288 and 0.392: no news, all of it, any order.
RECORD = {"calls": 20, "ends": (0.377, 0.294), "repeat_spread": 0.013, "order_floor": 0.085, "word": "flat"}


def run(full: bool = False, pay: bool = False):
    """Kairos on the case: the small step, or the tutorial's whole plan. A quote unless the ledger has it all."""
    estimator = nvidia.ORDERS if full else LeaveOneOut()
    budget = Budget(usd=None, calls=FULL if full else SMALL)
    return explain(Kairos(), nvidia.case(), nvidia.TARGET, estimator, ledger=LEDGER, line=0.05,
                   budget=budget, pay=pay, repeats=nvidia.PAID_REPEATS, workers=2)


def floors_text(ex: Explanation) -> str:
    """The two rows the floors rest on: the same request again, and the same facts in other orders."""
    f = ex.floors
    again = ", ".join(f"{p:.2f}" for p in f.repeats)
    orders = ", ".join(f"{p:.2f}" for p in sorted(f.shuffles))
    return (f"served as: {', '.join(ex.models)}\n"
            f"the same request again:  {again}  (spread {f.repeat_spread:.2f})\n"
            f"five other orders:       {orders}  (order floor {f.order_floor:.2f})")


def main(argv: list[str]) -> int:
    match run(full="--full" in argv, pay="--pay" in argv):
        case Ok(Quote() as quote):
            print(f"quote: {quote_text(quote)}. Nothing was called; add --pay to ask.")
            return 0
        case Ok(Explanation() as ex):
            print(floors_text(ex))
            print()
            print(text(ex, nvidia.case()))
            return 0
        case Err(problem):
            print(problem_text(problem))
            return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
