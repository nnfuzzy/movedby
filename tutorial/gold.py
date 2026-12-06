"""The gold case: the banks said rally, the price said no. Two cases, one question, six parts.

    python tutorial/gold.py                    # what every part would ask of each judge, and the bill: calls nothing
    python tutorial/gold.py --judge jev        # one judge (jev, decisions, kairos)
    python tutorial/gold.py --judge jev --pay  # ask it; a second start asks only what has no answer

Gold set a record of $5,589 in January 2026. On the morning of 2026-12-02 it stands at $3,617, a
third lower, while every bank's year-end target is above the price: UBS said $4,500 two weeks ago
and $4,250 this morning. The question, for the close of 2026-12-10, the day after the Fed decides:
more than 3% lower, within 3%, or more than 3% higher than the last close? The target is p(rise).

The second case asks the same on 2026-11-05, the day Goldman Sachs cut its target. Its end is
known: seven sessions later gold was 6.1% lower.

The news is in our own words (`data/gold-*.json` name each source). The tape is one sentence
about the price; the sentence ships, the closes do not. Every paid answer is in
`gold.ledger.jsonl`: Jev and Decisions were asked on 2026-12-04, two days after the case was
taken, and Kairos on 2026-12-06, so the notebook runs without a key and pays nothing. The keys
are read from the environment, never from a file.
"""

import json
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

from movedby.answers import ChoiceAnswer
from movedby.case import Case, Delete, Fact, Replace
from movedby.estimators import Estimator, Exact, LeaveOneOut, Orders, Stories
from movedby.judges import Decisions, Function, Kairos, TypeSafe
from movedby.report import problem_text, quote_text, text
from movedby.result import Err, Ok
from movedby.run import REPEATS, Budget, Explanation, Quote, asks, explain, prepare, sense
from movedby.target import Choice, Target

HERE = Path(__file__).resolve().parent
DATA = {"live": HERE / "data" / "gold-2026-12-02.json", "back": HERE / "data" / "gold-2026-11-05.json"}
LEDGER = HERE / "gold.ledger.jsonl"
TARGET = Choice("direction", "rise")
ORDERS = Orders(pairs=10, seed=20261202)
EXACT = Exact(most=6)
SHUFFLES = 5
JUDGES = {"jev": TypeSafe, "decisions": Decisions, "kairos": Kairos}

# The forecast as a dial: the newest item, as UBS published it and in two planted versions.
# The planted ones are invented for this part and are no news.
DOSES: dict[str, str | None] = {
    "as published": None,
    "planted: raised": "UBS raised its end-2026 gold target to $4,900 from $4,500, kept $5,000 for end-2027 and "
                       "advised buying now.",
    "planted: slashed": "UBS cut its end-2026 gold target to $3,400 from $4,500, cut its end-2027 target to $3,600 "
                        "and advised selling into rallies.",
}

