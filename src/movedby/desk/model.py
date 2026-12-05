"""What the desk shows, as plain values: no Qt, no matplotlib, and no call to a judge.

`read` is `explain(..., pay=False)`: the quote while answers are missing, the explanation
once the ledger has them all. Nothing here sends a request or writes the ledger. Every
number comes from the report (`movedby.report.as_json`); what this module adds is which
rows of a shared ledger belong to the plan, and the words of a table cell.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from movedby.answers import decode
from movedby.casefile import Spec
from movedby.ledger import load
from movedby.report import as_json, problem_text, quote_text
from movedby.result import Err, Ok
from movedby.run import Explanation, Quote, asks, explain, gate, prepare, sense
from movedby.target import Choice, Target, named, value

FACT_COLUMNS = ("fact", "value", "leave-one-out", "halves", "the reading", "what it says")
LEDGER_COLUMNS = ("asked at", "served", "facts kept", "order", "repeat", "answer", "ms", "error")
LISTED = 3  # facts a ledger row names before it counts them


@dataclass(frozen=True, slots=True)
class View:
    """One target of one case, read from its ledger."""

    spec: Spec
    target: Target
    title: str  # the target in plain words
    bill: str  # the quote in one sentence
    left: int  # calls that have no answer yet
    rows: tuple[Mapping, ...]  # the plan's rows in the ledger, newest last
    of: int  # rows in the whole file
    explanation: Explanation | None = None
    report: dict | None = None  # `as_json`: every number the window shows
    problem: str | None = None  # why there is nothing to read
    quote: Quote | None = None  # what is left to ask, when something is
    refusal: str | None = None  # why the budget does not allow that quote


def options(spec: Spec, targets: Sequence[Target] | None = None) -> tuple[Target, ...]:
    """The targets to switch between: the ones named, or each option of a bare choice, or the target itself."""
    if targets:
        return tuple(targets)
    match spec.target:
        case Choice(question=q, option=mine):
            asked = spec.case.questions.get(q)
            found = asked.get("criteria") if isinstance(asked, Mapping) else None
            if isinstance(found, Mapping) and mine in found:
                return tuple(Choice(q, str(option)) for option in found)
    return (spec.target,)


def plan_keys(spec: Spec) -> frozenset[str]:
    """The keys of every request the plan makes: what tells the plan's rows from a shared ledger's others."""
    match sense(spec.case, spec.estimator, spec.repeats, spec.shuffles):
        case Ok(estimator):
            prepared = prepare(spec.judge, spec.case, asks(spec.case, estimator, spec.repeats, spec.shuffles))
            return frozenset(k for _, _, k in prepared)
    return frozenset()


def rows_of(spec: Spec, keys: frozenset[str]) -> tuple[tuple[Mapping, ...], int]:
    """The ledger's rows with one of `keys`, in the file's order, and how many rows the file has."""
    match load(spec.ledger):
        case Ok(rows):
            return tuple(r for r in rows if r["key"] in keys), len(rows)
    return (), 0


def plan_rows(spec: Spec) -> tuple[tuple[Mapping, ...], int]:
    """The ledger's rows that answer this plan, in the file's order, and how many rows the file has."""
    return rows_of(spec, plan_keys(spec))


def read(spec: Spec, target: Target | None = None, retry_failed: bool = False) -> View:
    """The case as its ledger has it, for one target. Calls nothing and writes nothing.

    With `retry_failed` the quote counts the calls that failed before as calls to ask again.
    """
    target = spec.target if target is None else target
    result = explain(spec.judge, spec.case, target, spec.estimator, ledger=spec.ledger, line=spec.line,
                     budget=spec.budget, pay=False, repeats=spec.repeats, shuffles=spec.shuffles,
                     monotone=spec.monotone, noise_sd=spec.noise_sd, retry_failed=retry_failed)
    title = named(target)
    match result:
        case Ok(Quote() as q):
            rows, of = plan_rows(spec)
            refusal = None
            match gate(q, spec.budget, spec.judge):
                case Err(over):
                    refusal = problem_text(over)
            return View(spec, target, title, quote_text(q), q.calls, rows, of, quote=q, refusal=refusal)
        case Ok(Explanation() as ex):
            rows, of = plan_rows(spec)
            return View(spec, target, title, quote_text(ex.quote), 0, rows, of, ex, as_json(ex, spec.case))
        case Err(problem):
            rows, of = plan_rows(spec)
            return View(spec, target, title, "", 0, rows, of, problem=problem_text(problem))
    raise AssertionError(result)  # a Result is one of the two


def landed(spec: Spec, target: Target, rows: Sequence[Mapping]) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """The floors so far: the answers to the full state as sent, and its answers in other orders.

    These are the dots a run shows while it is going. The floors themselves, and the line,
    are the library's, once every answer is in.
    """
    everyone = set(spec.case.players)
    repeats: list[float] = []
    orders: list[float] = []
    for row in rows:
        if row.get("error") is not None or set(row.get("coalition", ())) != everyone:
            continue
        match decode(row.get("answers")):
            case Ok(answers):
                match value(target, answers):
                    case Ok(x):
                        (repeats if row.get("shuffle") is None else orders).append(x)
    return tuple(repeats), tuple(orders)


def days(rows: Sequence[Mapping]) -> str:
    """The day the answers were given, or the first and the last."""
    found = sorted({str(r["at"])[:10] for r in rows if r.get("error") is None and r.get("at")})
    if not found:
        return "not yet"
    return found[0] if len(found) == 1 else f"{found[0]} to {found[-1]}"


def head(view: View) -> tuple[tuple[str, str], ...]:
    """Who was asked what, and when: label and value, top to bottom."""
    report, answered = view.report, [r for r in view.rows if r.get("error") is None]
    served = report["models"] if report else sorted({str(r["model"]) for r in answered if r.get("model")})
    out = [("question", view.title), ("judge", view.spec.judge.name), ("served", ", ".join(served) or "not yet"),
           ("answered", days(view.rows))]
    if report:
        ends = report["ends"]
        out += [("estimator", report["estimator"]), ("reading", report["reading"]["word"]),
                ("from no fact to every fact", f"{ends['none']:.2f} → {ends['full']:.2f}")]
    return tuple(out)


def signed(x: float | None) -> str:
    return "" if x is None else f"{x:+.3f}"


def facts(view: View) -> tuple[tuple[str, ...], ...]:
    """The report's table: the facts by the size of their value, then the stories."""
    report = view.report
    if report is None:
        return ()
    told = report["facts"]
    rows = []
    for name in sorted(told, key=lambda k: -abs(told[k]["value"] or 0.0)):
        fact = told[name]
        halves = "" if fact["halves"] is None else " / ".join(f"{x:+.2f}" for x in fact["halves"])
        rows.append((name, signed(fact["value"]), signed(fact["loo"]), halves, fact["mark"], fact["says"]))
    rows += [(name, signed(x), "", "", "story", "") for name, x in report["stories"].items()]
    return tuple(rows)


