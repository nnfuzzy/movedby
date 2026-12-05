"""Draws the desk as a picture, from a shipped ledger: no screen, no key, nothing called.

    uv run python tools/desk_picture.py OUT.png [nvidia|gold] [jev|decisions]

The whole page is drawn, not only what a screen would show of it. It is drawn with the
fonts this machine has; the theme names the ones it would rather use.
"""

import os
import sys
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


def main(out: Path, which: str = "nvidia", judge: str = "jev") -> int:
    module = __import__(which)
    repeats = module.PAID_REPEATS if which == "nvidia" else REPEATS
    spec = Spec(judge=JUDGES[judge](), case=module.case(), target=module.TARGET, estimator=module.ORDERS,
                line=0.05, monotone=False, repeats=repeats, shuffles=5, noise_sd=None, budget=Budget(),
                ledger=module.LEDGER)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    desk = Desk(spec)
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
    raise SystemExit(main(Path(sys.argv[1]), *sys.argv[2:4]))
