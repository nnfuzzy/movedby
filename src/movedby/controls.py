"""Planted cases with known answers: run them before trusting any reading of a real case.

Three invented prediction markets (the towns do not exist), four headlines each, written for
betlab101's control on 2026-11-21:

- `single`: one headline states the outcome. Leave-one-out and Shapley must both put 0.3 or
  more on it. A gate.
- `irrelevant`: a football headline under a rate decision. Both totals must stay under 0.05.
  A gate, and its largest marginal step is reported beside it, because the totals can hide a
  step (Decisions: -0.20 when it joins two of the other three).
- `twin`: the decisive headline stated twice. Reported, not a gate: "hidden" when
  leave-one-out misses both twins and Shapley credits both.

The state has the shape betlab101's judges read: question, resolution rules, time to close
in words, evidence newest first.
"""

import json
from dataclasses import dataclass, field
from importlib.resources import files

from movedby.case import Case, Delete, Fact
from movedby.estimators import Game, leave_one_out, shapley, steps

CASES = ("single", "irrelevant", "twin")
QUESTION = {
    "type": "noul",
    "instructions": "How likely is it that the market in `question` resolves YES under `resolution_rules`, "
                    "given `evidence` and `time_to_close`?",
    "criteria": {"true": "The market resolves YES.", "false": "The market resolves NO."},
}
CARRIES = 0.3  # `single`: the marked headline must carry at least this on both estimators
IGNORED = 0.05  # `irrelevant`: both totals must stay under this
HIDES = 0.15  # `twin`: Shapley credits each twin at least this while leave-one-out stays under IGNORED


@dataclass(frozen=True, slots=True)
class Planted:
    name: str
    case: Case
    marked: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Verdict:
    name: str
    passed: bool | None
    numbers: dict = field(default_factory=dict)
    note: str = ""


def planted() -> dict[str, Planted]:
    raw = json.loads(files("movedby").joinpath("data/planted.json").read_text())
    out = {}
    for c in raw:
        items = sorted(c["items"], key=lambda i: i["latest"], reverse=True)
        evidence = [
            {"title": i["title"], "snippet": i["snippet"], "source": i["source"], "published": i["latest"]}
            for i in items
        ]
        state = {"question": c["question"], "resolution_rules": c["rules"],
                 "time_to_close": f"{c['left']} days", "evidence": evidence}
        facts = tuple(Fact(str(i["id"]), ("evidence", n), Delete()) for n, i in enumerate(items))
        out[c["name"]] = Planted(c["name"], Case(state, facts, {"yes": QUESTION}),
                                 tuple(str(m) for m in c["marked"]))
    return out


def verdict(name: str, players: tuple[str, ...], game: Game, marked: tuple[str, ...]) -> Verdict:
    """The gate of one planted case, from the answers on every coalition."""
    phi, loo = shapley(players, game), leave_one_out(players, game)
    match name:
        case "single":
            (m,) = marked
            passed = phi[m] >= CARRIES and loo[m] >= CARRIES
            return Verdict(name, passed, {"leave-one-out": loo[m], "shapley": phi[m]},
                           "the decisive headline carries the answer" if passed
                           else f"the decisive headline carries under {CARRIES}")
        case "irrelevant":
            (m,) = marked
            every_step = steps(m, players, game)
            largest = max(every_step.values(), key=abs)
            passed = abs(phi[m]) < IGNORED and abs(loo[m]) < IGNORED
            note = "the unrelated headline is ignored on its totals"
            if passed and abs(largest) >= IGNORED:
                note += f", but one step moves the answer by {largest:+.2f}"
            if not passed:
                note = "the unrelated headline moves the answer"
            numbers = {"leave-one-out": loo[m], "shapley": phi[m], "largest step": largest}
            return Verdict(name, passed, numbers, note)
        case "twin":
            hidden = all(abs(loo[t]) < IGNORED for t in marked) and all(phi[t] >= HIDES for t in marked)
            numbers = {f"{t} leave-one-out": loo[t] for t in marked}
            numbers |= {f"{t} shapley": phi[t] for t in marked}
            if hidden:
                note = "hidden: leave-one-out misses both twins, Shapley credits both"
            elif all(abs(loo[t]) < IGNORED and abs(phi[t]) < IGNORED for t in marked):
                note = "not hidden: neither twin moves the answer"
            elif all(abs(loo[t]) >= IGNORED for t in marked):
                note = "not hidden: the judge counts each twin on its own"
            else:
                note = "not hidden: the twins are not credited alike"
            return Verdict(name, None, numbers, note)
    raise ValueError(f"no planted case {name!r}; there are {CASES}")
