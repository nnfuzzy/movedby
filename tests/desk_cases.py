"""What the desk's tests share: the two shipped cases as specs, and a judge that must not be asked."""

import importlib.util
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from movedby.casefile import Spec
from movedby.judges import Decisions, TypeSafe
from movedby.run import REPEATS, Budget

TUTORIAL = Path(__file__).parent.parent / "tutorial"
JUDGES = {"jev": TypeSafe, "decisions": Decisions}
SHIPPED = [("nvidia", "jev"), ("nvidia", "decisions"), ("gold", "jev"), ("gold", "decisions")]


def tutorial(name: str):
    """A tutorial's module, loaded from its file."""
    found = importlib.util.spec_from_file_location(f"{name}_for_the_desk", TUTORIAL / f"{name}.py")
    assert found is not None
    assert found.loader is not None
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


@dataclass(frozen=True)
class Sealed:
    """A judge that builds its requests as the real one does, and fails the test when it is sent one."""

    inner: object
    asked: list = field(default_factory=list)

    @property
    def name(self):
        return self.inner.name

    @property
    def price(self):
        return self.inner.price

    @property
    def limits(self):
        return getattr(self.inner, "limits", None)  # what one request may hold is the inner judge's

    def request(self, state, questions):
        return self.inner.request(state, questions)

    def send(self, request):
        self.asked.append(request)
        raise AssertionError("the desk asked the judge")

    def parse(self, body):
        return self.inner.parse(body)


def shipped(which: str, judge: str, tmp_path: Path) -> Spec:
    """A shipped case as the tutorial runs it, on a copy of its ledger and with a sealed judge."""
    module = tutorial(which)
    copy = tmp_path / module.LEDGER.name
    shutil.copy(module.LEDGER, copy)
    repeats = module.PAID_REPEATS if which == "nvidia" else REPEATS
    return Spec(judge=Sealed(JUDGES[judge]()), case=module.case(), target=module.TARGET, estimator=module.ORDERS,
                line=0.05, monotone=False, repeats=repeats, shuffles=5, noise_sd=None, budget=Budget(usd=0.25),
                ledger=copy)
