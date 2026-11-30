"""The ledger: an append-only JSONL file, one row per call, written the moment the call returns.

A row carries the request's key (the SHA-256 of its canonical body plus the repeat index),
the judge, the served model, the coalition, the shuffle seed and repeat index, the answers
(encoded), the usage, the milliseconds, and the error (`None` for an answer). A failed call
is a row too, so every row counts against a cap, and a second start asks only what has no
answer. A row is never rewritten.

The one repair: a last line without its newline is a write that was cut off (a kill, a full
disk). It holds no row, so `load` skips it and the next `append` removes it before writing.
Any other line that is not a row with a key is an error naming the line: the ledger holds
paid answers, and guessing around damage in the middle of it would hide that.
"""

import json
import os
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from movedby.result import Err, Ok, Result


def load(path: Path) -> Result[list[dict], str]:
    """Every row, in the order written; a missing file is an empty ledger."""
    path = Path(path)
    if not path.exists():
        return Ok([])
    try:
        data = path.read_bytes()
    except OSError as e:
        return Err(f"{path}: {e}")
    # Split before decoding: a write that stopped inside a character leaves a last line that
    # is no text, and that must cost its own row only, not the paid rows before it.
    lines = data.split(b"\n")
    cut_off = lines.pop()  # what follows the last newline: empty for a whole file
    rows = []
    for n, raw in enumerate(lines, 1):
        try:
            line = raw.decode("utf-8")
        except UnicodeDecodeError:
            return Err(f"{path}, line {n}: not text (invalid UTF-8)")
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            return Err(f"{path}, line {n}: not a JSON row ({e.msg})")
        if not isinstance(row, dict) or not isinstance(row.get("key"), str):
            return Err(f"{path}, line {n}: not a ledger row (a JSON object with a key)")
        rows.append(row)
    if cut_off.strip():
        try:  # a whole row that only lacks its newline still counts
            row = json.loads(cut_off.decode("utf-8"))
            if isinstance(row, dict) and isinstance(row.get("key"), str):
                rows.append(row)
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
    return Ok(rows)


def mend(path: Path) -> None:
    """Make the file end on a newline: finish a whole last row, drop one that was cut off."""
    with path.open("rb+") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        if size == 0:
            return
        f.seek(size - 1)
        if f.read(1) == b"\n":
            return
        f.seek(0)
        data = f.read()
        start = data.rfind(b"\n") + 1
        try:
            json.loads(data[start:])
        except ValueError:
            f.truncate(start)  # a cut-off write: no row
        else:
            f.write(b"\n")  # a whole row: give it its newline


def append(path: Path, row: Mapping) -> Result[None, str]:
    """One row at the end of the file, in one write, on disk before returning."""
    path = Path(path)
    line = json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            mend(path)
        with path.open("a") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
    except OSError as e:
        return Err(f"{path}: {e}")
    return Ok(None)


def answered(rows: Iterable[Mapping]) -> dict[str, Mapping]:
    """Key -> the last row that holds an answer."""
    return {r["key"]: r for r in rows if r.get("error") is None}


def failed(rows: Iterable[Mapping]) -> dict[str, Mapping]:
    """Key -> the last failed row, for keys that never got an answer."""
    rows = list(rows)
    good = answered(rows)
    return {r["key"]: r for r in rows if r.get("error") is not None and r["key"] not in good}


def todo(keys: Iterable[str], rows: Sequence[Mapping], retry_failed: bool = False) -> list[str]:
    """The keys still to ask, in order: no answer yet, and by default not failed before either."""
    good, bad = answered(rows), failed(rows)
    out, seen = [], set()
    for k in keys:
        if k in seen or k in good or (k in bad and not retry_failed):
            continue
        seen.add(k)
        out.append(k)
    return out


def spent(rows: Iterable[Mapping]) -> int:
    """Every call made, failed ones included."""
    return sum(1 for _ in rows)