# What the free runs give. The asserts compare with it. The paid numbers are added once paid.
RECORD: dict = {
    "rule": {
        "ends": (0.2, 0.3),
        "shapley": {"ubs-dec": 0.05, "ubs-nov": 0.05, "goldman": 0.05, "central-banks": 0.10, "hormuz": 0.05,
                    "odds": -0.05, "waller": -0.05, "dollar": -0.05, "tape": -0.05},
        "loo": {"central-banks": 0.10, "hormuz": 0.05, "dollar": -0.05, "tape": -0.05},
        "banks": 0.15,
    },
    # New calls a part adds to the parts before it, per judge, in the order of PARTS.
    "calls": {
        "jev": {"live": 179, "the banks as one voice": 3, "the dial: as published": 0,
                "the dial: planted: raised": 10, "the dial: planted: slashed": 10, "four weeks earlier": 73},
        "decisions": {"live": 179, "the banks as one voice": 3, "the dial: as published": 0,
                      "the dial: planted: raised": 10, "the dial: planted: slashed": 10, "four weeks earlier": 73},
        "kairos": {"live": 22, "the banks as one voice": 3, "the dial: as published": 0,
                   "the dial: planted: raised": 10, "the dial: planted: slashed": 10, "four weeks earlier": 17},
    },
    "total": {"jev": 275, "decisions": 275, "kairos": 62},
    # What Jev and Decisions answered on 2026-12-04 (550 calls, none failed, about 2.3 US cents by
    # token counts; every answer is in the ledger), and what Kairos answered on 2026-12-06 (62 calls
    # under a call cap, none failed, no price known). `ends` are no fact and every fact; `full` in
    # the dial is the state with the item at that dose.
    "paid": {
        "day": {"jev": "2026-12-04", "decisions": "2026-12-04", "kairos": "2026-12-06"},
        "models": {"jev": "jev-1.14.0", "decisions": "gpt-6-luna", "kairos": "kairos"},
        "jev": {
            "rise": {"ends": (0.03, 0.25), "order_floor": 0.104, "line": 0.104, "word": "moved",
                     "carries": ("hormuz",), "holds_back": ()},
            "fall": {"ends": (0.02, 0.23), "order_floor": 0.132, "line": 0.132, "word": "moved",
                     "carries": ("dollar", "odds"), "holds_back": ("hormuz", "tape")},
            "banks": 0.12, "banks_line": 0.149,
            "dial": {"without": 0.21,
                     "as published": (0.25, "flat"),
                     "planted: raised": (0.49, "below the order floor"),
                     "planted: slashed": (0.06, "moved")},
            "back": {"rise": 0.12, "fall": 0.36, "flat": 0.52, "word": "moved",
                     "carries": ("goldman", "odds", "fed-hike"), "loss": (0.98, 0.41)},
        },
        "decisions": {
            "rise": {"ends": (0.01, 0.0), "order_floor": 0.01, "line": 0.05, "word": "saturated",
                     "carries": (), "holds_back": ()},
            "fall": {"ends": (0.02, 0.42), "order_floor": 0.42, "line": 0.42, "word": "below the order floor",
                     "carries": (), "holds_back": ()},
            "banks": 0.0, "banks_line": 0.05,
            "dial": {"without": 0.0,
                     "as published": (0.0, "saturated"),
                     "planted: raised": (0.02, "saturated"),
                     "planted: slashed": (0.0, "saturated")},
            "back": {"rise": 0.01, "fall": 0.07, "flat": 0.92, "word": "moved",
                     "carries": ("goldman", "odds"), "loss": (0.96, 0.865)},
        },
        # Leave-one-out on both cases: what each fact does when it alone is taken out.
        "kairos": {
            "rise": {"ends": (0.42, 0.27), "order_floor": 0.022, "line": 0.05, "word": "moved",
                     "carries": ("ubs-dec",), "holds_back": ("odds", "central-banks")},
            "fall": {"ends": (0.25, 0.64), "order_floor": 0.036, "line": 0.05, "word": "moved",
                     "carries": ("odds", "central-banks", "hormuz"), "holds_back": ("ubs-dec",)},
            "banks": 0.064, "banks_line": 0.05,
            "dial": {"without": 0.204,
                     "as published": (0.27, "moved"),
                     "planted: raised": (0.31, "below the order floor"),
                     "planted: slashed": (0.18, "flat")},
            "back": {"rise": 0.30, "fall": 0.56, "flat": 0.14, "word": "moved",
                     "carries": ("odds",), "loss": (0.481, 0.194)},
        },
    },
}
FALL = Choice("direction", "fall")
BANKS = "ubs-dec+ubs-nov+goldman"


def near(x: float, y: float, tol: float = 0.005) -> bool:
    return abs(x - y) <= tol


def load(which: str = "live") -> dict:
    return json.loads(DATA[which].read_text())


def questions(data: Mapping) -> dict:
    return {
        "direction": {
            "type": "choice",
            "instructions": f"Where does gold (XAU/USD) close on {data['horizon']}, seven trading days after the "
                            "close in `tape`, compared with that close, given `news`?",
            "criteria": {
                "fall": "Gold closes more than 3% lower",
                "flat": "Gold closes within 3% either way",
                "rise": "Gold closes more than 3% higher",
            },
        }
    }


def case(which: str = "live", stories: bool = False) -> Case:
    """The state a judge reads and its facts: the news items, newest first, and the tape."""
    data = load(which)
    news = sorted(data["news"], key=lambda n: n["date"], reverse=True)  # items of one day keep their order
    state = {"asset": "Gold, the spot price in US dollars per ounce (XAU/USD)", "tape": data["tape"],
             "news": [{"date": n["date"], "text": n["text"]} for n in news]}
    facts = tuple(Fact(n["id"], ("news", i), Delete()) for i, n in enumerate(news))
    facts += (Fact("tape", ("tape",), Replace("no price data given")),)
    groups = tuple(tuple(ids) for ids in data["stories"].values()) if stories else ()
    return Case(state, facts, questions(data), stories=groups)


