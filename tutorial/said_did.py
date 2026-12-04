"""Said versus did: what a judge says about a fact, against what the fact did to its answer.

    python tutorial/said_did.py --planted     # the planted sayers: K and the measured rates, nothing called

"Did" is what movedby measures: how far the answer moves without the fact, held to its line.
"Said" is the judge's answer to one side question per fact, `said:<id>`, a choice between
`raises`, `lowers` and `neither`, asked on the full state: five times as it is sent and in
five other orders.

A fact is said one way only when at least `K` of those ten answers pick the same option.
`K` is measured on planted sayers (below), not chosen by taste. The comparison gives one
word per fact and counts, never a rate: eleven facts carry no percentage.

Nothing here calls a judge yet. The paid ends come later.
"""

import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache

import numpy as np
import nvidia

from movedby.answers import ChoiceAnswer, decode, encode
from movedby.read import reaches
from movedby.result import Ok
from movedby.run import Explanation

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


def planted_text(rates: Mapping[int, Mapping[str, float]]) -> str:
    names = list(next(iter(rates.values())))
    head = "  k  " + "  ".join(f"{name:>16}" for name in names)
    lines = [head]
    for k, r in rates.items():
        mark = "  <- K" if k == choose_k(rates) else ""
        lines.append(f"{k:>3}  " + "  ".join(f"{r[name]:>16.3f}" for name in names) + mark)
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if "--planted" not in argv:
        print("Nothing is asked yet: the paid ends are not built. Run with --planted for the planted sayers.")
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
