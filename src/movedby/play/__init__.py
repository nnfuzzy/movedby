"""The playground's parts that need no window.

    movedby compare CASE.json            one state and one question, put to several judges side by side

`movedby.play.model` is plain values and loads neither Qt nor matplotlib.
"""

from movedby.play.model import Limits, Row, as_json, cannot, compare, table

__all__ = ["Limits", "Row", "as_json", "cannot", "compare", "table"]
