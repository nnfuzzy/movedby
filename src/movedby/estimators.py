"""Which coalitions to ask (a plan: pure data, known before the first call) and what they come to.

A coalition is a frozenset of fact ids; a game is `{coalition: value}`, the target of the
judge's answer to the state rendered with only those facts. Every plan asks both ends (no
fact, every fact) and each fact left out, so leave-one-out is always printed beside the
estimator's own numbers and a flat answer is told apart from a hidden one.

- `LeaveOneOut`: the probe. n + 2 calls. Hides twins and does not add up.
- `Exact`: Shapley values over every coalition, 2^n calls, refused above `most` facts.
- `Orders`: Shapley values from sampled orders of arrival, each walked forwards and
  backwards (a reversed order asks the complements), seeded; two halves for a spread
  when `pairs` is even.
- `Stories`: leave a declared group out at once (two reports of one event).
"""

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

import numpy as np

type Coalition = frozenset[str]
type Game = Mapping[Coalition, float]


@dataclass(frozen=True, slots=True)
class LeaveOneOut:
    pass


@dataclass(frozen=True, slots=True)
class Exact:
    most: int = 10

    def __post_init__(self):
        if self.most < 1:
            raise ValueError(f"Exact needs most >= 1, not {self.most}")


@dataclass(frozen=True, slots=True)
class Orders:
    pairs: int = 10
    seed: int = 20261111

    def __post_init__(self):
        if self.pairs < 1:
            raise ValueError(f"Orders needs pairs >= 1, not {self.pairs}")


@dataclass(frozen=True, slots=True)
class Stories:
    """Leave each story out at once. With no stories of its own it takes the case's (`Case.stories`)."""

    stories: tuple[tuple[str, ...], ...] = ()


type Estimator = LeaveOneOut | Exact | Orders | Stories


@dataclass(frozen=True, slots=True)
class Attribution:
    """The estimator's numbers, leave-one-out beside them, both ends, and the halves' spread."""

    values: dict[str, float]
    loo: dict[str, float]
    none: float
    full: float
    halves: tuple[dict[str, float], dict[str, float]] | None = None

    @property
    def gap(self) -> float:
        """How far the values miss the whole move: 0 for Shapley values, rarely for leave-one-out."""
        return self.full - self.none - sum(self.values.values())


def every(players: Sequence[str]) -> list[Coalition]:
    ps = sorted(players)
    return [frozenset(c) for k in range(len(ps) + 1) for c in combinations(ps, k)]


def orders(estimator: Orders, players: Sequence[str]) -> list[tuple[str, ...]]:
    """`pairs` seeded orders of arrival, each followed by its reverse."""
    rng = np.random.default_rng(estimator.seed)
    out: list[tuple[str, ...]] = []
    for _ in range(estimator.pairs):
        order = tuple(str(p) for p in rng.permutation(sorted(players)))
        out += [order, order[::-1]]
    return out


def prefixes(order: Sequence[str]) -> list[Coalition]:
    return [frozenset(order[:k]) for k in range(len(order) + 1)]


def groups(estimator: Stories, players: Sequence[str]) -> list[tuple[str, ...]]:
    """The declared stories, then every fact in none of them on its own."""
    inside = {p for story in estimator.stories for p in story}
    return [*estimator.stories, *((p,) for p in players if p not in inside)]


def plan(estimator: Estimator, players: Sequence[str]) -> tuple[Coalition, ...]:
    """Every coalition to ask, each once: both ends, each fact left out, then the estimator's own."""
    everyone = frozenset(players)
    asked = {frozenset(), everyone} | {everyone - {p} for p in players}
    match estimator:
        case LeaveOneOut():
            pass
        case Exact(most=most):
            if len(players) > most:
                raise ValueError(f"exact Shapley on {len(players)} facts is {2 ** len(players)} calls; "
                                 f"the limit is {most} facts, use Orders")
            asked |= set(every(players))
        case Orders():
            asked |= {s for order in orders(estimator, players) for s in prefixes(order)}
        case Stories():
            asked |= {everyone - set(g) for g in groups(estimator, players)}
    return tuple(sorted(asked, key=lambda s: (len(s), sorted(s))))


