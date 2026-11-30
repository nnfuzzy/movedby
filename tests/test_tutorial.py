"""The tutorial ships what it needs to run without a key, and no price series.

The judges never read the daily closes: they read one sentence made from them. That sentence
is what ships, with its source named. The closes themselves came through a market-data
vendor's API and are not ours to pass on.
"""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

from movedby import Explanation
from movedby.judges import Decisions, TypeSafe
from movedby.result import Err, Ok

TUTORIAL = Path(__file__).parent.parent / "tutorial"
DATA = TUTORIAL / "data" / "nvidia-2026-11-25.json"


@pytest.fixture
def nvidia(tmp_path, monkeypatch):
    """The tutorial's module, reading a copy of the shipped ledger so that no test can change it."""
    spec = importlib.util.spec_from_file_location("nvidia_tutorial", TUTORIAL / "nvidia.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    copy = tmp_path / "nvidia.ledger.jsonl"
    shutil.copy(module.LEDGER, copy)
    monkeypatch.setattr(module, "LEDGER", copy)
    return module


def test_no_price_series_ships_and_the_tape_is_one_sentence_with_its_source(nvidia):
    data = json.loads(DATA.read_text())
    assert "closes" not in data
    assert not any(isinstance(value, list) and value and "close" in value[0] for value in data.values())
    assert data["tape"].startswith("NVDA closed at $149.30 on 2026-11-25")
    assert "Twelve Data" in data["note"]
    assert nvidia.case().state["tape"] == data["tape"]


@pytest.mark.parametrize("judge", [TypeSafe(), Decisions()], ids=["jev", "decisions"])
def test_every_answer_the_tutorial_needs_is_in_the_shipped_ledger(nvidia, judge):
    # Sockets are disabled here. If the state a judge reads had changed by one byte, its
    # requests would no longer be in the ledger, and this would come back as a quote to pay.
    match nvidia.run(judge):
        case Ok(Explanation() as ex):
            assert ex.quote.calls == 0  # nothing left to ask
            assert ex.quote.cached == nvidia.RECORD[judge.name]["calls"]
        case Ok(quote):
            raise AssertionError(f"the ledger lacks answers: {quote}")
        case Err(problem):
            raise AssertionError(problem)


@pytest.fixture
def kairos(tmp_path, monkeypatch):
    """The Kairos run beside the tutorial, reading a copy of its own shipped ledger."""
    monkeypatch.syspath_prepend(str(TUTORIAL))  # it imports the tutorial's case as its sibling
    spec = importlib.util.spec_from_file_location("kairos_tutorial", TUTORIAL / "kairos.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    copy = tmp_path / "nvidia.kairos.ledger.jsonl"
    shutil.copy(module.LEDGER, copy)
    monkeypatch.setattr(module, "LEDGER", copy)
    yield module
    sys.modules.pop("nvidia", None)


def test_kairos_small_step_is_answered_from_its_shipped_ledger(kairos):
    record = kairos.RECORD
    match kairos.run():
        case Ok(Explanation() as ex):
            assert ex.quote.calls == 0  # nothing left to ask
            assert ex.quote.cached == record["calls"]
            assert ex.models == ("kairos",)
            assert (round(ex.attribution.none, 3), round(ex.attribution.full, 3)) == record["ends"]
            assert round(ex.floors.repeat_spread, 3) == record["repeat_spread"]
            assert round(ex.floors.order_floor, 3) == record["order_floor"]
            assert ex.reading.word == record["word"]
        case Ok(quote):
            raise AssertionError(f"the ledger lacks answers: {quote}")
        case Err(problem):
            raise AssertionError(problem)


def test_kairos_whole_plan_would_pay_only_what_the_small_step_did_not(kairos):
    match kairos.run(full=True):
        case Ok(quote) if not isinstance(quote, Explanation):
            assert (quote.calls, quote.cached) == (157, 20)
        case other:
            raise AssertionError(other)
