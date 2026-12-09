"""The command line. Nothing is paid without `--pay`.

    movedby demo                           the first run: four headlines on an invented rule; no key, no file,
                                           nothing sent. --window opens the desk on it
    movedby plan CASE.json                 the quote: new calls, cached calls, the upper cost
    movedby run CASE.json [--pay] [--json] the explanation (a quote while calls are missing, without --pay)
    movedby control --judge jev [--pay]    the three planted cases and their gates; exit 1 on a failed gate
    movedby compare CASE.json [--floors]   the case put to Jev, Kairos and Decisions side by side: one call a
                                           judge, or with --floors the same request again and in other orders
    movedby news fetch --provider serper --query Q --from DAY --to DAY --out FETCH.json [--pay]
                                           one request to a news provider (serper, tavily, firecrawl, hn), saved
    movedby news show FETCH.json           the saved items, numbered, with how each was dated
    movedby news keep FETCH.json 1 3       tick exactly these items (--all: every one the as-of date allows)
    movedby news state FETCH.json          the kept items as a state; --into CASE.json writes them into a case file
    movedby play [CASE.json]               the playground's window: a state pasted, opened or built from fetched
                                           news, one question, the three judges side by side, the desk a click
                                           away. Opening asks nothing; a button asks what its label says
    movedby desk CASE.json                 the case and its ledger in a window that reads and never asks
    movedby desk CASE.json --pay           the same window with the bill as a button; a click asks its calls
                                           (needs the extra: pip install "movedby[desk]")
    movedby play --theme dusk              either window in the dark theme: slate, not black. MOVEDBY_THEME=dusk
                                           in the environment says the same once and for all
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from movedby import demo
from movedby.casefile import load
from movedby.controls import CASES, planted, verdict
from movedby.estimators import Exact
from movedby.judges import Decisions, Judge, Kairos, TypeSafe
from movedby.play import draft_at as play_draft
from movedby.play import model as play
from movedby.play import news, sources
from movedby.report import as_json, problem_text, quote_text, text, verdict_text
from movedby.result import Err, Ok
from movedby.run import Budget, Explanation, NoAccess, Quote, explain
from movedby.target import P
from movedby.theme import THEMES, Theme

VENDORS: dict[str, type[TypeSafe | Kairos | Decisions]] = {
    "jev": TypeSafe,
    "kairos": Kairos,
    "decisions": Decisions,
}
THEME_NAME = "MOVEDBY_THEME"  # the environment's name for a window's theme; `--theme` wins over it
THEME_HELP = f"the window's colours: {' or '.join(THEMES)} (default: ${THEME_NAME}, else house)"


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="movedby", description="What moved the decision.")
    sub = p.add_subparsers(dest="command", required=True)
    first = sub.add_parser("demo", help="the first run: an invented rule on four headlines; no key, nothing sent")
    first.add_argument("--window", action="store_true", help="open the desk on it (needs the extra `desk`)")
    first.add_argument("--theme", choices=tuple(THEMES), help=THEME_HELP)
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
    compare = sub.add_parser("compare", help="a case file put to several judges side by side; names no fact")
    compare.add_argument("case", type=Path)
    compare.add_argument("--judges", default=",".join(VENDORS), help="comma-separated, of: " + ", ".join(VENDORS))
    compare.add_argument("--floors", action="store_true",
                         help="also the same request again and the same facts in other orders")
    compare.add_argument("--pay", action="store_true", help="ask the calls the quotes name")
    compare.add_argument("--json", action="store_true")
    compare.add_argument("--workers", type=int, default=8)
    compare.add_argument("--retry-failed", action="store_true")
    paper = sub.add_parser("news", help="news into a state: fetch once, save, tick, and build the state from the file")
    step = paper.add_subparsers(dest="news_command", required=True)
    fetch = step.add_parser("fetch", help="one request to a provider, saved to a file; asks nothing without --pay")
    fetch.add_argument("--provider", choices=tuple(sources.SOURCES), required=True)
    fetch.add_argument("--query", required=True)
    fetch.add_argument("--from", dest="start", required=True, metavar="DAY", help="YYYY-MM-DD")
    fetch.add_argument("--to", dest="end", required=True, metavar="DAY", help="YYYY-MM-DD")
    fetch.add_argument("--as-of", metavar="DAY", help="no item dated after it can be kept (default: --to)")
    fetch.add_argument("--count", type=int, default=10)
    fetch.add_argument("--out", type=Path, required=True)
    fetch.add_argument("--pay", action="store_true", help="ask the provider (Hacker News costs nothing)")
    show = step.add_parser("show", help="the saved items, numbered")
    show.add_argument("fetch", type=Path)
    keep = step.add_parser("keep", help="tick exactly the items named by their numbers")
    keep.add_argument("fetch", type=Path)
    keep.add_argument("numbers", type=int, nargs="*")
    keep.add_argument("--all", action="store_true", help="every item the as-of date allows")
    state = step.add_parser("state", help="the kept items as a state")
    state.add_argument("fetch", type=Path)
    state.add_argument("--key", default="news", help="the state's field the items go under")
    state.add_argument("--into", type=Path, metavar="CASE.json", help="write them into this case file")
    playground = sub.add_parser("play", help="the playground's window: a state, one question, three judges; "
                                             "asks nothing without a click")
    playground.add_argument("case", type=Path, nargs="?", help="a case file or a bare state; or where a new case "
                                                               "will lie")
    playground.add_argument("--theme", choices=tuple(THEMES), help=THEME_HELP)
    desk = sub.add_parser("desk", help="a case file and its ledger in a window; asks nothing without --pay and a click")
    desk.add_argument("case", type=Path)
    desk.add_argument("--pay", action="store_true", help="show the bill as a button; a click asks its calls")
    desk.add_argument("--theme", choices=tuple(THEMES), help=THEME_HELP)
    return p


def theme_of(args) -> Theme | None:
    """The window's theme: `--theme`, else the environment's, else the house's. None, and why, for no theme's name."""
    name = args.theme or os.environ.get(THEME_NAME) or "house"
    if name not in THEMES:
        print(f"{THEME_NAME}={name} is not a theme; the themes are: {', '.join(THEMES)}", file=sys.stderr)
        return None
    return THEMES[name]


def run_demo(args) -> int:
    """The first run as a command. Its ledger lives in a temporary folder: the reader's folder stays as it was."""
    theme = theme_of(args)
    if theme is None:
        return 1
    with tempfile.TemporaryDirectory() as folder:
        ledger = Path(folder) / "demo.ledger.jsonl"
        match demo.explanation(ledger):
            case Ok(Explanation() as ex):
                pass
            case Err(problem):
                print(problem_text(problem), file=sys.stderr)
                return 1
            case _:
                return fail("the demo was quoted where it asked: nothing to read")
        if not args.window:
            print(demo.page(ex))
            return 0
        try:
            from movedby.desk import show

            return show(demo.JUDGE, demo.case(), demo.TARGET, demo.ESTIMATOR, ledger=ledger, line=demo.LINE,
                        monotone=True, theme=theme)
        except ImportError as missing:
            print(f'the window needs Qt and matplotlib ({missing}): pip install "movedby[desk]"', file=sys.stderr)
            return 1


