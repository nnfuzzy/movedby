"""The README's picture of the playground, drawn from an invented fetch and three rules. No judge or provider is asked.

    uv run python tools/play_picture.py docs/play.png        # the first tab: the state and the news
    uv run python tools/play_picture.py docs/play-question.png 1   # the second: the question
    uv run python tools/play_picture.py docs/play-dusk.png 0 dusk  # the first tab in the dark theme

The news is made up (`tests/play_cases.py`), and the three judges are Python rules with fixed
answers, named as rules: no vendor's model answered anything in this picture. It shows the
window after "Ask once" and "The floors".
"""

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent.parent / "tests"))

from play_cases import FETCH  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from movedby.answers import ChoiceAnswer  # noqa: E402
from movedby.judges import Function  # noqa: E402
from movedby.play import draft as drafts  # noqa: E402
from movedby.play.window import Play  # noqa: E402
from movedby.theme import HOUSE, THEMES, Theme  # noqa: E402

LEAN = {"rule-a": (0.55, 0.30, 0.15), "rule-b": (0.35, 0.45, 0.20), "rule-c": (0.60, 0.25, 0.15)}
TAPE = '{"tape": "An invented asset closed at 100.00, 4.0% lower that day."}'
CRITERIA = "fall: closes more than 3% lower\nflat: closes within 3% either way\nrise: closes more than 3% higher"


def rule(name: str) -> Function:
    """A judge with a fixed lean that moves a little with the number of news items and with their order."""
    fall, flat, rise = LEAN[name]

    def answer(state, questions):
        items = state.get("news", [])
        nudge = 0.02 * len(items) + (0.03 if items and items[0]["title"].endswith("1") else 0.0)
        probabilities = {"fall": fall + nudge, "flat": flat - nudge / 2, "rise": rise - nudge / 2}
        return {name: ChoiceAnswer(probabilities=probabilities, choice="fall") for name in questions}

    return Function(answer, name=name, version="picture")


def main(out: Path, tab: int = 0, theme: Theme = HOUSE) -> int:
    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as folder:
        draft = drafts.taken(drafts.blank(), TAPE).value
        draft = drafts.fetched(draft, FETCH).value
        draft = drafts.asked(draft, "direction", "choice",
                             "Where does the asset close five trading days later, compared with the close in `tape`?",
                             CRITERIA, "fall").value
        draft = drafts.moved(draft, Path(folder) / "case.json").value
        window = Play(draft, theme, judges={name: rule(name) for name in LEAN})
        for pay in (window.once_button, window.floors_button):
            pay.click()
            end = time.monotonic() + 30
            while window.running and time.monotonic() < end:
                app.processEvents()
                time.sleep(0.005)
        window.place.setText("The case: ~/cases/invented/case.json")
        window.show()
        window.resize(1280, 800)
        window.pages.setCurrentIndex(tab)
        app.processEvents()
        window.grab().save(str(out))
        window.close()
    print(f"{out}: written")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0,
                  THEMES[sys.argv[3]] if len(sys.argv) > 3 else HOUSE))
