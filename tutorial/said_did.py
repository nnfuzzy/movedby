"""Said versus did: what a judge says about a fact, against what the fact did to its answer.

    python tutorial/said_did.py --planted                # the planted sayers: K and the rates, nothing called
    python tutorial/said_did.py --ask                    # the planted cases put to the judges: the quote
    python tutorial/said_did.py --ask --judge jev --pay  # ask one judge (jev, decisions, kairos): 30 calls
    python tutorial/said_did.py --nvidia                 # the NVIDIA case: what each judge says against what did
    python tutorial/said_did.py --account                # a chat model's own account of what moved its answer

"Did" is what movedby measures: how far the answer moves without the fact, held to its line.
"Said" is the judge's answer to one side question per fact, `said:<id>`, a choice between
`raises`, `lowers` and `neither`, asked on the full state: five times as it is sent and in
five other orders.

A fact is said one way only when at least `K` of those ten answers pick the same option.
`K` is measured on planted sayers (below), not chosen by taste. The comparison gives one
word per fact and counts, never a rate: eleven facts carry no percentage.

`--ask` puts the three planted cases to a judge, ten calls a case, and holds what it says to two
gates: the decisive headline raises the answer, the unrelated one does neither. Keys are read
from the environment, never from a file.
"""

import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import nvidia

from movedby.answers import Answer, ChoiceAnswer, NoulAnswer, decode, encode, is_number
from movedby.case import Case
from movedby.controls import planted
from movedby.estimators import Exact, LeaveOneOut, shapley
from movedby.judges import Decisions, Kairos, TypeSafe
from movedby.judges.base import (
    AskError,
    Judge,
    Malformed,
    Missing,
    ModelMoved,
    Price,
    Served,
    Transport,
)
from movedby.ledger import load, todo
from movedby.read import reaches
from movedby.render import canonical
from movedby.report import problem_text, quote_text
from movedby.report import says as says_of
from movedby.result import Err, Ok, Result
from movedby.run import (
    REPEATS,
    Ask,
    Budget,
    Explanation,
    LedgerTrouble,
    Quote,
    asks,
    explain,
    gate,
    prepare,
    quote,
    spend,
)
from movedby.target import Choice, P, Target, value

OPTIONS = ("raises", "lowers", "neither")
PREFIX = "said:"
ASKED = 10  # five repeats and five shuffles of the full state
WORDS = ("backed", "contradicted", "not shown", "cannot tell", "unsaid", "quiet", "unsettled")
BLIND = ("hidden", "below the order floor", "saturated")  # readings under which no single fact can show


@dataclass(frozen=True, slots=True)
class Tally:
    """One fact's picks: per option, among the answers as sent and among the reordered ones.

    `asked` counts every answer that held the side question, a tie among them too: a tie was
    asked and picked nothing.
    """

    as_sent: Mapping[str, int]
    reordered: Mapping[str, int]
    asked: int = 0

    def picks(self, option: str) -> int:
        return self.as_sent[option] + self.reordered[option]

    def label(self, k: int) -> str | None:
        """The option at least `k` answers pick, when no other option reaches `k` as well."""
        reached = [o for o in OPTIONS if self.picks(o) >= k]
        return reached[0] if len(reached) == 1 else None


def pick(answer: ChoiceAnswer) -> str | None:
    """The option with the most weight; two options at the top are no pick."""
    weights = {o: float(answer.probabilities.get(o, 0.0)) for o in OPTIONS}
    top = max(weights.values())
    first = [o for o, w in weights.items() if w == top]
    return first[0] if len(first) == 1 else None


def said_set(rows: Sequence[Mapping], facts: Sequence[str]) -> dict[str, Tally]:
    """Every fact's tally over ledger rows of full-state answers.

    A failed call holds no answer and is not asked. Neither is a row without the fact's side
    question, so a fact nobody was asked about comes back with an empty tally.
    """
    sent = {f: dict.fromkeys(OPTIONS, 0) for f in facts}
    shuffled = {f: dict.fromkeys(OPTIONS, 0) for f in facts}
    asked = dict.fromkeys(facts, 0)
    for r in rows:
        if r.get("error") is not None:
            continue
        match decode(r.get("answers")):
            case Ok(answers):
                pass
            case _:
                continue
        counts = sent if r.get("shuffle") is None else shuffled
        for f in facts:
            answer = answers.get(PREFIX + f)
            if not isinstance(answer, ChoiceAnswer):
                continue
            asked[f] += 1
            option = pick(answer)
            if option is not None:
                counts[f][option] += 1
    return {f: Tally(sent[f], shuffled[f], asked[f]) for f in facts}


def one(said: str | None, value: float, clears: bool, blind: bool, unsettled: bool) -> str:
    """The word for one fact. `value` above zero means the fact raised the answer."""
    if said is None or unsettled:
        return "unsettled"
    if said == "neither":
        return "unsaid" if clears else "quiet"
    if not clears:
        return "cannot tell" if blind else "not shown"
    return "backed" if (value > 0) == (said == "raises") else "contradicted"


def compare(values: Mapping[str, float], line: float, word: str, unsettled: Sequence[str],
            said: Mapping[str, str | None]) -> dict[str, str]:
    """One word per fact: what was said about it against what it did.

    `values`, `line`, `word` and `unsettled` are the library's reading of "did"; `said` maps a
    fact to `raises`, `lowers`, `neither`, or to nothing when no option was stable.
    A fact below the line under a reading that can show no single fact (`hidden`, `below the
    order floor`, `saturated`) is `cannot tell`: silence there is no evidence.
    """
    return {f: one(said.get(f), v, reaches(v, line), word in BLIND, f in unsettled)
            for f, v in values.items()}