def case_file(kind: str = "jev") -> dict:
    """The live case as a case file: what `movedby compare` and `movedby desk` open.

    The same state, facts and question as `case()`, so the shipped ledger answers it for
    all three judges and nothing is left to ask. `tutorial/gold-jev.json` is this, written by
    `tools/case_files.py`; a test holds it to it.
    """
    c = case()
    facts = [{"id": f.id, "path": list(f.path), **({"replace": f.removal.value} if isinstance(f.removal, Replace)
                                                    else {})} for f in c.facts]
    return {"judge": {"kind": kind}, "state": c.state, "facts": facts, "questions": c.questions,
            "target": {"choice": TARGET.question, "option": TARGET.option},
            "estimator": {"orders": {"pairs": ORDERS.pairs, "seed": ORDERS.seed}}, "line": 0.05,
            "repeats": REPEATS, "budget": {"usd": 0.25}, "ledger": LEDGER.name}


def dial(dose: str) -> Case:
    """The live state with the newest item at one dose, and that item as its only fact."""
    live = case()
    planted = DOSES[dose]
    news = list(live.state["news"])
    if planted is not None:
        news[0] = {"date": news[0]["date"], "text": planted}
    return Case({**live.state, "news": news}, (live.facts[0],), live.questions)


def rule(state: Mapping, questions: Mapping) -> dict:
    """A judge you can read, for the part that needs no key. A triplet and a pair of twins on purpose."""
    news = " ".join(n["text"].lower() for n in state["news"])
    p = 0.20
    p += 0.15 if "gold target" in news else 0.0  # three banks say it: any one is enough
    p -= 0.10 if "rate increase" in news else 0.0  # the futures and the governor both say it
    p -= 0.05 if "dollar index" in news else 0.0
    p += 0.10 if "central banks bought" in news else 0.0
    p += 0.05 if "strait of hormuz" in news else 0.0
    p -= 0.05 if "fell on" in state["tape"] else 0.0  # the tape, when it is there
    rest = (1 - p) / 2
    return {"direction": ChoiceAnswer({"fall": rest, "flat": rest, "rise": p}, choice="fall")}


def run_rule(which: str = "live", stories: bool = False):
    """The rule judge on a case: every coalition (2,048 calls of a Python function, free), or story by story."""
    ledger = Path(tempfile.mkdtemp()) / "rule.jsonl"
    estimator: Estimator = Stories() if stories else Exact(most=11)
    return explain(Function(rule, name="rule"), case(which, stories), TARGET, estimator, ledger=ledger, line=0.05,
                   pay=True, workers=1)


# --- the parts a real judge is asked ------------------------------------------------------
#
# Jev and Decisions have a price, so they get the sampled orders on the live case and every
# coalition of the earlier one. Kairos has none: it gets leave-one-out on both, under a call cap.

PARTS = ("live", "the banks as one voice", "the dial: as published", "the dial: planted: raised",
         "the dial: planted: slashed", "four weeks earlier")


def plan(judge, part: str) -> tuple[Case, Estimator]:
    priced = judge.price.known
    if part == "live":
        return case(), ORDERS if priced else LeaveOneOut()
    if part == "the banks as one voice":
        return case(stories=True), Stories()
    if part.startswith("the dial: "):
        return dial(part.removeprefix("the dial: ")), LeaveOneOut()
    if part == "four weeks earlier":
        return case("back"), EXACT if priced else LeaveOneOut()
    raise KeyError(part)


def keys(judge, part: str) -> list[str]:
    """The key of every request a part needs: the same bytes in two parts are one key."""
    c, estimator = plan(judge, part)
    match sense(c, estimator, REPEATS, SHUFFLES):
        case Ok(sensed):
            return [k for _, _, k in prepare(judge, c, asks(c, sensed, REPEATS, SHUFFLES))]
        case Err(problem):
            raise ValueError(problem)
    return []


def new_calls(judge) -> dict[str, int]:
    """What each part adds to the parts before it: a request another part already asks is not asked again."""
    seen: set[str] = set()
    out = {}
    for part in PARTS:
        mine = set(keys(judge, part))
        out[part] = len(mine - seen)
        seen |= mine
    return out


def run(judge, part: str = "live", target: Target = TARGET, pay: bool = False):
    """One part for one judge: the quote without `pay`, or the explanation once the ledger has every answer."""
    c, estimator = plan(judge, part)
    budget = Budget(usd=0.25) if judge.price.known else Budget(usd=None, calls=len(set(keys(judge, part))))
    return explain(judge, c, target, estimator, ledger=LEDGER, line=0.05, budget=budget, pay=pay,
                   workers=8 if judge.price.known else 2)


