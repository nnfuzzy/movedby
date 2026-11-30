"""The floors under every attribution: the judge's own noise, and how much order alone moves it.

- The order floor: the same facts in other orders. On desk101's states Decisions moved by up
  to 0.34 that way (2026-11-25), as much as any deletion. A deletion also reorders (the items
  after it move up), so this is the floor a deletion effect has to clear. From k shuffles it
  is a lower bound.
- The noise line: the line the largest of n values crosses only 5 times in 100 by chance. It
  is sized for the estimate it is held against:
    - one difference of two answers (leave-one-out, a story left out): sqrt(2) times the
      answers' sd;
    - an exact Shapley value: a weighted mean over every coalition, so less (`exact_factor`);
    - a Shapley value from sampled orders: the answers' sd carried through the orders
      (`orders_factor`), and on top the spread between the two halves of the orders, which
      holds the error of having sampled the orders. The larger of the two counts: on few
      facts the halves share most of their coalitions, and their spread alone named a
      do-nothing fact in 17% of 400 noisy runs.
  An sd estimated from k repeats is uncertain itself, so the quantile is Student's t with
  k - 1 degrees of freedom, not the normal one. With three repeats that line is several times
  higher: a normal quantile there named a do-nothing fact in 14.5% of 400 noisy runs
  (2026-11-28). A noise sd you state (`noise_sd`, measured on many repeats elsewhere) is taken
  as known. One repeat measures no noise, and `noise_from` says so.

The line a value must clear is the largest of the stated line, the noise line and the order
floor; the leave-one-out column keeps the line for single differences (`loo_line`).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist, fmean, stdev

SQRT2 = math.sqrt(2)
type Halves = tuple[Mapping[str, float], Mapping[str, float]]


def within(t: float, df: int) -> float:
    """P(|T| <= t) for Student's t with `df` degrees of freedom: the finite series (A&S 26.7.3-4)."""
    theta = math.atan(t / math.sqrt(df))
    s, c = math.sin(theta), math.cos(theta)
    if df % 2:
        total = 0.0
        if df > 1:
            total = term = c
            for k in range(3, df - 1, 2):
                term *= (k - 1) / k * c * c
                total += term
        return 2 / math.pi * (theta + s * total)
    total = term = 1.0
    for k in range(2, df - 1, 2):
        term *= (k - 1) / k * c * c
        total += term
    return s * total


def t_quantile(p: float, df: int) -> float:
    """The `p` quantile of Student's t with `df` degrees of freedom, for 0.5 <= p < 1."""
    if df < 1:
        raise ValueError(f"Student's t needs at least one degree of freedom, not {df}")
    if not 0.5 <= p < 1:
        raise ValueError(f"t_quantile answers for 0.5 <= p < 1, not {p}")
    target, low, high = 2 * p - 1, 0.0, 1.0
    while within(high, df) < target:
        high *= 2
    for _ in range(80):
        mid = (low + high) / 2
        low, high = (mid, high) if within(mid, df) < target else (low, mid)
    return (low + high) / 2


def level(n: int, q: float = 0.95) -> float:
    """The quantile each of `n` values is held to, so the largest crosses the line `1 - q` of the time."""
    return (1 + q ** (1 / n)) / 2


def noise_line(sd: float, n: int, q: float = 0.95, *, df: int | None = None, factor: float = SQRT2) -> float:
    """The line the largest of `n` values crosses `1 - q` of the time, each with noise `factor * sd`.

    `df` is the degrees of freedom behind `sd` (repeats minus one); None takes `sd` as known.
    """
    if sd <= 0 or n < 1:
        return 0.0
    p = level(n, q)
    return factor * sd * (NormalDist().inv_cdf(p) if df is None else t_quantile(p, df))


def halves_se(halves: Halves | None) -> float | None:
    """The standard error of a value that is the mean of two halves, pooled over the facts."""
    if halves is None or not halves[0]:
        return None
    first, second = halves
    return math.sqrt(fmean((first[k] - second[k]) ** 2 for k in first) / 4)


@dataclass(frozen=True, slots=True)
class Floors:
    repeats: tuple[float, ...]
    shuffles: tuple[float, ...]
    n: int = 1
    noise_sd: float | None = None
    factor: float = SQRT2
    halves_se: float | None = None

    @property
    def full(self) -> float:
        return fmean(self.repeats)

    @property
    def repeat_spread(self) -> float:
        return max(self.repeats) - min(self.repeats) if len(self.repeats) > 1 else 0.0

    @property
    def repeat_sd(self) -> float:
        if self.noise_sd is not None:
            return self.noise_sd
        return stdev(self.repeats) if len(self.repeats) > 1 else 0.0

    @property
    def order_floor(self) -> float:
        return max((abs(s - self.full) for s in self.shuffles), default=0.0)

    def from_answers(self, factor: float) -> float:
        """The noise line from the answers' own sd: stated (known), or estimated from the repeats (t)."""
        if self.noise_sd is not None:
            return noise_line(self.noise_sd, self.n, factor=factor)
        if len(self.repeats) < 2:
            return 0.0
        return noise_line(stdev(self.repeats), self.n, df=len(self.repeats) - 1, factor=factor)

    @property
    def loo_noise_line(self) -> float:
        """The noise line for one difference of two answers: the leave-one-out column, the ends."""
        return self.from_answers(SQRT2)

    @property
    def halves_line(self) -> float:
        """The line from the spread between the two halves of the sampled orders, 0 without halves."""
        if not self.halves_se:
            return 0.0
        return self.halves_se * t_quantile(level(self.n), self.n)

    @property
    def noise_line(self) -> float:
        """The noise line for the estimator's values: the answers' noise, or the halves' spread if larger."""
        return max(self.from_answers(self.factor), self.halves_line)

    @property
    def noise_from(self) -> str:
        """What the noise line rests on."""
        k = len(self.repeats)
        answers = "a stated noise sd" if self.noise_sd is not None else f"{k} repeats" if k > 1 else None
        if self.halves_se is None:
            return answers or "not measured (1 repeat)"
        return f"{answers or 'no repeats'} and the two halves of the orders"

    def line(self, stated: float) -> float:
        return max(stated, self.noise_line, self.order_floor)

    def loo_line(self, stated: float) -> float:
        return max(stated, self.loo_noise_line, self.order_floor)


def floors(repeats: Sequence[float], shuffles: Sequence[float], n: int, noise_sd: float | None = None,
           *, factor: float = SQRT2, halves: Halves | None = None) -> Floors:
    """The floors from the full state's repeats and shuffles, for an explanation over `n` values."""
    return Floors(tuple(repeats), tuple(shuffles), n, noise_sd, factor, halves_se(halves))
