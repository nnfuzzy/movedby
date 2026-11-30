"""Targets: the one number an explanation is about, read from a judge's answers.

- `P(q)`: the probability of yes on a yes/no question.
- `Choice(q, option)`: the probability of one option.
- `Expected(q)`: the mean level of a score, from its probabilities (else the provider's score).
- `Gap(target, reference)`: the distance to a reference, such as the crowd's price. A fact
  with a positive attribution pulls the judge away from the reference; explaining the gap
  is not explaining the level (betlab101, DECISIONS.md 2026-11-13).
- `Loss(target, outcome, rule)`: Brier or log loss once the outcome is known. A positive
  attribution means the fact made the answer worse.
- `Policy(fn, name)`: any number computed from several answers (a verdict's margin, or 0/1
  for "veto", which makes the attribution how often a fact tips it).

`value(target, answers)` is `Ok(number)` or `Err(reason)`: a missing, refused or
mismatched answer is never turned into a number.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from movedby.answers import Answer, Answers, ChoiceAnswer, NoulAnswer, Refusal, ScoreAnswer
from movedby.result import Err, Ok, Result

RULES = ("brier", "log")
EPS = 1e-6  # log loss clips the probability so a sure wrong answer stays finite


@dataclass(frozen=True, slots=True)
class P:
    question: str


@dataclass(frozen=True, slots=True)
class Choice:
    question: str
    option: str


@dataclass(frozen=True, slots=True)
class Expected:
    question: str


@dataclass(frozen=True, slots=True)
class Gap:
    target: "Target"
    reference: float


@dataclass(frozen=True, slots=True)
class Loss:
    target: "Target"
    outcome: float
    rule: str = "brier"

    def __post_init__(self):
        if self.rule not in RULES:
            raise ValueError(f"loss rule {self.rule!r} is not one of {RULES}")


@dataclass(frozen=True, slots=True)
class Policy:
    fn: Callable[[Answers], float]
    name: str = "policy"


type Target = P | Choice | Expected | Gap | Loss | Policy

KIND = {NoulAnswer: "a yes/no answer", ChoiceAnswer: "a choice", ScoreAnswer: "a score"}


def answer(answers: Answers, question: str) -> Result[Answer, str]:
    if question not in answers:
        return Err(f"no answer to {question!r}")
    match answers[question]:
        case Refusal(reason=reason):
            return Err(f"{question!r} was refused" + (f": {reason}" if reason else ""))
        case found:
            return Ok(found)


def mismatch(question: str, found: Answer, wanted: str) -> Err[str]:
    return Err(f"{question!r} is {KIND[type(found)]}, not {wanted}")


def expected(question: str, found: ScoreAnswer) -> Result[float, str]:
    if found.probabilities:
        try:
            return Ok(sum(int(level) * p for level, p in found.probabilities.items()))
        except ValueError:
            return Err(f"{question!r}: a level label is not a number: {sorted(found.probabilities)}")
    if found.score is not None:
        try:
            return Ok(float(found.score))
        except (TypeError, ValueError):
            return Err(f"{question!r}: the score {found.score!r} is not a number")
    return Err(f"{question!r}: the score came with no level and no probabilities")


def loss(x: float, outcome: float, rule: str) -> float:
    if rule == "brier":
        return (x - outcome) ** 2
    x = min(max(x, EPS), 1 - EPS)
    return -(outcome * math.log(x) + (1 - outcome) * math.log(1 - x))


def named(target: Target) -> str:
    """A plain name for reports and charts."""
    match target:
        case P(question=q):
            return f"p({q})"
        case Choice(question=q, option=o):
            return f"p({q} = {o})"
        case Expected(question=q):
            return f"expected {q}"
        case Gap(target=inner, reference=ref):
            return f"|{named(inner)} - {ref:.2f}|"
        case Loss(target=inner, outcome=y, rule=rule):
            return f"{rule} loss of {named(inner)} against {y:g}"
        case Policy(name=name):
            return name
    return repr(target)


def value(target: Target, answers: Answers) -> Result[float, str]:
    """The number `target` reads from `answers`, or why there is none. NaN and infinity are no numbers."""
    match raw(target, answers):
        case Ok(x) if not math.isfinite(x):
            return Err(f"{named(target)} is not a finite number: {x}")
        case result:
            return result


def raw(target: Target, answers: Answers) -> Result[float, str]:
    match target:
        case P(question=q):
            match answer(answers, q):
                case Ok(NoulAnswer(p=p)):
                    return Ok(float(p))
                case Ok(found):
                    return mismatch(q, found, "a yes/no question")
                case Err() as failed:
                    return failed
        case Choice(question=q, option=option):
            match answer(answers, q):
                case Ok(ChoiceAnswer(probabilities=probs)):
                    if option not in probs:
                        return Err(f"{q!r} has no option {option!r}; it has {sorted(probs)}")
                    return Ok(float(probs[option]))
                case Ok(found):
                    return mismatch(q, found, "a choice")
                case Err() as failed:
                    return failed
        case Expected(question=q):
            match answer(answers, q):
                case Ok(ScoreAnswer() as found):
                    return expected(q, found)
                case Ok(found):
                    return mismatch(q, found, "a score")
                case Err() as failed:
                    return failed
        case Gap(target=inner, reference=ref):
            match value(inner, answers):
                case Ok(x):
                    return Ok(abs(x - ref))
                case Err() as failed:
                    return failed
        case Loss(target=inner, outcome=y, rule=rule):
            match value(inner, answers):
                case Ok(x):
                    return Ok(loss(x, y, rule))
                case Err() as failed:
                    return failed
        case Policy(fn=fn, name=name):
            try:  # the user's own function: whatever it raises is a reason, not a crash after paying
                return Ok(float(fn(answers)))
            except Exception as e:
                return Err(f"{name} raised {type(e).__name__}: {e}")