def run_desk(args) -> int:
    """The reading desk on a case file. Qt is imported only here, and only for this command."""
    match load(args.case):
        case Err(bad):
            print(problem_text(bad), file=sys.stderr)
            return 1
        case Ok(spec):
            pass
    theme = theme_of(args)
    if theme is None:
        return 1
    try:
        from movedby.desk import open_spec

        return open_spec(spec, theme=theme, pay=args.pay)
    except ImportError as missing:
        print(f'the desk needs Qt and matplotlib ({missing}): pip install "movedby[desk]"', file=sys.stderr)
        return 1


def run_play(args) -> int:
    """The playground on a case file, a bare state, or nothing. Qt is imported only here, and only for this command."""
    match play_draft(args.case):
        case Err(reason):
            return fail(reason)
        case Ok(draft):
            pass
    theme = theme_of(args)
    if theme is None:
        return 1
    try:
        from movedby.play.window import run

        return run(draft, theme)
    except ImportError as missing:
        print(f'the playground needs Qt and matplotlib ({missing}): pip install "movedby[desk]"', file=sys.stderr)
        return 1


def run_compare(args) -> int:
    """The case's state and question put to the judges named. A judge's trouble is its row; exit 1 if one has any."""
    names = [n.strip() for n in args.judges.split(",") if n.strip()]
    unknown = [n for n in names if n not in VENDORS]
    if unknown or not names:
        print(f"--judges takes a comma-separated list of: {', '.join(VENDORS)}", file=sys.stderr)
        return 2
    match load(args.case):
        case Err(bad):
            print(problem_text(bad), file=sys.stderr)
            return 1
        case Ok(spec):
            pass
    # The case's own judge keeps what the file says of it (a model, a version); the others are the defaults.
    judges: list[Judge] = [spec.judge if spec.judge.name == n else VENDORS[n]() for n in names]
    rows = play.compare(judges, spec.case, spec.target, ledger=spec.ledger, budget=spec.budget, pay=args.pay,
                        floors=args.floors, repeats=spec.repeats, shuffles=spec.shuffles, workers=args.workers,
                        retry_failed=args.retry_failed)
    print(play.as_json(rows) if args.json else play.table(rows, spec.target))
    if not args.pay and not args.json and any(r.quote.calls for r in rows):
        print("nothing was asked: add --pay to ask")
    return 1 if any(r.problem for r in rows) else 0


