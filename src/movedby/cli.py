"""The command line. Nothing is paid without `--pay`.

    movedby plan CASE.json                 the quote: new calls, cached calls, the upper cost
    movedby run CASE.json [--pay] [--json] the explanation (a quote while calls are missing, without --pay)
    movedby control --judge jev [--pay]    the three planted cases and their gates; exit 1 on a failed gate
    movedby desk CASE.json                 the case and its ledger in a window that reads and never asks
    movedby desk CASE.json --pay           the same window with the bill as a button; a click asks its calls
                                           (needs the extra: pip install "movedby[desk]")
"""

import argparse
import json
import sys
from pathlib import Path

from movedby.casefile import load
from movedby.controls import CASES, planted, verdict
from movedby.estimators import Exact
from movedby.judges import Decisions, Judge, Kairos, TypeSafe
from movedby.report import as_json, problem_text, quote_text, text, verdict_text
from movedby.result import Err, Ok
from movedby.run import Budget, Explanation, NoAccess, Quote, explain
from movedby.target import P


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="movedby", description="What moved the decision.")
    sub = p.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="the quote for a case file; calls nothing")
    plan.add_argument("case", type=Path)
    run = sub.add_parser("run", help="explain a case file")
    run.add_argument("case", type=Path)
    run.add_argument("--pay", action="store_true", help="ask the calls the quote names")
    run.add_argument("--json", action="store_true")
    run.add_argument("--workers", type=int, default=8)
    run.add_argument("--retry-failed", action="store_true")
    control = sub.add_parser("control", help="the planted cases with known answers")
    control.add_argument("--judge", choices=("jev", "kairos", "decisions"), required=True)
    control.add_argument("--model")
    control.add_argument("--pay", action="store_true")
    control.add_argument("--ledger", type=Path, default=Path("control.ledger.jsonl"))
    desk = sub.add_parser("desk", help="a case file and its ledger in a window; asks nothing without --pay and a click")
    desk.add_argument("case", type=Path)
    desk.add_argument("--pay", action="store_true", help="show the bill as a button; a click asks its calls")
    return p


def run_desk(args) -> int:
    """The reading desk on a case file. Qt is imported only here, and only for this command."""
    match load(args.case):
        case Err(bad):
            print(problem_text(bad), file=sys.stderr)
            return 1
        case Ok(spec):
            pass
    try:
        from movedby.desk import open_spec

        return open_spec(spec, pay=args.pay)
    except ImportError as missing:
        print(f'the desk needs Qt and matplotlib ({missing}): pip install "movedby[desk]"', file=sys.stderr)
        return 1


def run_case(args, *, pay: bool) -> int:
    match load(args.case):
        case Err(bad):
            print(problem_text(bad), file=sys.stderr)
            return 1
        case Ok(spec):
            pass
    result = explain(spec.judge, spec.case, spec.target, spec.estimator, ledger=spec.ledger, line=spec.line,
                     budget=spec.budget, pay=pay, repeats=spec.repeats, shuffles=spec.shuffles,
                     workers=getattr(args, "workers", 8), retry_failed=getattr(args, "retry_failed", False),
                     monotone=spec.monotone, noise_sd=spec.noise_sd)
    match result:
        case Ok(Quote() as q):
            print(quote_text(q) + ("" if args.command == "plan" else "\nnothing was asked: add --pay to ask"))
            return 0
        case Ok(Explanation() as ex):
            print(json.dumps(as_json(ex, spec.case), indent=1) if getattr(args, "json", False)
                  else text(ex, spec.case))
            return 0
        case Err(problem):
            print(problem_text(problem), file=sys.stderr)
            return 1
    return 1


CONTROL_BUDGET = Budget(usd=0.05)  # per planted case: 16 calls, far under a cent on a priced judge
CONTROL_CALLS = 16  # every subset of a planted case's four facts


def control_budget(judge: Judge) -> Budget:
    """The limit per planted case: dollars for a priced judge, the call count where no price is known."""
    return CONTROL_BUDGET if judge.price.known else Budget(usd=None, calls=CONTROL_CALLS)


def control(judge: Judge, ledger: Path, pay: bool) -> int:
    """The three planted cases on `judge`: 0 when no gate fails, 1 when one does or a case cannot be run."""
    failed = False
    for name, planted_case in ((n, planted()[n]) for n in CASES):
        result = explain(judge, planted_case.case, P("yes"), Exact(), ledger=ledger, line=0.05,
                         budget=control_budget(judge), pay=pay, repeats=1, shuffles=0)
        match result:
            case Ok(Quote() as q):
                print(f"{name:<11} {quote_text(q)}")
            case Ok(Explanation() as ex):
                v = verdict(name, planted_case.case.players, ex.game, planted_case.marked)
                failed |= v.passed is False
                print(verdict_text(v))
            case Err(NoAccess() as problem):
                print(problem_text(problem), file=sys.stderr)
                return 1  # the other cases would be refused the same way
            case Err(problem):
                print(f"{name:<11} {problem_text(problem)}", file=sys.stderr)
                failed = True
    if not pay:
        print("nothing was asked: add --pay to ask")
    return 1 if failed else 0


def run_control(args) -> int:
    judges: dict[str, type[TypeSafe | Kairos | Decisions]] = {
        "jev": TypeSafe,
        "kairos": Kairos,
        "decisions": Decisions,
    }
    judge = judges[args.judge](model=args.model) if args.model else judges[args.judge]()
    return control(judge, args.ledger, args.pay)


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    match args.command:
        case "plan":
            return run_case(args, pay=False)
        case "run":
            return run_case(args, pay=args.pay)
        case "control":
            return run_control(args)
        case "desk":
            return run_desk(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
