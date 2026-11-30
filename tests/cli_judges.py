"""Judges a case file can name as `{"kind": "function", "ref": "cli_judges:..."}` in the tests."""

from movedby.answers import NoulAnswer

WEIGHT = {"Yields rise": 0.35, "Fed holds": -0.05, "Bonds slide": 0.25, "Tech rallies": 0.0}


def against(state, questions):
    """An "at least one headline argues against" judge: the largest weight of the headlines shown."""
    heads = state["headlines"]
    return {"against": NoulAnswer(0.1 + max((WEIGHT[h] for h in heads), default=0.0))}