def fail(reason: str) -> int:
    print(reason, file=sys.stderr)
    return 1


def news_fetch(args) -> int:
    match sources.request(args.provider, args.query, args.start, args.end, args.count):
        case Err(reason):
            return fail(reason)
        case Ok(asked):
            pass
    if not args.pay:
        what = asked.get("body") or asked.get("params")
        print(f"{args.provider}: {asked['method']} {asked['url']} {json.dumps(what, ensure_ascii=False)}")
        print("nothing was asked: add --pay to ask")
        return 0
    if args.out.exists():
        return fail(f"{args.out} already exists: a saved fetch is read, not fetched over. Choose another file")
    match sources.fetch(args.provider, args.query, args.start, args.end, args.count, as_of=args.as_of):
        case Err(reason):
            return fail(reason)
        case Ok(got):
            pass
    args.out.write_text(news.dump(got))
    print(news.table(got))
    return 0


def run_news(args) -> int:
    """News into a state. Only `fetch --pay` reaches a provider; everything else reads the saved file."""
    if args.news_command == "fetch":
        return news_fetch(args)
    match news.load(args.fetch):
        case Err(reason):
            return fail(reason)
        case Ok(got):
            pass
    match args.news_command:
        case "show":
            print(news.table(got))
        case "keep":
            match Ok(news.keep_all(got)) if args.all else news.keep(got, args.numbers):
                case Err(reason):
                    return fail(reason)
                case Ok(ticked):
                    args.fetch.write_text(news.dump(ticked))
                    print(news.table(ticked))
        case "state":
            if args.into is None:
                print(json.dumps(news.state(got, args.key), indent=1, ensure_ascii=False))
                return 0
            try:
                case = json.loads(args.into.read_text())
            except OSError:
                return fail(f"{args.into} cannot be read: copy a case file there first and give it your question")
            except ValueError as broken:
                return fail(f"{args.into} is not JSON: {broken}")
            if not isinstance(case, dict):
                return fail(f"{args.into} is not a case file: its content is not a JSON object")
            match news.into(case, got, args.key):
                case Err(reason):
                    return fail(reason)
                case Ok(filled):
                    args.into.write_text(json.dumps(filled, indent=1, ensure_ascii=False) + "\n")
                    print(f"{args.into}: {len(filled['state'][args.key])} items under `{args.key}`, each a fact")
                    gone = news.dropped(case, args.key)
                    if gone:
                        print(f"removed with the old list: the facts {', '.join(gone)}, and the stories that held them")
    return 0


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
        case "demo":
            return run_demo(args)
        case "plan":
            return run_case(args, pay=False)
        case "run":
            return run_case(args, pay=args.pay)
        case "control":
            return run_control(args)
        case "compare":
            return run_compare(args)
        case "news":
            return run_news(args)
        case "play":
            return run_play(args)
        case "desk":
            return run_desk(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
