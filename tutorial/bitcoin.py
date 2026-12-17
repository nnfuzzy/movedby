"""Round two: a case taken after the first two were settled, and a new version of one judge.

    uv run python tutorial/bitcoin.py                  # the quotes: nothing is asked, no key is needed
    uv run python tutorial/bitcoin.py --pay            # ask what the ledger does not have yet
    uv run python tutorial/bitcoin.py --judge jev-1.16 # one judge

Both forecasts of the first round ended flat (NVIDIA on 2026-12-03, gold on 2026-12-10), and on
2026-12-16 TypeSafe released Jev 1.16. This case was taken the day after: bitcoin had lost a
quarter of its price in three weeks. The question, for the close of 2026-12-23, seven days on:
more than 5% lower, more than 5% higher, or within 5% either way? The band is wider than the
3% of the first round because bitcoin moves more in a day than gold does in a week.

Two versions of Jev read the same bytes here, 1.14 and 1.16, beside Decisions and Kairos. The
answers are in `bitcoin.ledger.jsonl`, asked on 2026-12-17, so this runs without a key and pays
nothing. A version is part of a reading: the ledger keeps the two apart.
"""

import json
import sys
from pathlib import Path

from movedby.case import Case, Delete, Fact, Replace
from movedby.estimators import Estimator, LeaveOneOut, Orders
from movedby.judges import Decisions, Kairos, TypeSafe
from movedby.report import problem_text, quote_text, text
from movedby.result import Err, Ok
from movedby.run import REPEATS, Budget, Explanation, Quote, asks, explain, prepare, sense
from movedby.target import Choice, Target

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "bitcoin-2026-12-17.json"
LEDGER = HERE / "bitcoin.ledger.jsonl"
TARGET = Choice("direction", "fall")
ORDERS = Orders(pairs=10, seed=20261217)
SHUFFLES = 5
OLD, NEW = "jev-1.14.0", "jev-1.16.0"


def old() -> TypeSafe:
    return TypeSafe(model=OLD)


def new() -> TypeSafe:
    return TypeSafe(model=NEW)


JUDGES = {"jev-1.16": new, "jev-1.14": old, "decisions": Decisions, "kairos": Kairos}


def load() -> dict:
    return json.loads(DATA.read_text())


def questions(data: dict) -> dict:
    band = data["band_pct"]
    return {
        "direction": {
            "type": "choice",
            "instructions": f"Where does bitcoin (BTC/USD) close on {data['horizon']}, seven days after the close "
                            "in `tape`, compared with that close, given `news`?",
            "criteria": {
                "fall": f"Bitcoin closes more than {band}% lower",
                "flat": f"Bitcoin closes within {band}% either way",
                "rise": f"Bitcoin closes more than {band}% higher",
            },
        }
    }


def case() -> Case:
    """The state a judge reads and its facts: the news items, newest first, and the tape."""
    data = load()
    news = sorted(data["news"], key=lambda n: n["date"], reverse=True)  # items of one day keep their order
    state = {"asset": "Bitcoin, the price in US dollars (BTC/USD)", "tape": data["tape"],
             "news": [{"date": n["date"], "text": n["text"]} for n in news]}
    facts = tuple(Fact(n["id"], ("news", i), Delete()) for i, n in enumerate(news))
    facts += (Fact("tape", ("tape",), Replace("no price data given")),)
    return Case(state, facts, questions(data))


def case_file(model: str = NEW) -> dict:
    """The case as a case file for one version of Jev: what `movedby desk` and `movedby compare` open."""
    c = case()
    facts = [{"id": f.id, "path": list(f.path), **({"replace": f.removal.value} if isinstance(f.removal, Replace)
                                                    else {})} for f in c.facts]
    return {"judge": {"kind": "jev", "model": model}, "state": c.state, "facts": facts, "questions": c.questions,
            "target": {"choice": TARGET.question, "option": TARGET.option},
            "estimator": {"orders": {"pairs": ORDERS.pairs, "seed": ORDERS.seed}}, "line": 0.05,
            "repeats": REPEATS, "budget": {"usd": 0.25}, "ledger": LEDGER.name}


def plan(judge) -> Estimator:
    """A judge with a price gets the sampled orders; Kairos has none and gets leave-one-out under a call cap."""
    return ORDERS if judge.price.known else LeaveOneOut()


def keys(judge) -> list[str]:
    """The key of every request the plan needs."""
    c = case()
    match sense(c, plan(judge), REPEATS, SHUFFLES):
        case Ok(sensed):
            return [k for _, _, k in prepare(judge, c, asks(c, sensed, REPEATS, SHUFFLES))]
        case Err(problem):
            raise ValueError(problem)
    return []


def run(judge, target: Target = TARGET, pay: bool = False):
    """One judge: the quote without `pay`, or the explanation once the ledger has every answer."""
    budget = Budget(usd=0.25) if judge.price.known else Budget(usd=None, calls=len(set(keys(judge))))
    return explain(judge, case(), target, plan(judge), ledger=LEDGER, line=0.05, budget=budget, pay=pay,
                   workers=8 if judge.price.known else 2)


def show(result, c: Case) -> None:
    """A quote as "not paid yet", an explanation as its report, a problem as what it is."""
    match result:
        case Ok(Quote() as q):
            print(f"not paid yet: {quote_text(q)}")
        case Ok(Explanation() as ex):
            print(text(ex, c))
        case Err(problem):
            print(problem_text(problem))


def named(ex: Explanation) -> str:
    """The facts that clear the line, with their sign, or a dash."""
    both = [*ex.reading.carries, *ex.reading.holds_back]
    return ", ".join(f"{k} {v:+.2f}" for k, v in both) or "-"


def overview(target: Target = TARGET) -> None:
    """One row per judge: both ends, the line, the order floor, the word, what is named."""
    print(f"{'judge':<10} {'no fact':>8} {'every fact':>11} {'line':>6} {'order floor':>12}  {'reading':<22} named")
    for name, make in JUDGES.items():
        match run(make(), target=target):
            case Ok(Explanation() as ex):
                a = ex.attribution
                print(f"{name:<10} {a.none:>8.2f} {a.full:>11.2f} {ex.reading.line:>6.2f} "
                      f"{ex.floors.order_floor:>12.2f}  {ex.reading.word:<22} {named(ex)}")
            case Ok(Quote() as q):
                print(f"{name:<10} not paid yet ({q.calls} calls to ask)")
            case Err(problem):
                print(f"{name:<10} {problem_text(problem)}")


def main(argv: list[str]) -> int:
    names = list(JUDGES)
    if "--judge" in argv:
        wanted = argv[argv.index("--judge") + 1] if argv.index("--judge") + 1 < len(argv) else ""
        if wanted not in JUDGES:
            print(f"--judge takes one of: {', '.join(JUDGES)}")
            return 2
        names = [wanted]
    pay = "--pay" in argv
    failed = False
    c = case()
    for name in names:
        result = run(JUDGES[name](), pay=pay)
        print(f"--- {name} ---")
        show(result, c)
        failed = failed or isinstance(result, Err)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
