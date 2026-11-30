"""The reading: which facts clear the line, in which direction, and one word for the whole.

- carries: the answer falls without the fact (its value is at or above the line);
- holds back: the answer rises without it (at or below minus the line). Named apart, never by
  the size of the effect alone: the desk101 probe's first printout called nine headlines that
  hold Decisions back "carries it".
- unsettled: a named fact whose two halves of the sampled orders lie further apart than the
  line, or on opposite sides of zero. More orders would settle it.
- violations, for a question declared monotone ("at least one headline ..."): a deletion that
  raises the answer past the line contradicts the question's own wording. A violation, not an
  error: a judge may read headlines in context.
- hidden from leave-one-out: facts the estimator credits past the line and leave-one-out does
  not (two headlines that each suffice hide each other from it).

The values are held to `line`; the leave-one-out column and the move between the two ends are
single differences of two answers and are held to `loo_line` (see `movedby.floor`).

The word: moved (a fact clears the line), saturated (both ends at the same edge of the
scale), flat (the ends lie closer than the stated or the noise line), below the order floor
(the whole move from no fact to every fact is no larger than what reordering the same facts
does: desk101 idea 9 on Decisions, 2026-11-26), hidden (the move clears every floor, and no
single fact does).
"""

import math
from dataclasses import dataclass

from movedby.estimators import Attribution
from movedby.floor import Floors

EDGE = 0.05  # saturated: both ends within this share of the scale from the same edge
TIE = 1e-9  # a value this close under a line, relative to it, reaches it: 0.35 - 0.30 is 0.04999999999999999
type Named = tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True)
class Reading:
    line: float
    carries: Named
    holds_back: Named
    violations: Named
    hidden_from_loo: tuple[str, ...]
    word: str
    loo_line: float = 0.0
    unsettled: tuple[str, ...] = ()


def saturated(none: float, full: float, scale: tuple[float, float] | None) -> bool:
    if scale is None:
        return False
    low, high = scale
    edge = EDGE * (high - low)
    return (none <= low + edge and full <= low + edge) or (none >= high - edge and full >= high - edge)


def reaches(x: float, line: float) -> bool:
    """Whether x is at or past the line in size, a float rounding apart at most.

    The allowance is relative to the line, so a small line is not undercut by it, and a
    value of exactly zero reaches nothing: there is no effect to name.
    """
    size = abs(x)
    return size > 0 and (size >= line or math.isclose(size, line, rel_tol=TIE, abs_tol=0.0))


def apart(attribution: Attribution, key: str, line: float) -> bool:
    """Whether the two halves disagree about `key`: opposite sides of zero, or further apart than the line."""
    if attribution.halves is None:
        return False
    first, second = attribution.halves[0][key], attribution.halves[1][key]
    distance = abs(first - second)
    return first * second < 0 or (distance > 0 and distance >= line)  # halves that agree are settled


def read(attribution: Attribution, floors: Floors, stated: float, *, monotone: bool = False,
         scale: tuple[float, float] | None = None) -> Reading:
    line, loo_line = floors.line(stated), floors.loo_line(stated)
    values, loo = attribution.values, attribution.loo
    carries: Named = tuple(sorted(((k, v) for k, v in values.items() if v > 0 and reaches(v, line)),
                                  key=lambda kv: -kv[1]))
    holds: Named = tuple(sorted(((k, v) for k, v in values.items() if v < 0 and reaches(v, line)),
                                key=lambda kv: kv[1]))
    violations: Named = ()
    if monotone:
        violations = tuple(sorted(((k, v) for k, v in loo.items() if v < 0 and reaches(v, loo_line)),
                                  key=lambda kv: kv[1]))
    hidden: tuple[str, ...] = ()
    if values.keys() == loo.keys() and values != loo:
        hidden = tuple(k for k, v in values.items() if reaches(v, line) and not reaches(loo[k], loo_line))
    unsettled = tuple(k for k, _ in carries + holds if apart(attribution, k, line))
    move = abs(attribution.full - attribution.none)
    if carries or holds:
        word = "moved"
    elif saturated(attribution.none, attribution.full, scale):
        word = "saturated"
    elif move < max(stated, floors.loo_noise_line):
        word = "flat"
    elif move <= floors.order_floor:
        word = "below the order floor"
    else:
        word = "hidden"
    return Reading(line, carries, holds, violations, hidden, word, loo_line, unsettled)
