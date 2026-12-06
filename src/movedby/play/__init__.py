"""The playground's parts that need no window.

    movedby compare CASE.json            one state and one question, put to several judges side by side
    movedby news fetch | show | keep | state      news into a state: fetched once, saved, ticked, rebuilt from the file

`movedby.play.model` (the comparison), `movedby.play.news` (the saved fetch and the state) and
`movedby.play.sources` (the four providers) are plain values and load neither Qt nor matplotlib.
"""

from movedby.judges import Limits
from movedby.play.model import Row, as_json, cannot, compare, table

__all__ = ["Limits", "Row", "as_json", "cannot", "compare", "table"]