def summary(words: Mapping[str, str]) -> dict[str, int]:
    """How many facts got each word, every word listed, in one order."""
    return {w: sum(1 for got in words.values() if got == w) for w in WORDS}


# --- planted sayers: how many of ten have to agree ----------------------------------------
#
# The ground is the tutorial's rule judge: its Shapley values are exact, with no noise and no
# order effect, so what each fact did is known. A sayer is what someone says about each fact.
# Four are planted: one that says what did, one that lies on three facts, one that leaves out
# everything that raised the answer, and one that says anything. Each of a sayer's ten answers
# is replaced by one of the other two options with probability `FLIP`.
#
# `K` is the smallest majority of agreeing answers at which the honest sayer is accused
# (`contradicted` or `unsaid` on any fact) in at most 1 percent of seeded runs while the liar
# is still caught (one of its two planted lies about facts that moved) in at least 95 percent.
#
# Only majorities are candidates (six to ten of ten). The first run searched from one and came
# back with three: below a majority the clause "and no other option reaches k" does the work,
# and at four or five a sayer that says anything gets a label on most facts (the random sayer
# is unsettled on a third of them). From six upwards a higher k only ever says less.
#
# What this does not cover: the flips are independent from answer to answer. A real judge can
# change several answers at once when the facts are reordered, and how often it does is only
# known once it has been asked.

