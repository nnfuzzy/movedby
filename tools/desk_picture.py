"""Draws the desk as a picture, from a shipped ledger: no screen, no key, nothing called.

    uv run python tools/desk_picture.py OUT.png [nvidia|gold] [jev|decisions] [ROWS]

The whole page is drawn, not only what a screen would show of it. It is drawn with the
fonts this machine has; the theme names the ones it would rather use.

With ROWS the window is opened to pay (`--pay`) on a copy of the ledger that holds only the
judge's first ROWS answers, so the bill is a button that quotes what is missing. Opening
asks nothing, and nothing is clicked.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tutorial"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from movedby.casefile import Spec  # noqa: E402
from movedby.desk.window import Desk  # noqa: E402
from movedby.judges import Decisions, TypeSafe  # noqa: E402
from movedby.run import REPEATS, Budget  # noqa: E402

JUDGES = {"jev": TypeSafe, "decisions": Decisions}


def first(ledger: Path, judge: str, rows: int) -> Path:
    """A copy of `ledger` with the first `rows` answers of `judge`, under the ledger's own name."""
    mine = [line for line in ledger.read_text().splitlines() if line.strip() and json.loads(line)["judge"] == judge]
    out = Path(tempfile.mkdtemp()) / ledger.name
    out.write_text("\n".join(mine[:rows]) + "\n")
    return out


def main(out: Path, which: str = "nvidia", judge: str = "jev", rows: str = "") -> int:
    module = __import__(which)
    repeats = module.PAID_REPEATS if which == "nvidia" else REPEATS
    asked = JUDGES[judge]()
    ledger = first(module.LEDGER, asked.name, int(rows)) if rows else module.LEDGER
    spec = Spec(judge=asked, case=module.case(), target=module.TARGET, estimator=module.ORDERS,
                line=0.05, monotone=False, repeats=repeats, shuffles=5, noise_sd=None, budget=Budget(),
                ledger=ledger)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    desk = Desk(spec, pay=bool(rows))
    desk.show()
    app.processEvents()
    page = desk.page
    page.resize(page.sizeHint().width(), page.sizeHint().height())
    app.processEvents()
    out.parent.mkdir(parents=True, exist_ok=True)
    if not page.grab().save(str(out)):
        print(f"could not write {out}")
        return 1
    print(f"wrote {out}: {page.width()} x {page.height()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), *sys.argv[2:5]))
