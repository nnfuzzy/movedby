"""A case: the state a judge reads, the facts that may be taken out of it, and the questions.

A fact is a path into the state plus a removal rule. `Delete` takes a list item out and
nothing slides into its place; `Replace` puts a declared neutral value where the fact was
(desk101 already writes "not stated" for a missing `wrong_if`). The rule is part of the
explanation: a deleted headline and a neutral one in its place give different numbers.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from movedby.result import Err, Ok, Result

type Path = tuple[str | int, ...]


@dataclass(frozen=True, slots=True)
class Delete:
    """Take the list item out; the items after it move up one place."""


@dataclass(frozen=True, slots=True)
class Replace:
    """Put `value` where the fact was."""

    value: object


@dataclass(frozen=True, slots=True)
class Fact:
    id: str
    path: Path
    removal: Delete | Replace = Delete()


@dataclass(frozen=True, slots=True)
class Case:
    state: Mapping
    facts: tuple[Fact, ...]
    questions: Mapping
    stories: tuple[tuple[str, ...], ...] = ()

    @property
    def players(self) -> tuple[str, ...]:
        return tuple(f.id for f in self.facts)


@dataclass(frozen=True, slots=True)
class BadCase:
    problems: tuple[str, ...]


def lookup(state, path: Path):
    """The value at `path`, or `None` with the reason it is not there."""
    node = state
    for step in path:
        in_map = isinstance(node, Mapping) and isinstance(step, str) and step in node
        in_list = isinstance(node, list) and isinstance(step, int) and 0 <= step < len(node)
        if in_map or in_list:
            node = node[step]
        else:
            return None, f"{step!r} is not in the state"
    return node, None


def problems_of(fact: Fact, state) -> list[str]:
    if not fact.path:  # the whole state is no fact: there is nothing left to hold it in
        return [f"fact {fact.id!r} has no path: a fact is a part of the state, not all of it"]
    _, missing = lookup(state, fact.path)
    if missing:
        return [f"fact {fact.id!r} at {fact.path}: {missing}"]
    if isinstance(fact.removal, Delete):
        parent, _ = lookup(state, fact.path[:-1])
        if not (isinstance(parent, list) and isinstance(fact.path[-1], int)):
            return [f"fact {fact.id!r} at {fact.path}: Delete is for list items; use Replace for a field"]
    return []


def validate(case: Case) -> Result[Case, BadCase]:
    """The case unchanged, or every problem with it at once."""
    problems: list[str] = []
    if not case.facts:
        problems.append("no facts to remove")
    ids = Counter(f.id for f in case.facts)
    problems += [f"two facts are called {i!r}" for i, n in ids.items() if n > 1]
    paths = Counter(f.path for f in case.facts)
    problems += [f"two facts share the path {p}" for p, n in paths.items() if n > 1]
    for fact in case.facts:
        problems += problems_of(fact, case.state)
    problems += [
        f"fact {inner.id!r} lies inside fact {outer.id!r}"
        for outer in case.facts
        for inner in case.facts
        if len(outer.path) < len(inner.path) and inner.path[: len(outer.path)] == outer.path
    ]
    if not case.questions:
        problems.append("no questions")
    problems += story_problems(case.stories, set(ids))
    return Err(BadCase(tuple(problems))) if problems else Ok(case)


def story_problems(stories: tuple[tuple[str, ...], ...], ids: set[str]) -> list[str]:
    """What is wrong with `stories` over the facts `ids`.

    A name that is no fact, a fact in two stories, and a label two rows would share: a story
    is reported under its facts joined by "+", a fact outside every story under its own name,
    and two rows with one label would leave one of them unreported.
    """
    seen: Counter[str] = Counter(i for story in stories for i in story)
    problems = [f"story names {i!r}, which is no fact" for i in seen if i not in ids]
    problems += [f"fact {i!r} is in two stories" for i, n in seen.items() if n > 1 and i in ids]
    labels = Counter(["+".join(story) for story in stories] + [i for i in ids if i not in seen])
    return problems + [
        f"the label {label!r} would stand for two rows (a story and a fact, or two stories): rename a fact"
        for label, n in labels.items()
        if n > 1
    ]
