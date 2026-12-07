"""A case file: one JSON document that names the judge, the state, the facts, the target and the plan.

    {
      "judge": {"kind": "jev"} | {"kind": "kairos"} | {"kind": "decisions", "model": "gpt-6-luna"}
               | {"kind": "function", "ref": "package.module:function", "version": "1"},
      "state": {...},
      "list_facts": [{"path": ["headlines"], "prefix": "h"}],      every item of a list, deleted
      "facts": [{"id": "wrong_if", "path": ["idea", "wrong_if"], "replace": "not stated"}],
      "stories": [["h1", "h4"]],                                     groups to leave out at once
      "questions": {...},                                            TypeSafe's form
      "target": {"p": "against"} | {"choice": "hold", "option": "1d"} | {"expected": "overclaim"},
                plus "reference": 0.5 for the gap to it, or "outcome": 1 and "rule" for a loss,
      "estimator": "exact" | "loo" | "stories" | {"orders": {"pairs": 10, "seed": 1}}
                   | {"stories": [["h1", "h4"]]},
      "line": 0.05,                                                  required
      "monotone": true, "repeats": 5, "shuffles": 5, "noise_sd": null,
      "budget": {"usd": 1.0, "calls": null},
      "ledger": "case.ledger.jsonl"                                  next to the case file by default
    }

`load(path)` is `Ok(Spec)` or `Err(BadCase)` with every problem at once; it does not raise
on a malformed file. `spec_of(content, path)` is the same for content that is already read.

A case file is trusted input: a `function` judge names a Python module, and loading the
file imports it. Do not run a case file you would not run as a script.
"""

import importlib
import json
from dataclasses import dataclass
from pathlib import Path

from movedby.case import BadCase, Case, Delete, Fact, Replace, lookup, validate
from movedby.estimators import Estimator, Exact, LeaveOneOut, Orders, Stories
from movedby.judges import Decisions, Function, Judge, Kairos, TypeSafe
from movedby.result import Err, Ok, Result
from movedby.run import REPEATS, Budget
from movedby.target import Choice, Expected, Gap, Loss, P, Target


@dataclass(frozen=True)
class Spec:
    judge: Judge
    case: Case
    target: Target
    estimator: Estimator
    line: float
    monotone: bool
    repeats: int
    shuffles: int
    noise_sd: float | None
    budget: Budget
    ledger: Path


def is_number(x) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool)


def judge_of(raw, problems: list[str]) -> Judge | None:
    kind = raw.get("kind") if isinstance(raw, dict) else None
    match kind:
        case "jev":
            return TypeSafe(model=raw["model"]) if "model" in raw else TypeSafe()
        case "kairos":
            return Kairos(model=raw["model"]) if "model" in raw else Kairos()
        case "decisions":
            return Decisions(model=raw["model"]) if "model" in raw else Decisions()
        case "function":
            ref = str(raw.get("ref", ""))
            module, _, attr = ref.partition(":")
            try:  # importing runs the module: whatever it raises is a problem with the file, not a crash
                fn = getattr(importlib.import_module(module), attr)
            except Exception as e:
                problems.append(f"judge ref {ref!r} cannot be imported: {type(e).__name__}: {e}")
                return None
            version = raw.get("version")
            name = str(raw.get("name", attr))
            return Function(fn, name=name, version=None if version is None else str(version))
    problems.append(f"judge kind {kind!r} is not one of 'jev', 'kairos', 'decisions', 'function'")
    return None


def is_path(path) -> bool:
    """A list of steps, each a key (a string) or an index (a whole number)."""
    return isinstance(path, list) and all(
        isinstance(step, str) or (isinstance(step, int) and not isinstance(step, bool)) for step in path
    )


def entries(raw: dict, name: str, problems: list[str]) -> list:
    """The list under `name`; anything else there is a problem, and no entries."""
    given = raw.get(name)
    if given is None:
        return []
    if not isinstance(given, list):
        problems.append(f"{name} must be a list, not {type(given).__name__}")
        return []
    return given


def facts_of(raw: dict, state, problems: list[str]) -> tuple[Fact, ...]:
    facts = []
    for entry in entries(raw, "list_facts", problems):
        if not isinstance(entry, dict) or not is_path(entry.get("path")):
            problems.append(f"a list_facts entry needs a path (a list of keys and indices): {entry}")
            continue
        path = tuple(entry["path"])
        items, missing = lookup(state, path)
        if missing or not isinstance(items, list):
            problems.append(f"list_facts path {path} is not a list in the state")
            continue
        prefix = str(entry.get("prefix", ""))
        facts += [Fact(f"{prefix}{i}", (*path, i), Delete()) for i in range(len(items))]
    for entry in entries(raw, "facts", problems):
        if not isinstance(entry, dict) or "id" not in entry or not is_path(entry.get("path")):
            problems.append(f"a fact needs an id and a path (a list of keys and indices): {entry}")
            continue
        removal = Replace(entry["replace"]) if "replace" in entry else Delete()
        facts.append(Fact(str(entry["id"]), tuple(entry["path"]), removal))
    return tuple(facts)


