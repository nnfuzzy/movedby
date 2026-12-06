"""The run: from a case to an explanation, with a quote before anything is paid.

    validate(case)                       -> Result[Case, BadCase]
    asks(case, estimator, ...)           -> the plan, plus repeats and shuffles of the full state
    quote(...)                           -> new calls, cached calls, the upper cost
    gate(quote, budget)                  -> Result[Quote, OverBudget | Unpriced]
    spend(...)                           -> each call a ledger row the moment it returns
    explanation(...)                     -> Result[Explanation, Incomplete | Unreadable]

`explain` strings them together. With `pay=False` (the default) it returns the quote and
calls nothing, unless nothing is left to ask: then it explains from the ledger alone.

What a paid run guards against:
- no access (no key, 401, 403): the first call goes out alone; if it is refused, nothing is
  recorded and nothing else is asked, so fixing the key and running again asks everything;
- a ledger that cannot be written: what is still queued is cancelled, and the error says how
  many answers were asked and lost;
- a failed call (a timeout, a 500, an answer that cannot be read): a row with its error,
  asked again only with `retry_failed=True`;
- a per-token judge dearer than quoted: after the first calls its tokens per character are
  measured, and the rest is gated against what is left of the budget.

A paid run can be ended from outside with `stop`: no further call starts, the calls on their
way are written, and the next run asks only what was left.
"""

import json
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from movedby.answers import decode, encode
from movedby.case import BadCase, Case, story_problems, validate
from movedby.estimators import Attribution, Estimator, Stories, attribute, noise_factor, plan
from movedby.floor import Floors, floors
from movedby.judges.base import (
    TOKENS_PER_CHAR,  # noqa: F401  (the default a quote counts with; read from here by callers)
    AskError,
    Judge,
    Malformed,
    Missing,
    ModelMoved,
    OutOfRange,
    Transport,
    numbers,
)
from movedby.ledger import answered, append, failed, load, todo
from movedby.read import Reading, read
from movedby.render import key, lists_with_facts, render
from movedby.result import Err, Ok, Result
from movedby.target import Choice, P, Target, named, value

FIRST = 20  # calls asked before a per-token price is re-measured and the rest re-quoted
REPEATS = 5  # of the full state: four degrees of freedom for the noise (three left the line far too low)
SEEDS = 1000  # seeds tried for distinct orders before giving up (a two-item list has one other order)


@dataclass(frozen=True, slots=True)
class Ask:
    """One call: the coalition kept, the shuffle seed of its lists (None: the case's order), the repeat."""

    coalition: frozenset[str]
    shuffle: int | None = None
    repeat: int = 0


type Prepared = tuple[Ask, dict, str]  # the ask, its request, the request's key


@dataclass(frozen=True, slots=True)
class Quote:
    calls: int
    cached: int
    skipped_failed: int
    upper_usd: float | None


@dataclass(frozen=True, slots=True)
class Budget:
    usd: float | None = 1.0
    calls: int | None = None


@dataclass(frozen=True, slots=True)
class OverBudget:
    quote: Quote
    budget: Budget


@dataclass(frozen=True, slots=True)
class Unpriced:
    """A judge whose price is not known, under a dollar budget or under no limit at all: set a call cap."""

    judge: str


@dataclass(frozen=True, slots=True)
class NoAccess:
    """The judge could not be reached with these credentials. Nothing was recorded for the refused calls."""

    detail: str


