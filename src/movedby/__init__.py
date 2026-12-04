"""movedby: which facts moved a typed decision model's answer, measured from outside.

A decision model (Jev, OpenAI's Decisions API, Kairos) reads one state and answers typed
questions with probabilities and no reason. movedby asks it again with facts removed and
reduces the answers to attributions, as SHAP does for a tabular model, with what a paid,
remote, noisy judge needs on top: a noise floor, a quote before paying, a ledger that never
pays twice, and planted cases with known answers.

The names a run needs are here; the report (`movedby.report`), the charts (`movedby.plot`,
which needs the `plot` extra), their colours and type (`movedby.theme`), the planted controls
(`movedby.controls`) and case files (`movedby.casefile`) are imported from their modules.
"""

from importlib.metadata import PackageNotFoundError, version

from movedby.answers import ChoiceAnswer, NoulAnswer, Refusal, ScoreAnswer
from movedby.case import BadCase, Case, Delete, Fact, Replace, validate
from movedby.estimators import Exact, LeaveOneOut, Orders, Stories
from movedby.judges import Decisions, Function, Judge, Kairos, Price, TypeSafe
from movedby.result import Err, Ok, Result
from movedby.run import Budget, Explanation, Quote, explain
from movedby.target import Choice, Expected, Gap, Loss, P, Policy

try:
    __version__ = version("movedby")
except PackageNotFoundError:  # a source tree that was never installed
    __version__ = "0+unknown"

__all__ = [
    "BadCase",
    "Budget",
    "Case",
    "Choice",
    "ChoiceAnswer",
    "Decisions",
    "Delete",
    "Err",
    "Exact",
    "Expected",
    "Explanation",
    "Fact",
    "Function",
    "Gap",
    "Judge",
    "Kairos",
    "LeaveOneOut",
    "Loss",
    "NoulAnswer",
    "Ok",
    "Orders",
    "P",
    "Policy",
    "Price",
    "Quote",
    "Refusal",
    "Replace",
    "Result",
    "ScoreAnswer",
    "Stories",
    "TypeSafe",
    "__version__",
    "explain",
    "validate",
]