def shapley(players: Sequence[str], v: Game) -> dict[str, float]:
    """Exact Shapley values: each fact's marginal steps, weighted by the orders that start with them."""
    n = len(players)
    out = {}
    for p in players:
        rest = [q for q in players if q != p]
        total = 0.0
        for k in range(n):
            weight = math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)
            for before in combinations(rest, k):
                s = frozenset(before)
                total += weight * (v[s | {p}] - v[s])
        out[p] = total
    return out


def shapley_over(walks: Sequence[Sequence[str]], v: Game) -> dict[str, float]:
    """Shapley values as the mean credit over the given orders of arrival."""
    credit = dict.fromkeys(walks[0], 0.0)
    for order in walks:
        so_far: Coalition = frozenset()
        for p in order:
            credit[p] += v[so_far | {p}] - v[so_far]
            so_far = so_far | {p}
    return {p: c / len(walks) for p, c in credit.items()}


def leave_one_out(players: Sequence[str], v: Game) -> dict[str, float]:
    """The answer on every fact minus the answer without one."""
    everyone = frozenset(players)
    return {p: v[everyone] - v[everyone - {p}] for p in players}


def steps(player: str, players: Sequence[str], v: Game) -> dict[Coalition, float]:
    """Every marginal step of `player` the game can show: coalition -> v(with) - v(without)."""
    rest = [q for q in players if q != player]
    out = {}
    for s in every(rest):
        if s in v and s | {player} in v:
            out[s] = v[s | {player}] - v[s]
    return out


def exact_factor(n: int) -> float:
    """The sd of an exact Shapley value over `n` facts, in units of one answer's sd.

    Every coalition enters a fact's value once, weighted 1 / (n * C(n-1, k)): the variance is
    2 / n^2 times the sum over k of 1 / C(n-1, k). One fact gives sqrt(2), one difference.
    """
    return math.sqrt(2 * sum(1 / math.comb(n - 1, k) for k in range(n))) / n


def orders_factor(walks: Sequence[Sequence[str]]) -> float:
    """The sd of a value averaged over `walks`, in units of one answer's sd: the noisiest fact's.

    A value is a sum of answers with known weights: each walk adds 1/m at the coalition a fact
    joins and takes 1/m at the one before it. Coalitions met in several walks add up, so this
    holds however much the walks share (on few facts they share nearly everything).
    """
    m, worst = len(walks), 0.0
    for p in walks[0]:
        weight: dict[Coalition, float] = defaultdict(float)
        for order in walks:
            before = frozenset(order[: order.index(p)])
            weight[before | {p}] += 1 / m
            weight[before] -= 1 / m
        worst = max(worst, math.sqrt(sum(w * w for w in weight.values())))
    return worst


def noise_factor(estimator: Estimator, players: Sequence[str]) -> float:
    """How noisy one value of `estimator` is, in units of one answer's sd."""
    match estimator:
        case Exact():
            return exact_factor(len(players))
        case Orders():
            return orders_factor(orders(estimator, players))
    return math.sqrt(2)  # leave-one-out, a story left out: one difference of two answers


def attribute(estimator: Estimator, players: Sequence[str], v: Game) -> Attribution:
    """What the answers come to under `estimator`. `v` must hold every coalition of its plan."""
    none, full = v[frozenset()], v[frozenset(players)]
    loo = leave_one_out(players, v)
    match estimator:
        case LeaveOneOut():
            return Attribution(loo, loo, none, full)
        case Exact():
            return Attribution(shapley(players, v), loo, none, full)
        case Orders():
            walks = orders(estimator, players)
            halves = None
            if estimator.pairs >= 2 and estimator.pairs % 2 == 0:  # equal halves, or none at all
                half = len(walks) // 2
                halves = (shapley_over(walks[:half], v), shapley_over(walks[half:], v))
            return Attribution(shapley_over(walks, v), loo, none, full, halves)
        case Stories():
            everyone = frozenset(players)
            values = {"+".join(g): full - v[everyone - set(g)] for g in groups(estimator, players)}
            return Attribution(values, loo, none, full)
