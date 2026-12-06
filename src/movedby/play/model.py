"""One state and one question, put to several judges side by side.

    compare(judges, case, target, ledger=path)                           the quotes; asks nothing
    compare(judges, case, target, ledger=path, pay=True)                 one call a judge: its answer
    compare(judges, case, target, ledger=path, floors=True, pay=True)    the same request again, and in other orders

Every call here is one that the library's plans make too, with the same ledger key: the
state with every fact, its repeats, and its other orders. So an answer paid for here is
not paid for again by `explain`, and a ledger `explain` has filled answers this for nothing.

A row names no fact. What moved an answer is `explain`'s work, under its floors.

One judge's trouble is that judge's row: a question it cannot take, a missing key, a
budget that does not allow its quote. The other judges are still asked. Each judge is
held to the budget on its own.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from movedby.answers import decode
from movedby.case import Case, validate
from movedby.estimators import LeaveOneOut
from movedby.floor import Floors
from movedby.judges import Judge
from movedby.ledger import answered, failed, load, todo
from movedby.report import problem_text, quote_text
from movedby.result import Err, Ok
from movedby.run import (
    REPEATS,
    Ask,
    Budget,
    Incomplete,
    LedgerTrouble,
    Quote,
    Unreadable,
    asks,
    cost,
    gate,
    prepare,
    quote,
    spend,
)
from movedby.target import Target, named, value

NOTHING = Quote(calls=0, cached=0, skipped_failed=0, upper_usd=None)


@dataclass(frozen=True, slots=True)
class Row:
    """One judge on the case: what it would cost, what it answered, how far its answer wanders."""

    judge: str
    quote: Quote = NOTHING  # what is still to ask for this row
    served: tuple[str, ...] = ()  # the model ids that answered
    answer: float | None = None  # the target with every fact, as the case orders them
    repeats: tuple[float, ...] = ()  # the same request, the first answer included
    orders: tuple[float, ...] = ()  # the same facts in other orders
    refusal: str | None = None  # the limit of this judge that the question breaks; nothing was asked
    problem: str | None = None  # what went wrong for this judge
    input_tokens: int = 0
    cost_usd: float | None = None  # of the answers shown; None where it cannot be known

    @property
    def spread(self) -> float | None:
        """How far the same request's answers lie apart; None with fewer than two."""
        return max(self.repeats) - min(self.repeats) if len(self.repeats) > 1 else None

    @property
    def order_floor(self) -> float | None:
        """The largest move that order alone makes; None while no other order has been answered."""
        if not self.repeats or not self.orders:
            return None
        return Floors(self.repeats, self.orders).order_floor


# --- what a judge can take ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Limits:
    """What one request may hold, as the vendor's pages said on 2026-12-06. None: no limit is stated."""

    questions: int | None
    options: tuple[int, int] | None  # of a choice
    levels: tuple[int, int] | None  # of a score


LIMITS = {
    "jev": Limits(questions=None, options=(1, 255), levels=(1, 10)),  # docs.typesafe.ai, the primitives
    "kairos": Limits(questions=8, options=(2, 26), levels=(2, 10)),  # minara.cloud/docs/system-one, Kairos V4
    "decisions": Limits(questions=400, options=None, levels=(2, 10)),  # OpenAI's Decisions guide
}
TITLES = {"jev": "Jev", "kairos": "Kairos", "decisions": "Decisions"}


def cannot(judge: Judge, questions: Mapping) -> str | None:
    """The stated limit of `judge` that `questions` break, in words; None when there is none.

    Counts only. A request that is too long in tokens cannot be seen from here and comes back
    as the provider's own refusal.
    """
    limits = LIMITS.get(judge.name)
    if limits is None:
        return None
    who = TITLES[judge.name]
    if limits.questions is not None and len(questions) > limits.questions:
        return f"{who} takes at most {limits.questions} questions in one request; this case asks {len(questions)}"
    for name, q in questions.items():
        criteria = q.get("criteria") if isinstance(q, Mapping) else None
        match q.get("type") if isinstance(q, Mapping) else None:
            case "choice" if limits.options is not None and isinstance(criteria, Mapping):
                low, high = limits.options
                if not low <= len(criteria) <= high:
                    return f"{who} takes {low} to {high} options in a choice; `{name}` has {len(criteria)}"
            case "score" if limits.levels is not None and isinstance(criteria, Sequence):
                low, high = limits.levels
                if not low <= len(criteria) <= high:
                    return f"{who} takes {low} to {high} levels in a score; `{name}` has {len(criteria)}"
    return None


# --- asking -----------------------------------------------------------------------------------------


def full_asks(case: Case, floors: bool, repeats: int, shuffles: int) -> tuple[Ask, ...]:
    """The calls on the state with every fact: the one as the case orders it, or that with its repeats and orders."""
    everyone = frozenset(case.players)
    if not floors:
        return (Ask(everyone),)
    return tuple(a for a in asks(case, LeaveOneOut(), repeats, shuffles) if a.coalition == everyone)