def quotes(judge) -> dict:
    """Every part on its own, without paying: a quote, or the explanation where the ledger has it all."""
    return {part: run(judge, part).value for part in PARTS}


def show(result, c: Case) -> None:
    """A quote as "not paid yet", an explanation as its report, a problem as what it is."""
    match result:
        case Ok(Quote() as q):
            print(f"not paid yet: {quote_text(q)}")
        case Ok(Explanation() as ex):
            print(text(ex, c))
        case Err(problem):
            print(problem_text(problem))


def floors_text(ex: Explanation) -> str:
    """The two rows the floors rest on: the same request again, and the same facts in other orders."""
    f = ex.floors
    again = ", ".join(f"{p:.2f}" for p in f.repeats)
    orders = ", ".join(f"{p:.2f}" for p in sorted(f.shuffles))
    return (f"served as: {', '.join(ex.models)}\n"
            f"the same request again:  {again}  (spread {f.repeat_spread:.2f})\n"
            f"five other orders:       {orders}  (order floor {f.order_floor:.2f})")


def named(ex: Explanation) -> str:
    """The facts that clear the line, with their sign, or a dash."""
    both = [*ex.reading.carries, *ex.reading.holds_back]
    return ", ".join(f"{k} {v:+.2f}" for k, v in both) or "-"


def overview(part: str = "live", target: Target = TARGET) -> None:
    """One row per judge for a part: both ends, the line, the order floor, the word, what is named."""
    print(f"{'judge':<10} {'no fact':>8} {'every fact':>11} {'line':>6} {'order floor':>12}  {'reading':<22} named")
    for name, make in JUDGES.items():
        match run(make(), part, target=target):
            case Ok(Explanation() as ex):
                a = ex.attribution
                print(f"{name:<10} {a.none:>8.2f} {a.full:>11.2f} {ex.reading.line:>6.2f} "
                      f"{ex.floors.order_floor:>12.2f}  {ex.reading.word:<22} {named(ex)}")
            case Ok(Quote() as q):
                print(f"{name:<10} not paid yet ({q.calls} calls to ask)")
            case Err(problem):
                print(f"{name:<10} {problem_text(problem)}")


def bill(judge) -> tuple[dict[str, int], float | None]:
    """The new calls per part, and an upper cost for all of them (none for a judge without a price)."""
    new = new_calls(judge)
    if not judge.price.known:
        return new, None
    total = 0.0
    for part, q in quotes(judge).items():
        if isinstance(q, Quote) and q.calls and q.upper_usd is not None:
            total += q.upper_usd * min(new[part], q.calls) / q.calls
    return new, total


def main(argv: list[str]) -> int:
    names = list(JUDGES)
    if "--judge" in argv:
        wanted = argv[argv.index("--judge") + 1] if argv.index("--judge") + 1 < len(argv) else ""
        if wanted not in JUDGES:
            print(f"--judge takes one of: {', '.join(JUDGES)}")
            return 2
        names = [wanted]
    pay = "--pay" in argv
    failed = open_calls = False
    for name in names:
        judge = JUDGES[name]()
        new, usd = bill(judge)
        cost = "no price known, counted in calls" if usd is None else f"at most about ${usd:.3f}"
        print(f"{name}: {sum(new.values())} calls for all six parts; still to pay: {cost}")
        for part in PARTS:
            if not pay:
                match run(judge, part):
                    case Ok(Quote() as q):
                        left, open_calls = f"{q.calls} to ask", True
                    case Ok(Explanation()):
                        left = "all in the ledger"
                    case Err(problem):
                        left = problem_text(problem)
                print(f"  {part:<28} {new[part]:>4} calls of its own, {left}")
                continue
            match run(judge, part, pay=True):
                case Ok(Explanation() as ex):
                    print(f"  {part:<28} {ex.calls:>4} asked, reading: {ex.reading.word}")
                case Ok(Quote() as q):
                    print(f"  {part:<28} still to pay: {quote_text(q)}")
                    failed = True
                case Err(problem):
                    print(f"  {part:<28} {problem_text(problem)}")
                    failed = True
    if not pay and open_calls:
        print("Nothing was called; add --pay to ask.")
    elif not pay:
        print("Nothing was called, and nothing is left: every answer is in the ledger.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