@dataclass(frozen=True, slots=True)
class Incomplete:
    """Some calls have no answer. Failed calls are asked again only with `retry_failed=True`."""

    missing: int
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Unreadable:
    coalition: tuple[str, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class LedgerTrouble:
    detail: str


@dataclass(frozen=True, slots=True)
class Stopped:
    """`stop` said yes. The calls on their way were finished and written; `left` calls were not asked."""

    written: int
    left: int


type Problem = BadCase | OverBudget | Unpriced | NoAccess | Incomplete | Unreadable | LedgerTrouble | Stopped


@dataclass(frozen=True, slots=True)
class Explanation:
    judge: str
    models: tuple[str, ...]
    target: str
    estimator: str
    attribution: Attribution
    floors: Floors
    reading: Reading
    game: dict
    calls: int
    quote: Quote
    input_tokens: int
    cost_usd: float | None

    @property
    def line(self) -> float:
        return self.reading.line


def asks(case: Case, estimator: Estimator, repeats: int = REPEATS, shuffles: int = 5) -> tuple[Ask, ...]:
    """The estimator's plan in the case's order, the full state `repeats` times, and `shuffles` other orders.

    A shuffle seed is kept only if it gives an order not seen yet and not the case's own:
    with four items, two seeds out of five can give the same order.
    """
    everyone = frozenset(case.players)
    out = [Ask(c) for c in plan(estimator, case.players)]
    out += [Ask(everyone, None, r) for r in range(1, repeats)]
    if shuffles and lists_with_facts(case):  # no fact in a list: no order to change
        seen = {json.dumps(render(case, everyone), sort_keys=True)}
        for seed in range(1, SEEDS + 1):
            state = json.dumps(render(case, everyone, shuffle=seed), sort_keys=True)
            if state not in seen:
                seen.add(state)
                out.append(Ask(everyone, seed, 0))
                if len(seen) == shuffles + 1:
                    break
    return tuple(out)


def describe(error: AskError) -> str:
    match error:
        case Missing(name=name):
            return f"{name} is not set"
        case Transport(status=None, detail=detail):
            return f"transport: {detail}"
        case Transport(status=status, detail=detail):
            return f"HTTP {status}: {detail}"
        case Malformed(detail=detail):
            return f"malformed: {detail}"
        case ModelMoved(pinned=pinned, served=served):
            return f"model moved: pinned {pinned}, served {served}"
        case OutOfRange(question=q, value=v):
            return f"{q!r}: {v!r} is not a probability"
    return repr(error)


def prepare(judge: Judge, case: Case, the_asks: Sequence[Ask]) -> list[Prepared]:
    out = []
    for a in the_asks:
        request = judge.request(render(case, a.coalition, shuffle=a.shuffle), case.questions)
        out.append((a, request, key(request, a.repeat)))
    return out


def chars(request: Mapping) -> int:
    """The size of a request's body, the measure a per-token price is estimated from."""
    return len(json.dumps(request["body"], ensure_ascii=False))


def tokens_of(row: Mapping) -> float:
    """The input tokens a ledger row reports, 0 when it reports none."""
    return numbers(row.get("usage")).get("input_tokens", 0)


def upper(judge: Judge, requests: Sequence[Mapping], tokens_per_char: float | None = None) -> float | None:
    """The most `requests` can cost, per call or per token; None with no known price.

    A per-token judge is counted by its price's bound: so many tokens with every call and so
    many for each character. `tokens_per_char` is a ratio measured on billed calls instead; it
    already holds what a call bills on top of its characters, so it stands in for the whole bound.
    """
    price = judge.price
    if price.per_call is not None:
        return price.per_call * len(requests)
    if price.per_input_token is not None:
        size = sum(chars(r) for r in requests)
        if tokens_per_char is not None:
            return price.per_input_token * tokens_per_char * size
        return price.per_input_token * (price.tokens_per_call * len(requests) + price.tokens_per_char * size)
    return None


def quote(judge: Judge, prepared: Sequence[Prepared], rows: Sequence[Mapping], retry_failed: bool) -> Quote:
    requests = {k: request for _, request, k in prepared}
    missing = todo(requests, rows, retry_failed)
    good, bad = answered(rows), failed(rows)
    return Quote(
        calls=len(missing),
        cached=sum(k in good for k in requests),
        skipped_failed=0 if retry_failed else sum(k in bad for k in requests),
        upper_usd=upper(judge, [requests[k] for k in missing]),
    )


def gate(q: Quote, budget: Budget, judge: Judge) -> Result[Quote, OverBudget | Unpriced]:
    if budget.calls is not None and q.calls > budget.calls:
        return Err(OverBudget(q, budget))
    if q.calls and q.upper_usd is None and (budget.usd is not None or budget.calls is None):
        # No price: dollars cannot bound the run, and without a call cap nothing would.
        return Err(Unpriced(judge.name))
    if budget.usd is not None and q.upper_usd is not None and q.upper_usd > budget.usd:
        return Err(OverBudget(q, budget))
    return Ok(q)


def one(judge: Judge, a: Ask, request: Mapping, k: str, run: str) -> Result[dict, AskError]:
    """One call as a ledger row; whatever goes wrong with it becomes the row's error.

    The exception is a call that never reached the model (no key, 401, 403): that is no
    row at all, so that fixing the key and running again asks it afresh.
    """
    started = time.perf_counter()
    usage: dict = {}
    try:
        match judge.send(request):
            case Ok(body):
                usage = numbers(body.get("usage")) if isinstance(body, Mapping) else {}
                outcome = judge.parse(body)
            case Err() as not_sent:
                outcome = not_sent
        match outcome:
            case Ok(served):
                result = {"model": served.model, "answers": encode(served.answers),
                          "usage": numbers(served.usage) or usage, "error": None}
            case Err(Missing() | Transport(status=401 | 403) as denied):
                return Err(denied)
            case Err(error):
                result = {"model": None, "answers": None, "usage": usage, "error": describe(error)}
    except Exception as e:  # a judge that raises instead of returning Err is still one failed row
        result = {"model": None, "answers": None, "usage": usage,
                  "error": f"the judge raised {type(e).__name__}: {e}"}
    return Ok({"key": k, "run": run, "judge": judge.name, "coalition": sorted(a.coalition),
               "shuffle": a.shuffle, "repeat": a.repeat, "ms": round(1000 * (time.perf_counter() - started)),
               "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **result})


def call(judge: Judge, pending: Sequence[Prepared], ledger: Path, workers: int,
         stop: Callable[[], bool] | None = None) -> Result[int, NoAccess | LedgerTrouble | Stopped]:
    """Ask every call in `pending`; each row reaches the ledger the moment its call returns.

    The first call goes out alone. Once access is refused or a row cannot be written, what
    is still queued is cancelled; calls already on their way finish and are recorded if they can be.

    `stop` is asked before each call starts, one caller at a time. Once it says yes it is not
    asked again and no further call starts; the calls on their way finish and are written.
    """
    run = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    written, lost, started = 0, 0, 0
    denied: str | None = None
    broken: str | None = None
    halted = False  # stop has said yes
    door = threading.Lock()  # one caller at a time asks stop and counts itself in

    def may_start() -> bool:
        """Whether one more call may start; counts it when it may."""
        nonlocal started, halted
        with door:
            if halted or denied is not None or broken is not None:
                return False
            if stop is not None and stop():
                halted = True
                return False
            started += 1
            return True

    def guarded(a: Ask, request: Mapping, k: str) -> Result[dict, AskError] | None:
        """One call, or None when it was not allowed to start."""
        return one(judge, a, request, k, run) if may_start() else None

    def settle(outcome: Result[dict, AskError]) -> bool:
        """Record one outcome; False once the run has to stop."""
        nonlocal written, lost, denied, broken
        match outcome:
            case Err(error):
                denied = denied or describe(error)
            case Ok(row):
                match append(ledger, row):
                    case Ok(_):
                        written += 1
                    case Err(detail):
                        lost += 1
                        broken = broken or detail
        return denied is None and broken is None

    alone = pending if workers <= 1 else pending[:1]
    going = True
    for a, request, k in alone:
        outcome = guarded(a, request, k)
        going = outcome is not None and settle(outcome)
        if not going:
            break
    if going and len(pending) > len(alone):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(guarded, a, request, k) for a, request, k in pending[1:]]
            for future in as_completed(futures):
                if future.cancelled():
                    continue
                outcome = future.result()
                if outcome is None or not settle(outcome):  # stopped, refused, or the ledger cannot be written
                    for queued in futures:
                        queued.cancel()
    if broken is not None:
        answers = "1 answer was" if lost == 1 else f"{lost} answers were"
        return Err(LedgerTrouble(f"{broken}; {answers} asked and could not be written"))
    if denied is not None:
        return Err(NoAccess(denied))
    if halted:  # stop is asked only before a call, so at least one call was left unasked
        return Err(Stopped(written, len(pending) - started))
    return Ok(written)


def measured(first: Sequence[Prepared], rows: Sequence[Mapping]) -> float | None:
    """The most tokens per character an answered call of `first` was billed; None if none reported tokens."""
    size = {k: chars(request) for _, request, k in first}
    ratios = [tokens_of(r) / size[r["key"]] for r in rows if r.get("error") is None and tokens_of(r) > 0]
    return max(ratios, default=None)


def spend(judge: Judge, pending: Sequence[Prepared], ledger: Path, budget: Budget, workers: int,
          seen: int, stop: Callable[[], bool] | None = None) -> Result[None, Problem]:
    """Ask `pending`. A per-token judge is asked `FIRST` calls, measured, and the rest gated again.

    `seen` is the number of ledger rows before this run, so that only this run's rows are measured.
    A run that `stop` ends is `Stopped` with the counts of the whole of `pending`, whichever part it ended in.
    """
    first, rest = pending[:FIRST], pending[FIRST:]
    per_token = judge.price.per_input_token
    if per_token is None or not rest:
        match call(judge, pending, ledger, workers, stop):
            case Err() as stopped:
                return stopped
        return Ok(None)
    match call(judge, first, ledger, workers, stop):
        case Err(Stopped(written=written, left=unasked)):
            return Err(Stopped(written, unasked + len(rest)))
        case Err() as stopped:
            return stopped
        case Ok(asked_first):
            pass
    match load(ledger):
        case Ok(rows):
            fresh = rows[seen:]
        case Err(detail):
            return Err(LedgerTrouble(detail))
    used = per_token * sum(tokens_of(r) for r in fresh)  # rejected answers were billed too
    ratio = measured(first, fresh)  # None when no call reported tokens: the price's own bound again
    requote = Quote(len(rest), 0, 0, upper(judge, [r for _, r, _ in rest], ratio))
    left = None if budget.usd is None else budget.usd - used
    match gate(requote, Budget(left, None), judge):
        case Err() as over:
            return over
    match call(judge, rest, ledger, workers, stop):
        case Err(Stopped(written=written, left=unasked)):
            return Err(Stopped(asked_first + written, unasked))
        case Err() as stopped:
            return stopped
    return Ok(None)


def scale_of(target: Target) -> tuple[float, float] | None:
    """The scale a target lives on, where it is known: probabilities from 0 to 1."""
    return (0.0, 1.0) if isinstance(target, P | Choice) else None


def cost(judge: Judge, used: Sequence[Mapping]) -> tuple[int, float | None]:
    """The input tokens of the answers used, and what they cost; None when that cannot be known."""
    tokens = sum(tokens_of(r) for r in used)
    price = judge.price
    if price.per_call is not None:
        return int(tokens), price.per_call * len(used)
    if price.per_input_token is not None and all(tokens_of(r) > 0 for r in used):
        return int(tokens), price.per_input_token * tokens
    return int(tokens), None


def explanation(judge: Judge, case: Case, target: Target, estimator: Estimator, prepared: Sequence[Prepared],
                rows: Sequence[Mapping], *, line: float, calls: int, q: Quote, monotone: bool = False,
                noise_sd: float | None = None) -> Result[Explanation, Incomplete | Unreadable]:
    good, bad = answered(rows), failed(rows)
    missing = {k for _, _, k in prepared if k not in good}
    if missing:
        unanswered = (k for _, _, k in prepared if k in missing and k in bad)
        errors = tuple(dict.fromkeys(str(bad[k]["error"]) for k in unanswered))
        return Err(Incomplete(len(missing), errors))
    everyone = frozenset(case.players)
    game: dict[frozenset[str], float] = {}
    repeats: list[float] = []
    shuffled: list[float] = []
    for a, _, k in prepared:
        match decode(good[k].get("answers")):
            case Ok(answers):
                pass
            case Err(reason):
                return Err(Unreadable(tuple(sorted(a.coalition)), reason))
        match value(target, answers):
            case Ok(x):
                pass
            case Err(reason):
                return Err(Unreadable(tuple(sorted(a.coalition)), reason))
        if a.shuffle is not None:
            shuffled.append(x)
            continue
        if a.coalition == everyone:
            repeats.append(x)
        if a.repeat == 0:
            game[a.coalition] = x
    used = list({k: good[k] for _, _, k in prepared}.values())
    tokens, usd = cost(judge, used)
    attribution = attribute(estimator, case.players, game)
    floor = floors(repeats, shuffled, len(attribution.values), noise_sd,
                   factor=noise_factor(estimator, case.players), halves=attribution.halves)
    return Ok(Explanation(
        judge=judge.name,
        models=tuple(sorted({str(r["model"]) for r in used if r.get("model")})),
        target=named(target),
        estimator=repr(estimator),
        attribution=attribution,
        floors=floor,
        reading=read(attribution, floor, line, monotone=monotone, scale=scale_of(target)),
        game=game,
        calls=calls,
        quote=q,
        input_tokens=tokens,
        cost_usd=usd,
    ))


def sense(case: Case, estimator: Estimator, repeats: int, shuffles: int) -> Result[Estimator, BadCase]:
    """The estimator to use (stories taken from the case when it has none), or what makes no sense."""
    problems = []
    if repeats < 1:
        problems.append(f"repeats must be at least 1 (the full state is asked once at least), not {repeats}")
    if shuffles < 0:
        problems.append(f"shuffles cannot be negative, not {shuffles}")
    if isinstance(estimator, Stories):
        if not estimator.stories:
            estimator = Stories(case.stories)
        if not estimator.stories:
            problems.append("the Stories estimator needs stories: on the estimator, or on the case")
        problems += story_problems(estimator.stories, set(case.players))
    return Err(BadCase(tuple(problems))) if problems else Ok(estimator)


def explain(judge: Judge, case: Case, target: Target, estimator: Estimator, *, ledger: Path, line: float,
            budget: Budget = Budget(), pay: bool = False, repeats: int = REPEATS, shuffles: int = 5,
            workers: int = 8, retry_failed: bool = False, monotone: bool = False,
            noise_sd: float | None = None,
            stop: Callable[[], bool] | None = None) -> Result[Quote | Explanation, Problem]:
    """The quote (`pay=False`), or the explanation, with every call kept in `ledger`.

    `line` is the line you state; the reading uses the largest of it, the noise line and
    the order floor. `monotone=True` declares an "at least one ..." question, so deletions
    that raise its answer are reported. `noise_sd` replaces the noise estimated from the
    repeats with one measured elsewhere on many repeats, and is taken as known.

    `stop` ends a paid run early. It is asked before each call starts, from whichever thread
    is about to make the call (one at a time), so it has to be quick and safe to call from any
    thread: `threading.Event().is_set` is. Once it says yes no further call starts, the calls
    on their way finish and are written, and the result is `Err(Stopped(written, left))`.
    Running again asks what was left. Without `pay`, or with nothing to ask, it is never asked.
    """
    match validate(case):
        case Err() as bad_case:
            return bad_case
    limit = getattr(judge, "max_questions", None)  # a judge may take a limited number in one request
    if limit is not None and len(case.questions) > limit:
        return Err(BadCase((f"{judge.name} takes at most {limit} questions in a request, and this case asks "
                            f"{len(case.questions)}",)))
    match sense(case, estimator, repeats, shuffles):
        case Ok(estimator):
            pass
        case Err() as senseless:
            return senseless
    try:
        the_asks = asks(case, estimator, repeats, shuffles)
    except ValueError as too_many:
        return Err(BadCase((str(too_many),)))
    prepared = prepare(judge, case, the_asks)
    match load(ledger):
        case Ok(rows):
            pass
        case Err(detail):
            return Err(LedgerTrouble(detail))
    q = quote(judge, prepared, rows, retry_failed)
    if q.calls and not pay:
        return Ok(q)
    if q.calls:
        match gate(q, budget, judge):
            case Err() as over:
                return over
        wanted = set(todo([k for _, _, k in prepared], rows, retry_failed))
        pending = list({k: (a, request, k) for a, request, k in prepared if k in wanted}.values())
        match spend(judge, pending, ledger, budget, workers, seen=len(rows), stop=stop):
            case Err() as stopped:
                return stopped
        match load(ledger):
            case Ok(rows):
                pass
            case Err(detail):
                return Err(LedgerTrouble(detail))
    return explanation(judge, case, target, estimator, prepared, rows, line=line, calls=q.calls, q=q,
                       monotone=monotone, noise_sd=noise_sd)
