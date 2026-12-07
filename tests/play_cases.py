"""What the playground's tests share: an invented fetch, a small case, and judges that count their calls.

Every title, host and date here is made up. No fetched news is in the repository.
"""

import threading
import time

from movedby.answers import NoulAnswer
from movedby.judges import Function
from movedby.play.news import Fetch, Item

HEADS = ["a rises", "b falls", "c flat", "d noise"]
WEIGHT = {"a rises": 0.3, "b falls": -0.1, "c flat": 0.0, "d noise": 0.02}
RAW = {
    "judge": {"kind": "jev"},
    "state": {"headlines": HEADS},
    "list_facts": [{"path": ["headlines"], "prefix": "h"}],
    "questions": {"yes": {"type": "noul", "instructions": "Does it rise?"}},
    "target": {"p": "yes"},
    "estimator": "loo",
    "line": 0.05,
}
ONCE, FLOORS = 1, 10  # calls a judge: the state with every fact; that with four repeats and five other orders


def item(n: int, published: str, dated_by: str = "provider", kept: bool = True) -> Item:
    return Item(title=f"Invented headline {n}", snippet=f"Invented snippet {n}.", source="example.org",
                url=f"https://example.org/story-{n}", published=published, dated_by=dated_by, kept=kept)


FETCH = Fetch(provider="hn", query="invented query", start="2026-01-01", end="2026-01-07", as_of="2026-01-07",
              fetched_at="2026-01-08T09:00:00Z",
              items=(item(1, "2026-01-05"), item(2, "2026-01-06"), item(3, "2026-01-09", kept=False),
                     item(4, "unknown", "unknown")),
              returned=4)


class Rule:
    """An additive rule as a judge. It counts its calls and can be held, so a test can catch a run under way."""

    def __init__(self, name: str, seconds: float = 0.0):
        self.lock = threading.Lock()
        self.count, self.seconds = 0, seconds
        self.after, self.until = None, None
        self.judge = Function(self.answer, name=name, version="1")

    def hold(self, after: int, until) -> None:
        """Every call past the first `after` waits for `until()`."""
        self.after, self.until = after, until

    def answer(self, state, questions):
        with self.lock:
            self.count += 1
            mine = self.count
        end = time.monotonic() + 20
        while self.after is not None and mine > self.after and not self.until() and time.monotonic() < end:
            time.sleep(0.002)
        time.sleep(self.seconds)
        heads = state.get("headlines", [])
        return {name: NoulAnswer(min(0.99, max(0.01, 0.4 + sum(WEIGHT.get(h, 0.0) for h in heads))))
                for name in questions}


def rules(seconds: float = 0.0) -> dict[str, Rule]:
    return {name: Rule(name, seconds) for name in ("one", "two", "three")}
