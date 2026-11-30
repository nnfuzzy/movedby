"""Games whose answers are known: the value of every coalition, as a judge would give it."""

from itertools import combinations


def every(players):
    """Every coalition of `players`, from none to all."""
    ps = sorted(players)
    return [frozenset(c) for k in range(len(ps) + 1) for c in combinations(ps, k)]


def table(players, value):
    """The game as a table: coalition -> value(coalition)."""
    return {s: value(s) for s in every(players)}


def additive(weights, base=0.0):
    """Each fact adds its own weight, nothing interacts."""
    return table(weights, lambda s: base + sum(weights[p] for p in s))


def twin(players, a, b, low=0.1, high=0.9):
    """Either of two facts is enough (the planted twin): an OR."""
    return table(players, lambda s: high if a in s or b in s else low)


def synergy(players, a, b):
    """Only both facts together move it: an AND."""
    return table(players, lambda s: 1.0 if a in s and b in s else 0.0)


def majority(players, k):
    """Any `k` facts are enough."""
    return table(players, lambda s: 1.0 if len(s) >= k else 0.0)