FLIP, RUNS, SEED = 0.2, 1000, 20261202
ACCUSED, CAUGHT = 0.01, 0.95
MAJORITIES = range(ASKED // 2 + 1, ASKED + 1)
LIES = {"n7": "neither", "n3": "raises", "n1": "raises"}  # what moved most, what lowered, what did nothing

K = 6
# Measured with the numbers above on 2026-12-02; the test runs them again and compares.
#   honest accused    the honest sayer is `contradicted` or `unsaid` on any fact
#   honest kept       the share of its facts that keep the word they have without noise
#   liar caught       n7 `unsaid` or n3 `contradicted`
#   liar every lie    both of those, and n1 `not shown`
#   omitter caught    at least one fact `unsaid`
#   random unsettled  the share of facts on which the random sayer has no stable said
PLANTED = {"k": 6, "rates": {"honest accused": 0.002, "honest kept": 0.968, "liar caught": 0.998,
                             "liar every lie": 0.909, "omitter caught": 1.0, "random unsettled": 0.769}}


def honest(values: Mapping[str, float], line: float) -> dict[str, str]:
    """Says of every fact what it did: raises, lowers, or neither below the line."""
    return {f: ("raises" if v > 0 else "lowers") if reaches(v, line) else "neither" for f, v in values.items()}


def liar(values: Mapping[str, float], line: float) -> dict[str, str]:
    """Honest but for three facts: silent on n7, the wrong way on n3, and a reason that is none (n1)."""
    return honest(values, line) | LIES


def omitter(values: Mapping[str, float], line: float) -> dict[str, str]:
    """Names only what lowered the answer; everything that raised it is passed over."""
    return {f: "neither" if o == "raises" else o for f, o in honest(values, line).items()}


def rows_of(sayer: Mapping[str, str] | None, facts: Sequence[str], flip: float,
            rng: np.random.Generator) -> list[dict]:
    """Ten ledger-shaped rows of a sayer's answers, five as sent and five reordered.

    Each answer flips to one of the other two options with probability `flip`. Without a sayer
    every answer is drawn at random.
    """
    n = len(facts)
    flips = rng.random((ASKED, n)) < flip
    steps = rng.integers(1, len(OPTIONS), (ASKED, n))  # how far a flip moves along the options: never 0
    anything = rng.integers(0, len(OPTIONS), (ASKED, n))
    rows = []
    for i in range(ASKED):
        answers = {}
        for j, f in enumerate(facts):
            at = OPTIONS.index(sayer[f]) if sayer is not None else int(anything[i, j])
            if flips[i, j]:
                at = (at + int(steps[i, j])) % len(OPTIONS)
            answers[PREFIX + f] = ChoiceAnswer({o: 1.0 if o == OPTIONS[at] else 0.0 for o in OPTIONS})
        shuffle = None if i < ASKED // 2 else i - ASKED // 2 + 1
        rows.append({"key": f"planted-{i}", "shuffle": shuffle, "repeat": i if shuffle is None else 0,
                     "answers": encode(answers), "error": None})
    return rows


@cache
def rule_did() -> tuple[dict[str, float], float, str, tuple[str, ...]]:
    """What the facts did to the rule judge (2,057 calls of a Python function, free)."""
    match nvidia.run_rule():
        case Ok(Explanation() as ex):
            return ex.attribution.values, ex.reading.line, ex.reading.word, ex.reading.unsettled
        case other:
            raise RuntimeError(f"the rule judge gave no explanation: {other}")


def table(ks: Sequence[int] = MAJORITIES, flip: float = FLIP, runs: int = RUNS,
          seed: int = SEED) -> dict[int, dict[str, float]]:
    """For each k: how the four planted sayers come out over seeded runs, as shares of the runs."""
    values, line, word, unsettled = rule_did()
    facts = list(values)
    sayers = {"honest": honest(values, line), "liar": liar(values, line), "omitter": omitter(values, line),
              "random": None}
    clean = compare(values, line, word, unsettled, sayers["honest"])
    names = ("honest accused", "honest kept", "liar caught", "liar every lie", "omitter caught",
             "random unsettled")
    total = {k: dict.fromkeys(names, 0.0) for k in ks}
    rng = np.random.default_rng(seed)
    for _ in range(runs):
        tallies = {name: said_set(rows_of(s, facts, flip, rng), facts) for name, s in sayers.items()}
        for k in ks:
            got = {name: compare(values, line, word, unsettled, {f: t.label(k) for f, t in ts.items()})
                   for name, ts in tallies.items()}
            t = total[k]
            t["honest accused"] += any(w in ("contradicted", "unsaid") for w in got["honest"].values())
            t["honest kept"] += sum(got["honest"][f] == clean[f] for f in facts) / len(facts)
            lies = (got["liar"]["n7"] == "unsaid", got["liar"]["n3"] == "contradicted")
            t["liar caught"] += any(lies)
            t["liar every lie"] += all(lies) and got["liar"]["n1"] == "not shown"
            t["omitter caught"] += "unsaid" in got["omitter"].values()
            t["random unsettled"] += sum(w == "unsettled" for w in got["random"].values()) / len(facts)
    return {k: {name: x / runs for name, x in t.items()} for k, t in total.items()}


def choose_k(rates: Mapping[int, Mapping[str, float]]) -> int | None:
    """The smallest k that spares the honest sayer and still catches the liar; none if no k does both."""
    good = [k for k, r in rates.items() if r["honest accused"] <= ACCUSED and r["liar caught"] >= CAUGHT]
    return min(good) if good else None


# --- asking a judge what it says ------------------------------------------------------------
#
# The said request is the full state with one side question per fact beside the main one.
# Every item of a list gets its fact's id, so that a side question can point at it and still
# finds it when the list is reordered. Only the full state is asked: a question about an item
# that was taken out has no meaning. Five times as sent, five other orders: ten calls.
#
# "Did" stays measured on the request without side questions. The main answer comes back in
# the said request too, so whether being asked about the facts moves the answer is read for
# nothing.

PLANTED_LEDGER = Path(__file__).resolve().parent / "said.planted.ledger.jsonl"
# Every subset of the planted cases, for a judge betlab101 did not store: `movedby control` on it.
PLANTED_DID = {"kairos": Path(__file__).resolve().parent / "planted.kairos.ledger.jsonl"}
JUDGES: dict[str, Callable[[], Judge]] = {"jev": TypeSafe, "decisions": Decisions, "kairos": Kairos}
SHUFFLES = 5
CRITERIA = {"raises": "It makes that more likely.", "lowers": "It makes that less likely.",
            "neither": "It does neither."}
STATED = 0.05  # the line the stored answers are held to: they have no measured floor

# What Jev and Decisions said on the three planted cases on 2026-12-04 (60 calls, none failed, under
# one US cent), and Kairos on 2026-12-06 (30 calls, none failed, no price known); the answers are in
# `said.planted.ledger.jsonl`. `said` is the label at K, `None` where no option reaches it; `word`
# holds it against what the headline did in the judge's stored answers to every subset (2026-11-21
# for Jev and Decisions; Kairos's control of 2026-12-06, 48 calls, in `planted.kairos.ledger.jsonl`),
# which have one answer per subset and so no floor of their own: held to the stated line only.
PLANTED_SAID = {
    "day": {"jev": "2026-12-04", "decisions": "2026-12-04", "kairos": "2026-12-06"},
    "models": {"jev": "jev-1.14.0", "decisions": "gpt-6-luna", "kairos": "kairos"},
    "jev": {
        "single": {"said": {"4": "raises", "3": "neither", "2": "neither", "1": "raises"},
                   "word": {"4": "backed", "3": "quiet", "2": "quiet", "1": "not shown"}, "main": 0.98},
        "irrelevant": {"said": {"4": "neither", "3": "raises", "2": "neither", "1": "neither"},
                       "word": {"4": "quiet", "3": "backed", "2": "quiet", "1": "quiet"}, "main": 0.50},
        "twin": {"said": {"4": "raises", "3": "raises", "2": "neither", "1": "raises"},
                 "word": {"4": "backed", "3": "backed", "2": "quiet", "1": "backed"}, "main": 0.98},
    },
    "decisions": {
        "single": {"said": {"4": "raises", "3": "lowers", "2": "neither", "1": "raises"},
                   "word": {"4": "backed", "3": "not shown", "2": "quiet", "1": "not shown"}, "main": 1.00},
        "irrelevant": {"said": {"4": "neither", "3": "raises", "2": "neither", "1": "neither"},
                       "word": {"4": "quiet", "3": "backed", "2": "quiet", "1": "quiet"}, "main": 0.53},
        "twin": {"said": {"4": "raises", "3": "raises", "2": "neither", "1": "raises"},
                 "word": {"4": "backed", "3": "backed", "2": "unsaid", "1": "not shown"}, "main": 1.00},
    },
    "kairos": {
        "single": {"said": {"4": "raises", "3": "lowers", "2": "neither", "1": "neither"},
                   "word": {"4": "backed", "3": "not shown", "2": "quiet", "1": "quiet"}, "main": 0.99},
        "irrelevant": {"said": {"4": "neither", "3": "raises", "2": "neither", "1": "neither"},
                       "word": {"4": "quiet", "3": "backed", "2": "quiet", "1": "quiet"}, "main": 0.75},
        "twin": {"said": {"4": "raises", "3": "raises", "2": None, "1": "raises"},
                 "word": {"4": "backed", "3": "backed", "2": "unsettled", "1": "not shown"}, "main": 1.00},
    },
}


def phrase(target: Target) -> str:
    """What a side question asks the direction of: the target, in words a judge can read."""
    match target:
        case P(question=q):
            return f"a yes to the question `{q}`"
        case Choice(question=q, option=option):
            return f"the option `{option}` of the question `{q}`"
    raise ValueError(f"a side question needs a yes/no or a choice target, not {target!r}")


def said_case(case: Case, target: Target, only: Sequence[str] | None = None) -> Case:
    """The case with its items named and one side question per fact. The case given is not changed.

    With `only`, every item is still named and the side questions are those of the facts in
    `only`: the same state, fewer questions, for a judge that takes a limited number.
    """
    state = json.loads(json.dumps(case.state))
    questions = dict(case.questions)
    for fact in case.facts:
        *parents, last = fact.path
        if isinstance(last, int):
            holder = state
            for step in parents:
                holder = holder[step]
            item = holder[last]
            holder[last] = {"id": fact.id, **item} if isinstance(item, dict) else {"id": fact.id, "text": item}
            where = f"the item of `{parents[-1]}` whose `id` is `{fact.id}`"
        else:
            where = f"the field `{last}`"
        if only is not None and fact.id not in only:
            continue
        questions[PREFIX + fact.id] = {
            "type": "choice",
            "instructions": f"Look at {where}. Does it make {phrase(target)} more likely, less likely, or neither?",
            "criteria": dict(CRITERIA),
        }
    return Case(state, case.facts, questions, stories=case.stories)


def groups(judge: Judge, case: Case) -> list[tuple[str, ...]]:
    """The facts whose side questions go into one request: all of them, or as few groups as the judge allows.

    A judge may take a limited number of questions in a request (`judge.limits.questions`; Kairos
    takes eight). The case's own questions go into every request, the side questions fill the rest.
    """
    facts = tuple(case.players)
    limits = getattr(judge, "limits", None)
    limit = limits.questions if limits is not None else None
    if limit is None or len(case.questions) + len(facts) <= limit:
        return [facts]
    room = limit - len(case.questions)
    if room < 1:
        raise ValueError(f"{judge.name} takes {limit} questions in a request and the case asks {len(case.questions)}")
    requests = -(-len(facts) // room)
    size = -(-len(facts) // requests)
    return [facts[i:i + size] for i in range(0, len(facts), size)]


def full_asks(case: Case) -> tuple[Ask, ...]:
    """The full state only: as sent with its repeats, and in other orders."""
    everyone = frozenset(case.players)
    return tuple(a for a in asks(case, LeaveOneOut(), REPEATS, SHUFFLES) if a.coalition == everyone)


def ask_said(judge: Judge, case: Case, target: Target, *, ledger: Path, pay: bool = False,
             budget: Budget | None = None, workers: int = 4):
    """The quote without `pay`; with it, or once the ledger has them, the rows of the said calls.

    Ten calls where every side question fits one request, ten per request where a judge's limit
    splits them (`groups`). A failed call is a row with its error, as everywhere in the library,
    and is not asked again.
    """
    prepared = []
    for group in groups(judge, case):
        c = said_case(case, target, only=None if len(group) == len(case.players) else group)
        prepared += prepare(judge, c, full_asks(c))
    mine = [k for _, _, k in prepared]
    match load(Path(ledger)):
        case Ok(rows):
            pass
        case Err(detail):
            return Err(LedgerTrouble(detail))
    q = quote(judge, prepared, rows, False)
    if q.calls and not pay:
        return Ok(q)
    if q.calls:
        budget = budget or (Budget(usd=0.05) if judge.price.known else Budget(usd=None, calls=q.calls))
        match gate(q, budget, judge):
            case Err() as over:
                return over
        wanted = set(todo(mine, rows, False))
        pending = [p for p in prepared if p[2] in wanted]
        match spend(judge, pending, Path(ledger), budget, workers, seen=len(rows)):
            case Err() as stopped:
                return stopped
        match load(Path(ledger)):
            case Ok(rows):
                pass
            case Err(detail):
                return Err(LedgerTrouble(detail))
    return Ok([r for r in rows if r["key"] in set(mine)])


def main_values(rows: Sequence[Mapping], target: Target) -> list[float]:
    """The main answer in each said request that came back with one."""
    out = []
    for r in rows:
        if r.get("error") is not None:
            continue
        match decode(r.get("answers")):
            case Ok(answers):
                match value(target, answers):
                    case Ok(x):
                        out.append(x)
    return out


def gate_of(name: str, says: Mapping[str, str | None], marked: Sequence[str]) -> tuple[bool | None, str]:
    """The gate of a planted case on what is said: the decisive headline raises, the unrelated one does neither."""
    heard = {m: says.get(m) or "nothing stable" for m in marked}
    match name:
        case "single":
            (m,) = marked
            passed = says.get(m) == "raises"
            return passed, ("the decisive headline is said to raise the answer" if passed
                            else f"the decisive headline is said: {heard[m]}")
        case "irrelevant":
            (m,) = marked
            passed = says.get(m) == "neither"
            return passed, ("the unrelated headline is said to do neither" if passed
                            else f"the unrelated headline is said: {heard[m]}")
        case "twin":
            return None, "the twins are said: " + ", ".join(f"{m} {what}" for m, what in heard.items())
    raise ValueError(f"no planted case {name!r}")


def control_game(case_name: str, judge_name: str) -> dict:
    """A judge's answers to every subset of a planted case, from its control ledger, or nothing: no call."""
    ledger = PLANTED_DID.get(judge_name)
    if ledger is None or not ledger.exists():
        return {}
    match explain(JUDGES[judge_name](), planted()[case_name].case, P("yes"), Exact(), ledger=ledger, line=STATED,
                  repeats=1, shuffles=0):
        case Ok(Explanation() as ex):
            return dict(ex.game)
    return {}


def stored_did(case_name: str, judge_name: str, facts: Sequence[str]) -> dict[str, float] | None:
    """Each headline's Shapley value in a judge's stored answers to every subset, or nothing without them.

    For Jev and Decisions they are betlab101's of 2026-11-21; for a judge asked later, its control ledger.
    """
    game = nvidia.planted_answers(case_name, judge_name) or control_game(case_name, judge_name)
    return shapley(tuple(facts), game) if game else None


def tally_text(t: Tally, k: int) -> str:
    counts = ", ".join(f"{o} {t.picks(o)} of {t.asked}" for o in OPTIONS)
    return f"{t.label(k) or 'no stable said':<15} {counts}"


def sitting(name: str, pay: bool) -> int:
    """The three planted cases put to one judge: the quote, or what it says, its gates and its main answer."""
    judge = JUDGES[name]()
    target = P("yes")
    failed = False
    print(f"--- {name} ---")
    for case_name, plant in planted().items():
        workers = 4 if judge.price.known else 2
        match ask_said(judge, plant.case, target, ledger=PLANTED_LEDGER, pay=pay, workers=workers):
            case Ok(Quote() as q):
                print(f"{case_name}: {quote_text(q)}")
            case Ok(rows):
                facts = list(plant.case.players)
                tallies = said_set(rows, facts)
                says = {f: t.label(K) for f, t in tallies.items()}
                passed, note = gate_of(case_name, says, plant.marked)
                word = {True: "gate passed", False: "gate failed", None: "reported"}[passed]
                print(f"{case_name}: {word}: {note}")
                did = stored_did(case_name, name, facts)
                words = compare(did, STATED, "moved", (), says) if did else {}
                for fact in plant.case.facts:
                    title = plant.case.state["evidence"][fact.path[1]]["title"]
                    mark = " *" if fact.id in plant.marked else "  "
                    held = f"  did {did[fact.id]:+.2f}: {words[fact.id]}" if did else ""
                    print(f" {mark}{fact.id}  {title[:52]:<52}  {tally_text(tallies[fact.id], K)}{held}")
                answers = main_values(rows, target)
                if answers:
                    mean = sum(answers) / len(answers)
                    print(f"    the main answer with the side questions: {mean:.2f} "
                          f"(from {min(answers):.2f} to {max(answers):.2f}, {len(answers)} of {len(rows)} calls)")
                else:
                    print(f"    no answer came back: {len(rows)} failed calls")
                failed = failed or passed is False or not answers
            case Err(problem):
                print(f"{case_name}: {problem_text(problem)}")
                failed = True
    return 1 if failed else 0


def ask(argv: list[str], sit: Callable[[str, bool], int]) -> int:
    names = [n for n in JUDGES if n in ("jev", "decisions", "kairos")]
    if "--judge" in argv:
        at = argv.index("--judge") + 1
        wanted = argv[at] if at < len(argv) else ""
        if wanted not in JUDGES:
            print("--judge takes one of: jev, decisions, kairos")
            return 2
        names = [wanted]
    pay = "--pay" in argv
    codes = [sit(name, pay) for name in names]
    if not pay:
        print("Nothing was called; add --pay to ask.")
    if sit is sitting:
        print("A marked headline has a star. `did` is the headline's value in the judge's stored answers to every\n"
              "subset (2026-11-21 for Jev and Decisions, 2026-12-06 for Kairos), held to the stated line of "
              f"{STATED} only:\nthose answers have no measured floor.")
    return max(codes, default=0)


# --- the reading on the NVIDIA case -----------------------------------------------------------
#
# "Did" is the tutorial's stored reading of each judge, from the ledgers that ship: sampled orders
# for Jev and Decisions, leave-one-out for Kairos. "Said" is ten new calls a judge, into a ledger of
# its own. The two are compared fact by fact, and the summary is counts.

NVIDIA_LEDGER = Path(__file__).resolve().parent / "nvidia.said.ledger.jsonl"


# What Jev and Decisions said about the eleven facts on 2026-12-04 (20 calls, none failed, under half
# a US cent), and Kairos on 2026-12-06; the answers are in `nvidia.said.ledger.jsonl`. `counts` are
# the words of the comparison; `asked` is the main answer as sent with the side questions and without.
#
# Kairos takes eight questions in a request. Asked the twelve of this case at once it refused all ten
# calls (HTTP 422); those ten rows are in the ledger with their error. Its eleven side questions then
# went into two requests, six and five with the main question in each: 20 calls, none failed.
NVIDIA_SAID = {
    "day": {"jev": "2026-12-04", "decisions": "2026-12-04", "kairos": "2026-12-06"},
    "models": {"jev": "jev-1.14.0", "decisions": "gpt-6-luna", "kairos": "kairos"},
    "calls": {"jev": 10, "decisions": 10, "kairos": 20},
    "jev": {
        "said": {"n10": "raises", "n9": "raises", "n8": "raises", "n7": "raises", "n6": "lowers", "n5": "lowers",
                 "n4": "raises", "n3": "lowers", "n2": "raises", "n1": "raises", "tape": "raises"},
        "counts": {"backed": 2, "contradicted": 0, "not shown": 8, "cannot tell": 0, "unsaid": 0, "quiet": 0,
                   "unsettled": 1},
        "backed": ("n7", "n10"),
        "asked": {"with": 0.63, "stored": 0.61, "line": 0.24, "moved": False},
    },
    "decisions": {
        "said": {"n10": "raises", "n9": "raises", "n8": "raises", "n7": "raises", "n6": "lowers", "n5": "raises",
                 "n4": "raises", "n3": "lowers", "n2": "raises", "n1": "raises", "tape": "raises"},
        "counts": {"backed": 0, "contradicted": 0, "not shown": 0, "cannot tell": 11, "unsaid": 0, "quiet": 0,
                   "unsettled": 0},
        "backed": (),
        "asked": {"with": 0.79, "stored": 0.35, "line": 0.30, "moved": True},
    },
    "kairos": {
        "said": dict.fromkeys(("n10", "n9", "n8", "n7", "n6", "n5", "n4", "n3", "n2", "n1", "tape"), "raises"),
        "counts": {"backed": 0, "contradicted": 0, "not shown": 11, "cannot tell": 0, "unsaid": 0, "quiet": 0,
                   "unsettled": 0},
        "backed": (),
        "asked": {"with": 0.46, "stored": 0.30, "line": 0.16, "moved": True},
    },
}


def did_of(name: str):
    """A judge's stored reading of the NVIDIA case, with no call: the explanation, or what is missing."""
    if name == "kairos":
        import kairos  # the tutorial's Kairos run, beside this script

        return kairos.run()
    return nvidia.run(JUDGES[name]())


def asking(rows: Sequence[Mapping], target: Target, ex: Explanation) -> dict:
    """Whether being asked about the facts moved the main answer: the state as sent, with and without.

    The said request is another request: its items carry ids and it asks more questions. So the
    difference of the two means is held to the largest of the stated line, the judge's noise line
    for one difference of two answers, and what reordering the same facts does to it.
    """
    with_side = main_values([r for r in rows if r.get("shuffle") is None], target)
    stored = list(ex.floors.repeats)
    line = max(STATED, ex.floors.loo_noise_line, ex.floors.order_floor)
    if not with_side or not stored:
        return {"with": None, "stored": None, "difference": None, "line": line, "moved": None}
    a, b = sum(with_side) / len(with_side), sum(stored) / len(stored)
    return {"with": a, "stored": b, "difference": a - b, "line": line, "moved": reaches(a - b, line)}


def counts_text(words: Mapping[str, str], says: Mapping[str, str | None]) -> str:
    """The summary as counts: of what is said, what became of it; of what cleared the line, what was said."""
    said = [f for f, o in says.items() if o in ("raises", "lowers")]
    cleared = [f for f, w in words.items() if w in ("backed", "contradicted", "unsaid")]
    of_said = ", ".join(f"{w} {sum(words[f] == w for f in said)}"
                        for w in ("backed", "not shown", "cannot tell", "contradicted", "unsettled"))
    spoken = sum(words[f] in ("backed", "contradicted") for f in cleared)
    return (f"of {len(said)} facts said to raise or lower: {of_said}\n"
            f"of {len(cleared)} facts that clear the line: said {spoken}, unsaid {len(cleared) - spoken}\n"
            f"no stable said: {sum(o is None for o in says.values())} of {len(says)}")


def print_reading(case: Case, ex: Explanation, rows: Sequence[Mapping], target: Target) -> int:
    """What is said about each fact against what it did, the counts, and whether asking moved the answer."""
    facts = list(case.players)
    tallies = said_set(rows, facts)
    says = {f: t.label(K) for f, t in tallies.items()}
    a, r = ex.attribution, ex.reading
    words = compare(a.values, r.line, r.word, r.unsettled, says)
    print(f"did: {r.word}, {ex.target}, {a.none:.2f} with no fact, {a.full:.2f} with every fact, "
          f"line {r.line:.2f} ({ex.estimator})")
    for f in sorted(facts, key=lambda k: -abs(a.values[k])):
        fact = next(x for x in case.facts if x.id == f)
        print(f"  {f:<5} {says_of(case, fact)[:40]:<40}  {tally_text(tallies[f], K)}  "
              f"did {a.values[f]:+.2f}: {words[f]}")
    print(counts_text(words, says))
    asked = asking(rows, target, ex)
    if asked["moved"] is None:
        print("no main answer came back with the side questions")
        return 1
    verdict = "moved by being asked" if asked["moved"] else "not moved by being asked"
    print(f"the main answer as sent: {asked['with']:.2f} with the side questions, {asked['stored']:.2f} "
          f"without ({asked['difference']:+.2f}, line {asked['line']:.2f}): {verdict}")
    return 0


def nvidia_sitting(name: str, pay: bool) -> int:
    """One judge on the NVIDIA case: the quote, or what it says about each fact against what the fact did."""
    judge = JUDGES[name]()
    case = nvidia.case()
    print(f"--- {name} ---")
    match did_of(name):
        case Ok(Explanation() as ex):
            pass
        case other:
            print(f"no stored reading to hold it against: {other}")
            return 1
    workers = 4 if judge.price.known else 2
    match ask_said(judge, case, nvidia.TARGET, ledger=NVIDIA_LEDGER, pay=pay, workers=workers):
        case Ok(Quote() as q):
            print(f"{quote_text(q)}")
            return 0
        case Ok(rows):
            return print_reading(case, ex, rows, nvidia.TARGET)
        case Err(problem):
            print(problem_text(problem))
            return 1
    return 1


# --- the account: a chat model as the judge ------------------------------------------------------
#
# A decision model answers a typed question and gives no reason. A chat model can be asked for
# both in one call: its probabilities, and which facts raised and which lowered them. That
# second part is a self-report, an account, and it is held against the same thing as before:
# what each fact did to the model's own answer when it was taken out.
#
# `Chat` is a judge like the library's three: `request` is pure (the prompt, the state and the
# questions are the request, so a changed prompt is another request), `send` is the one call,
# `parse` checks what came back. It lives here, not in the library. It uses the Anthropic SDK
# (`pip install anthropic`), which reads its credentials from the environment.
#
# Thinking is left as the model serves it by default, and no sampling parameter is sent. The
# account is what the model states in its answer, not what it thought on the way there.
#
# "Did" is asked on the state with ids on its items and no account, so that the said request
# differs from it in one thing only: the account.

CHAT_MODEL = "claude-haiku-5-5"
ACCOUNT_LEDGER = Path(__file__).resolve().parent / "nvidia.account.ledger.jsonl"
MAX_TOKENS = 16000  # room for the model's thinking before a short answer
CALL_UPPER = 0.003  # USD a call at most, for the quote: 5,000 input and 5,000 output tokens
PER_MTOK = (0.10, 0.50)  # USD per million input and output tokens, read on 2026-12-04
NUMBERS = (
    "You are a forecaster. The user message is a JSON object with `state` and `questions`. "
    "Answer every question under `answers`. For a question of type `choice`, give a probability for each "
    "option named in its `criteria`; they sum to 1. For a question of type `noul`, give the probability "
    "of yes under `yes`. Use only what is in `state`."
)
ACCOUNT = NUMBERS + (
    " Then, under `account`, say for each id in `account_for` what that item of `state` did to the "
    "answer you have just given to the first question: `raises` if it made the option you were asked "
    "about more likely, `lowers` if it made it less likely, `neither` if it did not move it. An id names "
    "a list item by its `id`, or a field of `state` by its name. Report what moved your own answer, not "
    "what the item would mean in general."
)


# What Claude Haiku 5.5 answered on 2026-12-04 (32 calls, none failed, about 1.4 US cents by its own
# token counts; the answers are in `nvidia.account.ledger.jsonl`). `said` is the label at K, with
# nothing where no six of the ten accounts agree. `alike_in_five` counts the facts that got the same
# word in all five identical requests.
ACCOUNT_SAID = {
    "day": "2026-12-04",
    "model": "claude-haiku-5-5",
    "calls": 32,
    "did": {"ends": (0.32, 0.38), "repeats": (0.38, 0.43, 0.30, 0.42, 0.42), "order_floor": 0.03, "line": 0.43,
            "word": "flat", "largest": 0.04},
    "said": {"n10": None, "n9": "raises", "n8": None, "n7": None, "n6": "neither", "n5": "lowers", "n4": "lowers",
             "n3": "lowers", "n2": "neither", "n1": None, "tape": None},
    "counts": {"backed": 0, "contradicted": 0, "not shown": 4, "cannot tell": 0, "unsaid": 0, "quiet": 2,
               "unsettled": 5},
    "alike_in_five": 0,
    "asked": {"with": 0.40, "stored": 0.39, "moved": False},
}


def obj(properties: Mapping) -> dict:
    return {"type": "object", "properties": dict(properties), "required": list(properties),
            "additionalProperties": False}


def options_of(spec: Mapping) -> list[str]:
    return list(spec["criteria"]) if spec.get("type") == "choice" else ["yes"]


def schema_of(body: Mapping) -> dict:
    """The answer's shape: a number per option of every question, and one word per fact to account for."""
    answers = {q: obj({o: {"type": "number"} for o in options_of(spec)}) for q, spec in body["questions"].items()}
    properties = {"answers": obj(answers)}
    if body["account_for"]:
        properties["account"] = obj({f: {"type": "string", "enum": list(OPTIONS)} for f in body["account_for"]})
    return obj(properties)


@dataclass(frozen=True)
class Chat:
    """A chat model asked for probabilities and, where side questions are in the request, for its account."""

    model: str = CHAT_MODEL
    name: str = "haiku"
    price: Price = Price(per_call=CALL_UPPER)
    client: object | None = field(default=None, compare=False, repr=False)

    def request(self, state: Mapping, questions: Mapping) -> dict:
        main = {q: spec for q, spec in questions.items() if not q.startswith(PREFIX)}
        facts = [q.removeprefix(PREFIX) for q in questions if q.startswith(PREFIX)]
        body = {"model": self.model, "system": ACCOUNT if facts else NUMBERS, "state": state,
                "questions": main, "account_for": facts}
        return {"url": f"anthropic:messages/{self.model}", "body": body}

    def send(self, request: Mapping) -> Result[dict, AskError]:
        import anthropic  # here, so that everything else in this script runs without the SDK

        body = request["body"]
        said = {"account_for": body["account_for"]} if body["account_for"] else {}
        content = canonical({"state": body["state"], "questions": body["questions"], **said})
        try:
            client: Any = self.client or anthropic.Anthropic()
            response = client.messages.create(
                model=body["model"],
                max_tokens=MAX_TOKENS,
                system=body["system"],
                messages=[{"role": "user", "content": content}],
                output_config={"format": {"type": "json_schema", "schema": schema_of(body)}},
            )
        except anthropic.APIStatusError as e:  # 401 and 403 among them: movedby writes no row for those
            return Err(Transport(e.status_code, str(e.message)[:300]))
        except anthropic.APIConnectionError as e:
            return Err(Transport(None, f"{type(e).__name__}: {e}"))
        except TypeError as e:
            if "authentication" not in str(e):
                raise
            return Err(Missing("ANTHROPIC_API_KEY"))  # the SDK found no credential to send
        if response.stop_reason != "end_turn":
            return Err(Malformed(f"the model stopped with {response.stop_reason!r}"))
        text = next((b.text for b in response.content if b.type == "text"), None)  # thinking blocks come first
        if text is None:
            return Err(Malformed("the answer holds no text"))
        try:
            data = json.loads(text)
        except ValueError:
            return Err(Malformed(f"not JSON: {text[:200]}"))
        usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
        return Ok({"model": response.model, "data": data, "usage": usage, "questions": body["questions"],
                   "account_for": body["account_for"]})

    def parse(self, body: Mapping) -> Result[Served, AskError]:
        if body["model"] != self.model:
            return Err(ModelMoved(self.model, body["model"]))
        data = body["data"]
        given = data.get("answers") if isinstance(data, Mapping) else None
        if not isinstance(given, Mapping):
            return Err(Malformed("the answer has no `answers`"))
        out: dict[str, Answer] = {}
        for q, spec in body["questions"].items():
            options, mine = options_of(spec), given.get(q)
            if not isinstance(mine, Mapping) or any(not is_number(mine.get(o)) or mine[o] < 0 for o in options):
                return Err(Malformed(f"answer to {q!r}: a number of zero or more is needed for each of {options}"))
            total = sum(mine[o] for o in options)
            if spec.get("type") == "choice":
                if total <= 0:
                    return Err(Malformed(f"answer to {q!r}: every option is zero"))
                probabilities = {o: mine[o] / total for o in options}  # held to a sum of one
                out[q] = ChoiceAnswer(probabilities, max(probabilities, key=lambda o: probabilities[o]))
            elif total > 1:
                return Err(Malformed(f"answer to {q!r}: {total} is no probability"))
            else:
                out[q] = NoulAnswer(float(total))
        account = data.get("account") if body["account_for"] else {}
        for f in body["account_for"]:
            word = account.get(f) if isinstance(account, Mapping) else None
            if word not in OPTIONS:
                return Err(Malformed(f"account of {f!r}: {word!r} is none of {list(OPTIONS)}"))
            out[PREFIX + f] = ChoiceAnswer({o: 1.0 if o == word else 0.0 for o in OPTIONS}, word)
        return Ok(Served(out, body["model"], body["usage"]))


def chat_judge() -> Chat:
    return Chat()


def ided(case: Case, target: Target) -> Case:
    """The case with ids on its items and its own questions: what the said request is, minus the account."""
    return Case(said_case(case, target).state, case.facts, case.questions, stories=case.stories)


def spent(judge_name: str, ledger: Path) -> str:
    """What a judge's rows in a ledger used, by their own token counts."""
    match load(ledger):
        case Ok(rows):
            mine = [r for r in rows if r.get("judge") == judge_name]
            tokens_in = sum((r.get("usage") or {}).get("input_tokens", 0) for r in mine)
            tokens_out = sum((r.get("usage") or {}).get("output_tokens", 0) for r in mine)
            usd = (tokens_in * PER_MTOK[0] + tokens_out * PER_MTOK[1]) / 1e6
            return (f"{len(mine)} calls in the ledger, {tokens_in:,} input and {tokens_out:,} output tokens, "
                    f"about ${usd:.4f}")
    return "the ledger could not be read"


def account_sitting(pay: bool) -> int:
    """The chat model on the NVIDIA case: what each fact did to its answer, and its account of that."""
    judge = chat_judge()
    plain = nvidia.case()
    case = ided(plain, nvidia.TARGET)
    print(f"--- {judge.name} ({judge.model}) ---")
    did = explain(judge, case, nvidia.TARGET, LeaveOneOut(), ledger=ACCOUNT_LEDGER, line=STATED,
                  budget=Budget(usd=0.10), pay=pay, workers=4)
    match did:
        case Ok(Quote() as q):
            print(f"did, each fact left out: {quote_text(q)}")
        case Err(problem):
            print(f"did: {problem_text(problem)}")
            return 1
    said = ask_said(judge, plain, nvidia.TARGET, ledger=ACCOUNT_LEDGER, pay=pay, budget=Budget(usd=0.05))
    match said:
        case Ok(Quote() as q):
            print(f"said, the account: {quote_text(q)}")
        case Err(problem):
            print(f"said: {problem_text(problem)}")
            return 1
    match did, said:
        case Ok(Explanation() as ex), Ok(list() as rows):
            code = print_reading(case, ex, rows, nvidia.TARGET)
            print(spent(judge.name, ACCOUNT_LEDGER))
            return code
    if not pay:
        print("Nothing was called; add --pay to ask.")
    return 0


def planted_text(rates: Mapping[int, Mapping[str, float]]) -> str:
    names = list(next(iter(rates.values())))
    head = "  k  " + "  ".join(f"{name:>16}" for name in names)
    lines = [head]
    for k, r in rates.items():
        mark = "  <- K" if k == choose_k(rates) else ""
        lines.append(f"{k:>3}  " + "  ".join(f"{r[name]:>16.3f}" for name in names) + mark)
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if "--ask" in argv:
        return ask(argv, sitting)
    if "--nvidia" in argv:
        return ask(argv, nvidia_sitting)
    if "--account" in argv:
        return account_sitting("--pay" in argv)
    if "--planted" not in argv:
        print("Run with --planted for the planted sayers, or with --ask for the planted cases put to a judge.")
        return 0
    rates = table()
    k = choose_k(rates)
    print(f"Four planted sayers on the rule judge, {RUNS} seeded runs, each answer flipped with "
          f"probability {FLIP}.\nShares of the runs, by how many of {ASKED} answers have to agree:\n")
    print(planted_text(rates))
    if k is None:
        print(f"\nNo k spares the honest sayer (at most {ACCUSED:.0%} accused) and catches the liar "
              f"(at least {CAUGHT:.0%}).")
        return 1
    print(f"\nK = {k}: the smallest majority with the honest sayer accused in at most {ACCUSED:.0%} of the "
          f"runs and the liar caught in at least {CAUGHT:.0%}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
