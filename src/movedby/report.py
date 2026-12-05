"""Text and JSON for a quote, an explanation and a planted-case verdict."""

from collections.abc import Mapping

from movedby.case import BadCase, Case, Fact, lookup
from movedby.controls import Verdict
from movedby.run import (
    Explanation,
    Incomplete,
    LedgerTrouble,
    NoAccess,
    OverBudget,
    Problem,
    Quote,
    Stopped,
    Unpriced,
    Unreadable,
)

WIDTH = 70  # characters of what a fact says


def says(case: Case, fact: Fact) -> str:
    """What the fact says: its title, or its text, cut to `WIDTH`."""
    found, _ = lookup(case.state, fact.path)
    if isinstance(found, Mapping):
        found = found.get("title") or found.get("text") or next(iter(found.values()), "")
    text = " ".join(str(found).split())
    return text if len(text) <= WIDTH else text[: WIDTH - 1] + "…"


def money(usd: float | None) -> str:
    if usd is None:
        return "price unknown"
    return f"${usd:.4f}" if usd < 1 else f"${usd:.2f}"


def pay_text(q: Quote) -> str:
    """The quote as the label of a pay button: what a click asks, and what it costs at most."""
    calls = "1 call" if q.calls == 1 else f"{q.calls} calls"
    cost = "no price known" if q.upper_usd is None else f"at most {money(q.upper_usd)}"
    return f"Pay: {calls}, {cost}"


def quote_text(q: Quote) -> str:
    parts = [f"{q.calls} new calls", f"{q.cached} cached"]
    if q.skipped_failed:
        parts.append(f"{q.skipped_failed} failed before and not asked again (retry_failed)")
    return ", ".join(parts) + f"; at most {money(q.upper_usd)}"


def mark(fact_id: str, ex: Explanation) -> str:
    r = ex.reading
    marks = []
    if fact_id in dict(r.carries):
        marks.append("carries")
    if fact_id in dict(r.holds_back):
        marks.append("holds back")
    if fact_id in dict(r.violations):
        marks.append("violation")
    if fact_id in r.hidden_from_loo:
        marks.append("hidden from loo")
    if fact_id in r.unsettled:
        marks.append("unsettled")
    return ", ".join(marks)


def text(ex: Explanation, case: Case) -> str:
    a, f, r = ex.attribution, ex.floors, ex.reading
    served = ", ".join(ex.models) or "?"
    lines = [
        f"judge {ex.judge} (served {served}) · target {ex.target} · {ex.estimator}",
        f"{ex.calls} calls this run, {ex.quote.cached} cached · {ex.input_tokens:,} input tokens · "
        f"{money(ex.cost_usd)} for every answer used",
        f"no fact {a.none:.3f} → every fact {a.full:.3f} (move {a.full - a.none:+.3f}); "
        f"the values miss the move by {a.gap:+.3f}",
        f"floors: repeats {' '.join(f'{x:.3f}' for x in f.repeats)} (spread {f.repeat_spread:.3f}) · "
        f"order floor {f.order_floor:.3f} from {len(f.shuffles)} orders · noise line {f.noise_line:.3f} "
        f"from {f.noise_from} → line {r.line:.3f}",
        f"reading: {r.word.upper()}",
        "",
        f"  {'fact':<10} {'value':>7} {'loo':>7} {'halves':>13}  {'':<24} what it says",
    ]
    order = sorted(case.facts, key=lambda fact: -abs(a.values.get(fact.id, 0.0)))
    for fact in order:
        value = a.values.get(fact.id)
        halves = ""
        if a.halves is not None:
            halves = f"{a.halves[0][fact.id]:+.2f}/{a.halves[1][fact.id]:+.2f}"
        shown = "" if value is None else f"{value:+.3f}"
        lines.append(f"  {fact.id:<10} {shown:>7} {a.loo[fact.id]:+7.3f} {halves:>13}  "
                     f"{mark(fact.id, ex):<24} {says(case, fact)}")
    stories = [k for k in a.values if k not in case.players]
    for story in stories:
        lines.append(f"  {story:<10} {a.values[story]:+7.3f} {'':>7} {'':>13}  {'story':<24}")
    return "\n".join(lines)


def fact_json(fact: Fact, ex: Explanation, case: Case) -> dict:
    a = ex.attribution
    halves = None if a.halves is None else [a.halves[0][fact.id], a.halves[1][fact.id]]
    return {"value": a.values.get(fact.id), "loo": a.loo[fact.id], "halves": halves,
            "mark": mark(fact.id, ex), "says": says(case, fact)}


