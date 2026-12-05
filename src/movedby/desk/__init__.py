"""The desk: one window over one case and its ledger (needs the extra `desk`: PySide6 and matplotlib).

    movedby desk CASE.json                                    a case file with its ledger
    movedby.desk.show(judge, case, target, estimator, ledger=..., line=...)   a case built in Python

The window reads. It shows the bill, the floors, the library's own chart, the facts and the
ledger's rows. Opened like this it has no way to ask a judge: every reading is
`explain(..., pay=False)`, which calls nothing. Every number in it is the report's
(`movedby.report.as_json`).

With `--pay`, or `show(..., pay=True)`, it is the live sitting: the bill is also a button whose
label is the quote, and a click on it is the only thing that starts a call. Stop and closing
the window end the run; what was asked is in the ledger and the bill is quoted again.

Importing this module loads neither Qt nor matplotlib. `movedby.desk.model` is the window's
content as plain values and needs neither; Qt is loaded by `show`, and only there.
"""

from collections.abc import Sequence
from pathlib import Path

from movedby.case import Case
from movedby.casefile import Spec
from movedby.desk.model import View, facts, head, ledger, options, read
from movedby.estimators import Estimator
from movedby.judges import Judge
from movedby.run import REPEATS, Budget
from movedby.target import Target
from movedby.theme import HOUSE, Theme

__all__ = ["Spec", "View", "facts", "head", "ledger", "open_spec", "options", "read", "show"]


def open_spec(spec: Spec, targets: Sequence[Target] | None = None, theme: Theme = HOUSE, *,
              pay: bool = False) -> int:
    """Open the window on a loaded case file and stay until it is closed.

    Raises `ImportError` without the `desk` extra: Qt is imported here, and nowhere before.
    """
    from movedby.desk.window import run

    return run(spec, targets, theme, pay=pay)


def show(judge: Judge, case: Case, target: Target, estimator: Estimator, *, ledger: Path, line: float,
         repeats: int = REPEATS, shuffles: int = 5, monotone: bool = False, noise_sd: float | None = None,
         budget: Budget = Budget(), targets: Sequence[Target] | None = None, theme: Theme = HOUSE,
         pay: bool = False) -> int:
    """Open the window on a case built in Python and stay until it is closed.

    The arguments are `explain`'s. Without `pay` the window reads `ledger` and has no way to ask.
    With `pay=True` the bill is also a button; opening still asks nothing, a click asks what its
    label says, under `budget`.
    `targets` names the targets to switch between; without it a choice offers each of its
    options, and any other target only itself.
    """
    spec = Spec(judge=judge, case=case, target=target, estimator=estimator, line=line, monotone=monotone,
                repeats=repeats, shuffles=shuffles, noise_sd=noise_sd, budget=budget, ledger=Path(ledger))
    return open_spec(spec, targets, theme, pay=pay)
