"""The playground: one state and one question put to several judges, and the window over it.

    movedby compare CASE.json            one state and one question, put to several judges side by side
    movedby news fetch | show | keep | state      news into a state: fetched once, saved, ticked, rebuilt from the file
    movedby play [CASE.json]             the window: a state, one question, three judges, the desk a click away
                                         (needs the extra: pip install "movedby[desk]")

`movedby.play.model` (the comparison), `movedby.play.news` (the saved fetch and the state),
`movedby.play.sources` (the four providers) and `movedby.play.draft` (the case while it is put
together) are plain values and load neither Qt nor matplotlib. Qt is loaded by `show`, and only there.
"""

from pathlib import Path

from movedby.judges import Limits
from movedby.play.draft import Draft, blank, opened
from movedby.play.model import Row, as_json, cannot, compare, table
from movedby.result import Err, Ok, Result
from movedby.theme import HOUSE, Theme

__all__ = ["Draft", "Limits", "Row", "as_json", "cannot", "compare", "draft_at", "show", "table"]


def draft_at(path: Path | None) -> Result[Draft, str]:
    """The draft `movedby play` opens: an empty case, the file at `path`, or an empty case that will lie there."""
    if path is None:
        return Ok(blank())
    path = Path(path)
    if not path.exists():
        return Ok(Draft(blank().raw, path=path, said=f"{path.name} does not exist yet: it is written with the "
                                                        "first fetch, tick or paid click."))
    return opened(path)


def show(path: Path | None = None, theme: Theme = HOUSE) -> int:
    """Open the playground and stay until it is closed. Opening asks nothing.

    Raises `ImportError` without the `desk` extra: Qt is imported here, and nowhere before.
    Raises `ValueError` when `path` is a file that is neither a state nor a case file.
    """
    match draft_at(path):
        case Err(reason):
            raise ValueError(reason)
        case Ok(draft):
            pass
    from movedby.play.window import run

    return run(draft, theme)
