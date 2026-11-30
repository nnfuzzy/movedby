"""The answers every judge's parser hands back, one shape for every provider.

Jev's `noul` and Decisions' `predicate` are both a `NoulAnswer`; a `choice` is a
`ChoiceAnswer`, a `score` a `ScoreAnswer` (levels "0", "1", ... with their probabilities,
and the provider's own expected level). A refused question is a `Refusal`, never a number.
The parsers check ranges; these are plain values.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from movedby.result import Err, Ok, Result


@dataclass(frozen=True, slots=True)
class NoulAnswer:
    """The probability that the statement is true."""

    p: float


@dataclass(frozen=True, slots=True)
class ChoiceAnswer:
    probabilities: Mapping[str, float]
    choice: str | None = None
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class ScoreAnswer:
    probabilities: Mapping[str, float] = field(default_factory=dict)
    score: float | None = None
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class Refusal:
    reason: str = ""


type Answer = NoulAnswer | ChoiceAnswer | ScoreAnswer | Refusal
type Answers = Mapping[str, Answer]


def encode(answers: Answers) -> dict:
    """The answers as plain JSON, for the ledger."""
    out = {}
    for question, a in answers.items():
        match a:
            case NoulAnswer(p=p):
                out[question] = {"kind": "noul", "p": p}
            case ChoiceAnswer(probabilities=probs, choice=choice, confidence=conf):
                out[question] = {"kind": "choice", "probabilities": dict(probs), "choice": choice,
                                 "confidence": conf}
            case ScoreAnswer(probabilities=probs, score=score, confidence=conf):
                out[question] = {"kind": "score", "probabilities": dict(probs), "score": score,
                                 "confidence": conf}
            case Refusal(reason=reason):
                out[question] = {"kind": "refusal", "reason": reason}
    return out


def is_number(x: object) -> bool:
    """A finite number and no boolean; an integer too large for a float is none."""
    if isinstance(x, bool) or not isinstance(x, int | float):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def graded_ok(a: Mapping, pick: str) -> bool:
    """Whether a stored choice or score holds what its answer needs: numbers where numbers go."""
    probs, sure, own = a.get("probabilities"), a.get("confidence"), a.get(pick)
    if not isinstance(probs, Mapping) or not all(is_number(p) for p in probs.values()):
        return False
    if sure is not None and not is_number(sure):
        return False
    if pick == "choice":
        return own is None or isinstance(own, str)
    return own is None or is_number(own)


def decode(data: object) -> Result[Answers, str]:
    """`encode` undone: `Ok(answers)`, or `Err` naming the question it cannot read.

    A row can be damaged in its numbers as well as in its shape, and a target would raise
    on it much later: so every number is checked here.
    """
    if not isinstance(data, Mapping):
        return Err("the row holds no answers")
    out: dict[str, Answer] = {}
    for question, a in data.items():
        kind = a.get("kind") if isinstance(a, Mapping) else None
        probs = a.get("probabilities") if isinstance(a, Mapping) else None
        p = a.get("p") if isinstance(a, Mapping) else None
        match kind:
            case "noul" if isinstance(p, int | float) and is_number(p):
                out[question] = NoulAnswer(float(p))
            case "choice" if isinstance(probs, Mapping) and graded_ok(a, "choice"):
                out[question] = ChoiceAnswer(probs, a.get("choice"), a.get("confidence"))
            case "score" if isinstance(probs, Mapping) and graded_ok(a, "score"):
                out[question] = ScoreAnswer(probs, a.get("score"), a.get("confidence"))
            case "refusal":
                out[question] = Refusal(str(a.get("reason") or ""))
            case "noul" | "choice" | "score":
                return Err(f"answer to {question!r} is damaged: {str(a)[:120]}")
            case other:
                return Err(f"answer to {question!r} has an unknown kind {other!r}")
    return Ok(out)