def target_of(raw, problems: list[str]) -> Target | None:
    raw = raw if isinstance(raw, dict) else {}
    if "p" in raw:
        base: Target = P(str(raw["p"]))
    elif "choice" in raw and "option" in raw:
        base = Choice(str(raw["choice"]), str(raw["option"]))
    elif "expected" in raw:
        base = Expected(str(raw["expected"]))
    else:
        problems.append(f"target needs one of 'p', 'choice' with 'option', 'expected': {raw}")
        return None
    for name in ("reference", "outcome"):
        if name in raw and not is_number(raw[name]):
            problems.append(f"target {name} must be a number, not {raw[name]!r}")
            return None
    if "reference" in raw:
        return Gap(base, float(raw["reference"]))
    if "outcome" in raw:
        try:
            return Loss(base, float(raw["outcome"]), str(raw.get("rule", "brier")))
        except ValueError as e:
            problems.append(str(e))
            return None
    return base


def groups(raw, problems: list[str]) -> tuple[tuple[str, ...], ...]:
    if not isinstance(raw, list) or not all(isinstance(s, list) for s in raw):
        problems.append(f"stories must be a list of lists of fact ids, not {raw!r}")
        return ()
    return tuple(tuple(str(i) for i in s) for s in raw)


def estimator_of(raw, problems: list[str]) -> Estimator | None:
    try:
        match raw:
            case "exact":
                return Exact()
            case "loo":
                return LeaveOneOut()
            case "stories":
                return Stories()
            case {"exact": dict(opts)}:
                return Exact(**opts)
            case {"orders": dict(opts)}:
                return Orders(**opts)
            case {"stories": stories}:
                return Stories(groups(stories, problems))
    except (TypeError, ValueError) as e:  # an option the estimator does not have, or one it refuses
        problems.append(f"estimator {raw!r}: {e}")
        return None
    problems.append(f"estimator {raw!r} is not 'exact', 'loo', 'stories', or an orders / stories / exact "
                    "object")
    return None


def count(raw: dict, name: str, default: int, least: int, problems: list[str]) -> int:
    found = raw.get(name, default)
    if isinstance(found, bool) or not isinstance(found, int) or found < least:
        problems.append(f"{name} must be a whole number of at least {least}, not {found!r}")
        return default
    return found


def budget_of(raw, problems: list[str]) -> Budget:
    if raw is None:
        return Budget()
    if not isinstance(raw, dict):
        problems.append(f"budget must be an object with usd and calls, not {raw!r}")
        return Budget()
    usd, calls = raw.get("usd", 1.0), raw.get("calls")
    if usd is not None and not is_number(usd):
        problems.append(f"budget usd must be a number or null, not {usd!r}")
        usd = 1.0
    if calls is not None and (isinstance(calls, bool) or not isinstance(calls, int)):
        problems.append(f"budget calls must be a whole number or null, not {calls!r}")
        calls = None
    return Budget(usd, calls)


def load(path: Path) -> Result[Spec, BadCase]:
    path = Path(path)
    try:
        raw = json.loads(path.read_text())
    except (OSError, UnicodeError, json.JSONDecodeError) as e:  # unreadable, not text, not JSON
        return Err(BadCase((f"{path}: {e}",)))
    return spec_of(raw, path)


def spec_of(raw: object, path: Path) -> Result[Spec, BadCase]:
    """A case file's content as a spec. `path` is where the file is, or would be: its ledger lies next to it."""
    path = Path(path)
    if not isinstance(raw, dict):
        return Err(BadCase((f"{path}: a case file is one JSON object, not {type(raw).__name__}",)))
    problems: list[str] = []
    for name in ("state", "questions", "target", "estimator", "judge"):
        if name not in raw:
            problems.append(f"the case file has no {name!r}")
    state = raw.get("state", {})
    judge = judge_of(raw.get("judge"), problems)
    facts = facts_of(raw, state, problems)
    target = target_of(raw.get("target"), problems)
    estimator = estimator_of(raw.get("estimator"), problems)
    line = raw.get("line")
    if not is_number(line):
        problems.append(f"line must be a number (the line a fact must clear), not {line!r}")
    noise_sd = raw.get("noise_sd")
    if noise_sd is not None and not is_number(noise_sd):
        problems.append(f"noise_sd must be a number or null, not {noise_sd!r}")
    repeats = count(raw, "repeats", REPEATS, 1, problems)
    shuffles = count(raw, "shuffles", 5, 0, problems)
    budget = budget_of(raw.get("budget"), problems)
    stories = groups(raw["stories"], problems) if "stories" in raw else ()
    questions = raw.get("questions", {})
    if not isinstance(state, dict) or not isinstance(questions, dict):
        problems.append("state and questions must be JSON objects")
    else:
        match validate(Case(state, facts, questions, stories)):
            case Err(bad):
                problems += [p for p in bad.problems if p not in problems]
    if problems or judge is None or target is None or estimator is None or not isinstance(line, int | float):
        return Err(BadCase(tuple(problems)))
    ledger = path.parent / str(raw.get("ledger", f"{path.stem}.ledger.jsonl"))
    return Ok(Spec(judge, Case(state, facts, questions, stories), target, estimator, float(line),
                   bool(raw.get("monotone", False)), repeats, shuffles, noise_sd, budget, ledger))