def as_json(ex: Explanation, case: Case) -> dict:
    a, f, r = ex.attribution, ex.floors, ex.reading
    return {
        "judge": ex.judge,
        "models": list(ex.models),
        "target": ex.target,
        "estimator": ex.estimator,
        "calls": ex.calls,
        "cached": ex.quote.cached,
        "input_tokens": ex.input_tokens,
        "cost_usd": ex.cost_usd,
        "ends": {"none": a.none, "full": a.full, "gap": a.gap},
        "floors": {"repeats": list(f.repeats), "shuffles": list(f.shuffles), "repeat_spread": f.repeat_spread,
                   "order_floor": f.order_floor, "noise_line": f.noise_line, "noise_from": f.noise_from,
                   "loo_noise_line": f.loo_noise_line},
        "reading": {"word": r.word, "line": r.line, "loo_line": r.loo_line, "carries": dict(r.carries),
                    "holds_back": dict(r.holds_back), "violations": dict(r.violations),
                    "hidden_from_loo": list(r.hidden_from_loo), "unsettled": list(r.unsettled)},
        "facts": {fact.id: fact_json(fact, ex, case) for fact in case.facts},
        "stories": {k: v for k, v in a.values.items() if k not in case.players},
    }


def verdict_text(v: Verdict) -> str:
    state = {True: "PASS", False: "FAIL", None: "REPORT"}[v.passed]
    numbers = ", ".join(f"{k} {x:+.2f}" for k, x in v.numbers.items())
    return f"{v.name:<11} {state:<7} {v.note} ({numbers})"


def problem_text(problem: Problem) -> str:
    match problem:
        case BadCase(problems=problems):
            return "the case has problems:\n" + "\n".join(f"  - {p}" for p in problems)
        case OverBudget(quote=q, budget=b):
            return f"over the budget (usd {b.usd}, calls {b.calls}): {quote_text(q)}"
        case Unpriced(judge=name):
            return f"{name} has no known price: give the budget a call cap (budget.calls) and usd null"
        case NoAccess(detail=detail):
            return f"no access to the judge: {detail}. Nothing was recorded for it; fix it and run again"
        case Incomplete(missing=n, errors=errors):
            return (f"{n} calls have no answer; their errors: " + "; ".join(errors[:5])
                    + ". Failed calls are asked again only with retry_failed (--retry-failed)")
        case Unreadable(coalition=c, reason=reason):
            return f"the answer for {list(c)} cannot be read: {reason}"
        case LedgerTrouble(detail=detail):
            return f"the ledger: {detail}"
        case Stopped(written=written, left=left):
            asked = "1 call was" if written == 1 else f"{written} calls were"
            return (f"stopped: {asked} asked and written to the ledger, {left} were not asked. "
                    "Nothing is lost: run again to ask what is left")
    return repr(problem)


LISTED = 4  # named facts a caption lists before it counts the rest
CLOSE = 1e-9


def what_set_the_line(ex: Explanation) -> str:
    """Which of the three set the line: the order of the facts, the judge's noise, or the stated one."""
    line, f = ex.reading.line, ex.floors
    if f.order_floor > 0 and abs(line - f.order_floor) <= CLOSE:
        return f"Order alone moves this answer by {f.order_floor:.2f}, which sets the line."
    if f.noise_line > 0 and abs(line - f.noise_line) <= CLOSE:
        return "The judge's own noise sets the line."
    return "The line is the stated one."


def caption(ex: Explanation) -> str:
    """One line under a figure: what to follow in it, and why nothing is named when nothing is."""
    r, a = ex.reading, ex.attribution
    named = [k for k, _ in (*r.carries, *r.holds_back)]
    move = abs(a.full - a.none)
    if named:
        listed = ", ".join(named[:LISTED])
        more = f" and {len(named) - LISTED} more" if len(named) > LISTED else ""
        clears = "fact clears" if len(named) == 1 else "facts clear"
        return f"{len(named)} {clears} the line of {r.line:.2f}: {listed}{more}. {what_set_the_line(ex)}"
    match r.word:
        case "saturated":
            return ("No fact is named: the answer is at the same edge of the scale with no fact "
                    f"({a.none:.2f}) and with every fact ({a.full:.2f}).")
        case "flat":
            return ("No fact is named: from no fact to every fact the answer moves by "
                    f"{move:.2f}, less than the line of {r.line:.2f}.")
        case "below the order floor":
            return (f"No fact is named: the facts together move the answer by {move:.2f}, and their order "
                    f"alone moves it by {ex.floors.order_floor:.2f}.")
        case _:
            return (f"No single fact clears the line of {r.line:.2f}, although the facts together move the "
                    f"answer by {move:.2f}. {what_set_the_line(ex)}")


def floors_caption(ex: Explanation) -> str:
    """The floors in words: how far the same request and the same facts in other orders moved the answer."""
    f = ex.floors
    again = ("The request was asked once." if len(f.repeats) < 2 else
             f"The same request {len(f.repeats)} times: the answers lie within {f.repeat_spread:.2f}.")
    orders = ("No other order was asked." if not f.shuffles else
              f"The same facts in {len(f.shuffles)} other orders: the answer moves by up to {f.order_floor:.2f}.")
    return f"{again} {orders} {what_set_the_line(ex)}"