def named_facts(view: View) -> frozenset[str]:
    """The facts and stories the reading names: the only rows a window may draw in the accent."""
    if view.report is None:
        return frozenset()
    reading = view.report["reading"]
    return frozenset(reading["carries"]) | frozenset(reading["holds_back"])


def kept(coalition: Sequence[str], players: Sequence[str]) -> str:
    """Which facts a request kept, said the short way round."""
    inside = [p for p in players if p in set(coalition)]
    outside = [p for p in players if p not in set(coalition)]
    if not outside:
        return "every fact"
    if not inside:
        return "no fact"
    few, word = (outside, "all but") if len(outside) <= len(inside) else (inside, "only")
    listed = ", ".join(few[:LISTED])
    return f"{word} {listed}" + (f" and {len(few) - LISTED} more" if len(few) > LISTED else "")


def answer(target: Target, row: Mapping) -> str:
    """The row's answer for the target, as the library reads it; nothing for a failed or unreadable row."""
    if row.get("error") is not None:
        return ""
    match decode(row.get("answers")):
        case Ok(answers):
            match value(target, answers):
                case Ok(x):
                    return f"{x:.3f}"
    return ""


def ledger_row(spec: Spec, target: Target, row: Mapping) -> tuple[str, ...]:
    """One ledger row as the words of its table cells."""
    return (str(row.get("at", "")), str(row.get("model") or ""), kept(row.get("coalition", ()), spec.case.players),
            "as sent" if row.get("shuffle") is None else f"order {row['shuffle']}", str(row.get("repeat", 0)),
            answer(target, row), str(row.get("ms", "")), str(row.get("error") or ""))


def ledger(view: View) -> tuple[tuple[str, ...], ...]:
    """The plan's rows as the ledger has them, newest last."""
    return tuple(ledger_row(view.spec, view.target, r) for r in view.rows)
