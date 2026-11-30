"""The one renderer: the state with only the kept facts, and the cache key of a request.

Every state a judge reads is built here, so a removal means the same thing in every plan,
and a rebuilt request is byte for byte the request that was paid for. The key is the
SHA-256 of the canonical JSON of the request body (sorted keys, no whitespace), so a
changed text under the same subset is a new request, and `""` and `null` stay apart.
"""

import copy
import hashlib
import json
import random
from collections import defaultdict
from collections.abc import Mapping

from movedby.case import Case, Delete, Replace


def render(case: Case, keep: frozenset[str], shuffle: int | None = None) -> dict:
    """The case's state with every fact outside `keep` removed by its rule.

    `shuffle` (a seed) puts every list that holds facts into another order after the
    removals: the order floor. Without it, the lists keep the case's own order.
    """
    unknown = keep - set(case.players)
    if unknown:
        raise ValueError(f"keep names facts the case does not have: {sorted(unknown)!r}")
    state = copy.deepcopy(dict(case.state))
    # Every list that holds a fact, found before anything is taken out: a removal shifts the
    # items after it, and a path that runs through a shifted list would reach another item.
    parents = {path: walk(state, path) for path in lists_with_facts(case)}
    removed = [f for f in case.facts if f.id not in keep]
    for fact in removed:
        if isinstance(fact.removal, Replace):
            parent = walk(state, fact.path[:-1])
            parent[fact.path[-1]] = copy.deepcopy(fact.removal.value)
    by_list: dict[tuple, list[int]] = defaultdict(list)
    for fact in removed:
        if isinstance(fact.removal, Delete):
            index = fact.path[-1]
            if not isinstance(index, int):
                raise ValueError(f"fact {fact.id!r}: Delete takes out a list item; {index!r} is no index")
            by_list[fact.path[:-1]].append(index)
    for parent_path, indices in by_list.items():
        items = parents[parent_path]
        for i in sorted(indices, reverse=True):
            del items[i]
    if shuffle is not None:
        rng = random.Random(shuffle)
        for parent_path in sorted(parents, key=repr):
            rng.shuffle(parents[parent_path])
    return state


def lists_with_facts(case: Case) -> set[tuple]:
    """The paths of the lists that hold a fact as an item, whether it is deleted or replaced."""
    return {
        f.path[:-1]
        for f in case.facts
        if f.path and isinstance(f.path[-1], int) and not isinstance(f.path[-1], bool)
    }


def walk(state, path):
    node = state
    for step in path:
        node = node[step]
    return node


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def key(request: Mapping, repeat: int = 0) -> str:
    """The cache key of a request; `repeat` > 0 asks the same request again on purpose."""
    body = {"request": request} if repeat == 0 else {"request": request, "repeat": repeat}
    return hashlib.sha256(canonical(body).encode()).hexdigest()
