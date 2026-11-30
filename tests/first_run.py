"""The README's first run, as a script: no key, no network, a temporary ledger.

CI runs it against the built wheel alone in a fresh environment, so the first thing a
reader types is known to work from an install. It checks the README's own claim:
"Bonds slide" carries 0.13 by Shapley value and 0.00 by leave-one-out.
"""

import tempfile
from pathlib import Path

from movedby import Case, Delete, Exact, Fact, Function, NoulAnswer, P, explain
from movedby.report import text

heads = ["Yields rise", "Fed holds", "Bonds slide", "Tech rallies"]
question = {"type": "noul", "instructions": "Does at least one headline push the trade the other way?"}
case = Case({"headlines": heads},
            tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(len(heads))),
            {"against": question})


def judge(state, questions):  # "at least one": the strongest headline counts
    weight = {"Yields rise": 0.35, "Fed holds": -0.05, "Bonds slide": 0.25, "Tech rallies": 0.0}
    return {"against": NoulAnswer(0.1 + max((weight[h] for h in state["headlines"]), default=0.0))}


with tempfile.TemporaryDirectory() as folder:
    ex = explain(Function(judge), case, P("against"), Exact(), ledger=Path(folder) / "first.jsonl",
                 line=0.05, pay=True, monotone=True).value

print(text(ex, case))
bonds = ex.attribution.values["h2"]
alone = ex.attribution.loo["h2"]
assert round(bonds, 2) == 0.13, bonds
assert round(alone, 2) == 0.00, alone
assert abs(sum(ex.attribution.values.values()) - (ex.attribution.full - ex.attribution.none)) < 1e-9
print("first run: ok")