def one(judge: Judge, case: Case, target: Target, the_asks: Sequence[Ask], *, ledger: Path, budget: Budget,
        pay: bool, workers: int, retry_failed: bool, stop: Callable[[], bool] | None) -> Row:
    refusal = cannot(judge, case.questions)
    if refusal is not None:
        return Row(judge.name, refusal=refusal)
    prepared = prepare(judge, case, the_asks)
    match load(ledger):
        case Ok(rows):
            pass
        case Err(detail):
            return Row(judge.name, problem=problem_text(LedgerTrouble(detail)))
    q = quote(judge, prepared, rows, retry_failed)
    problem: str | None = None
    if q.calls and pay:
        # No price: dollars cannot bound the run, so it is capped at the calls it was quoted.
        cap = budget if judge.price.known or budget.calls is not None else Budget(usd=None, calls=q.calls)
        match gate(q, cap, judge):
            case Err(over):
                problem = problem_text(over)
            case Ok(_):
                wanted = set(todo([k for _, _, k in prepared], rows, retry_failed))
                pending = list({k: (a, request, k) for a, request, k in prepared if k in wanted}.values())
                match spend(judge, pending, ledger, cap, workers, seen=len(rows), stop=stop):
                    case Err(trouble):
                        problem = problem_text(trouble)
                match load(ledger):
                    case Ok(rows):
                        q = quote(judge, prepared, rows, retry_failed)
                    case Err(detail):
                        return Row(judge.name, problem=problem_text(LedgerTrouble(detail)))
    good, bad = answered(rows), failed(rows)
    answer: float | None = None
    repeats: list[float] = []
    orders: list[float] = []
    used = []
    for a, _, k in prepared:
        if k not in good:
            continue
        match decode(good[k].get("answers")):
            case Ok(answers):
                pass
            case Err(reason):
                problem = problem or problem_text(Unreadable(tuple(sorted(a.coalition)), reason))
                continue
        match value(target, answers):
            case Ok(x):
                pass
            case Err(reason):
                problem = problem or problem_text(Unreadable(tuple(sorted(a.coalition)), reason))
                continue
        used.append(good[k])
        if a.shuffle is not None:
            orders.append(x)
            continue
        repeats.append(x)
        if a.repeat == 0:
            answer = x
    errors = tuple(dict.fromkeys(str(bad[k]["error"]) for _, _, k in prepared if k in bad and k not in good))
    if errors and problem is None:
        problem = problem_text(Incomplete(len(errors), errors))
    tokens, usd = cost(judge, used)
    return Row(judge=judge.name, quote=q,
               served=tuple(sorted({str(r["model"]) for r in used if r.get("model")})),
               answer=answer, repeats=tuple(repeats), orders=tuple(orders), problem=problem,
               input_tokens=tokens, cost_usd=usd if used else None)


def compare(judges: Sequence[Judge], case: Case, target: Target, *, ledger: Path, budget: Budget = Budget(),
            pay: bool = False, floors: bool = False, repeats: int = REPEATS, shuffles: int = 5, workers: int = 8,
            retry_failed: bool = False, stop: Callable[[], bool] | None = None) -> list[Row]:
    """One row a judge, in the order given. Without `pay` nothing is asked and a row is its quote."""
    match validate(case):
        case Err(bad_case):
            return [Row(j.name, problem=problem_text(bad_case)) for j in judges]
    the_asks = full_asks(case, floors, repeats, shuffles)
    return [one(j, case, target, the_asks, ledger=ledger, budget=budget, pay=pay, workers=workers,
                retry_failed=retry_failed, stop=stop) for j in judges]


# --- saying it ----------------------------------------------------------------------------------------

FOOT = "This table names no fact. For what moved an answer: movedby run, or movedby desk."


def numbers(xs: Sequence[float]) -> str:
    return " ".join(f"{x:.2f}" for x in xs)


def again(row: Row) -> str:
    if not row.repeats:
        return "-"
    return numbers(row.repeats) + ("" if row.spread is None else f" (spread {row.spread:.2f})")


def others(row: Row) -> str:
    if not row.orders:
        return "-"
    floor = row.order_floor
    return numbers(sorted(row.orders)) + ("" if floor is None else f" (order floor {floor:.2f})")


def bill(q: Quote) -> str:
    """What is still to ask and what it costs at most; with nothing left, no price is stated."""
    if q.calls == 0 and not q.skipped_failed:
        return f"0 new calls, {q.cached} cached"
    return quote_text(q)


def table(rows: Sequence[Row], target: Target) -> str:
    """The rows as text: a heading, a header, one line a judge, and what the table does not do."""
    cells = [("judge", "served as", "answer", "the same request again", "the same facts in other orders", "the bill")]
    notes = []
    for row in rows:
        if row.refusal is not None:
            cells.append((row.judge, "-", "-", "-", "-", f"not asked: {row.refusal}"))
            continue
        cells.append((row.judge, ", ".join(row.served) or "-", "-" if row.answer is None else f"{row.answer:.2f}",
                      again(row), others(row), bill(row.quote)))
        if row.problem is not None:
            notes.append(f"{row.judge}: {row.problem}")
    widths = [max(len(line[i]) for line in cells) for i in range(5)]
    lines = ["  ".join([*(c.ljust(w) for c, w in zip(line[:5], widths, strict=True)), line[5]]).rstrip()
             for line in cells]
    head = f"{named(target)}: the answer with every fact, judge by judge"
    return "\n".join([head, *lines, *notes, FOOT])


def as_json(rows: Sequence[Row]) -> str:
    out = [{**asdict(r), "spread": r.spread, "order_floor": r.order_floor} for r in rows]
    return json.dumps(out, indent=1)
