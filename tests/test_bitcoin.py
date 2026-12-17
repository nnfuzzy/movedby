"""Round two of the tutorial: bitcoin, read by two versions of Jev, Decisions and Kairos.

Sockets are disabled here, so nothing in this file can reach a provider.
"""

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

from movedby import Explanation
from movedby.case import validate
from movedby.result import Ok
from movedby.run import Quote
from movedby.target import Choice

TUTORIAL = Path(__file__).parent.parent / "tutorial"
DATA = TUTORIAL / "data" / "bitcoin-2026-12-17.json"
SETTLED = {
    "nvidia-2026-11-25.json": {"date": "2026-12-03", "close": 150.57, "change_pct": 0.9, "direction": "flat"},
    "gold-2026-12-02.json": {"date": "2026-12-10", "close": 3682.59, "change_pct": 1.8, "direction": "flat"},
}


def load(tmp_path, monkeypatch, shipped: bool):
    spec = importlib.util.spec_from_file_location("bitcoin_tutorial", TUTORIAL / "bitcoin.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    ledger = tmp_path / "bitcoin.ledger.jsonl"
    if shipped:
        shutil.copy(TUTORIAL / "bitcoin.ledger.jsonl", ledger)
    monkeypatch.setattr(module, "LEDGER", ledger)
    return module


@pytest.fixture
def bitcoin(tmp_path, monkeypatch):
    """The tutorial's module on an empty ledger of its own."""
    yield load(tmp_path, monkeypatch, shipped=False)
    sys.modules.pop("bitcoin_tutorial", None)


@pytest.fixture
def paid(tmp_path, monkeypatch):
    """The tutorial's module on a copy of the shipped ledger, so that no test can change the shipped one."""
    yield load(tmp_path, monkeypatch, shipped=True)
    sys.modules.pop("bitcoin_tutorial", None)


# --- the first round is settled -----------------------------------------------------------


@pytest.mark.parametrize("name", sorted(SETTLED))
def test_both_cases_of_the_first_round_carry_their_outcome_and_where_it_was_read(name):
    data = json.loads((TUTORIAL / "data" / name).read_text())
    outcome = data["outcome"]
    assert {k: outcome[k] for k in SETTLED[name]} == SETTLED[name]
    assert outcome["date"] == data["horizon"]
    assert "Twelve Data" in outcome["source"] and "2026-12-17" in outcome["source"]


# --- the data -----------------------------------------------------------------------------


def test_no_price_series_ships_and_every_item_names_its_source():
    data = json.loads(DATA.read_text())
    assert "closes" not in data and "outcome" not in data  # asked before the end was known
    assert data["tape"].startswith("Bitcoin (BTC/USD) closed at $") and data["last_close"] in data["tape"]
    assert "Twelve Data" in data["note"]
    assert all(n["source"].startswith("https://") for n in data["news"])
    assert all(n["date"] <= data["as_of"] for n in data["news"])  # nothing from after the day of the case
    assert len({n["id"] for n in data["news"]}) == len(data["news"]) == 10
    assert data["as_of"] < data["horizon"]


def test_the_case_has_ten_news_items_newest_first_and_the_tape(bitcoin):
    c = bitcoin.case()
    assert c.players == ("etf-out", "liquidations", "retail", "coinbase", "strategy", "williams", "dollar",
                         "bitfinex", "fed-hike", "nsa", "tape")
    assert [n["date"] for n in c.state["news"]] == sorted((n["date"] for n in c.state["news"]), reverse=True)
    assert set(c.state["news"][0]) == {"date", "text"}  # a judge is not sent ids or sources
    assert isinstance(validate(c), Ok)


def test_the_band_of_the_question_is_the_one_the_data_names(bitcoin):
    criteria = bitcoin.case().questions["direction"]["criteria"]
    assert set(criteria) == {"fall", "flat", "rise"}
    assert all("5%" in says for says in criteria.values())


def test_the_two_versions_of_jev_are_pinned_by_name_and_never_share_a_request(bitcoin):
    new, old = bitcoin.new(), bitcoin.old()
    assert (new.model, old.model) == ("jev-1.16.0", "jev-1.14.0")
    assert not set(bitcoin.keys(new)) & set(bitcoin.keys(old))


@pytest.mark.parametrize("name", ["jev-1.16", "jev-1.14", "decisions", "kairos"])
def test_without_pay_every_judge_is_a_quote(bitcoin, name):
    match bitcoin.run(bitcoin.JUDGES[name]()):
        case Ok(Quote() as q):
            assert q.calls == (22 if name == "kairos" else 185) and q.cached == 0
        case other:
            pytest.fail(f"expected a quote, got {other}")


def test_the_case_file_is_the_case_for_the_new_version(bitcoin):
    shipped = json.loads((TUTORIAL / "bitcoin-jev.json").read_text())
    assert shipped == json.loads(json.dumps(bitcoin.case_file()))
    assert shipped["judge"] == {"kind": "jev", "model": "jev-1.16.0"}


# --- what the judges answered on 2026-12-17 -----------------------------------------------

FULL = {  # p(fall), p(flat), p(rise) on the full state
    "jev-1.16": (0.59, 0.34, 0.07),
    "jev-1.14": (0.32, 0.59, 0.09),
    "decisions": (0.12, 0.88, 0.00),
    "kairos": (0.34, 0.36, 0.30),
}


@pytest.mark.parametrize("name", sorted(FULL))
def test_every_answer_is_in_the_shipped_ledger_and_the_forecast_is_the_recorded_one(paid, name):
    for option, wanted in zip(("fall", "flat", "rise"), FULL[name], strict=True):
        match paid.run(paid.JUDGES[name](), target=Choice("direction", option)):
            case Ok(Explanation() as ex):
                assert ex.quote.calls == 0
                assert abs(ex.attribution.full - wanted) <= 0.005, (name, option, ex.attribution.full)
            case other:
                pytest.fail(f"{name}: expected an explanation from the ledger, got {other}")


def test_each_version_of_jev_was_served_as_itself(paid):
    assert paid.run(paid.new()).value.models == ("jev-1.16.0",)
    assert paid.run(paid.old()).value.models == ("jev-1.14.0",)


def test_the_tape_pushes_the_new_version_toward_a_fall_and_holds_the_old_one_back(paid):
    new = dict(paid.run(paid.new()).value.attribution.values)
    old = dict(paid.run(paid.old()).value.attribution.values)
    assert new["tape"] > 0.05 and old["tape"] < -0.05


def test_both_versions_name_the_outflows_and_the_liquidations(paid):
    for judge in (paid.new(), paid.old()):
        carried = {k for k, _ in paid.run(judge).value.reading.carries}
        assert {"etf-out", "liquidations"} <= carried


def test_with_the_shipped_ledger_the_script_asks_nothing(paid, capsys):
    assert paid.main([]) == 0
    out = capsys.readouterr().out
    assert "not paid yet" not in out and out.count("0 calls this run") == 4


def test_a_judge_that_is_not_one_of_the_four_is_refused(bitcoin, capsys):
    assert bitcoin.main(["--judge", "oracle"]) == 2
    assert "--judge takes one of" in capsys.readouterr().out


# --- the first round's NVIDIA case, asked again on the new version ---------------------------


def test_the_nvidia_case_on_the_new_version_is_answered_from_its_own_shipped_ledger(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("nvidia_again", TUTORIAL / "nvidia.py")
    assert spec is not None
    assert spec.loader is not None
    nvidia = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = nvidia
    spec.loader.exec_module(nvidia)
    ledger = tmp_path / "nvidia.jev-1.16.ledger.jsonl"
    shutil.copy(TUTORIAL / "nvidia.jev-1.16.ledger.jsonl", ledger)
    monkeypatch.setattr(nvidia, "LEDGER", ledger)
    try:
        from movedby.judges import TypeSafe

        match nvidia.run(TypeSafe(model="jev-1.16.0")):
            case Ok(Explanation() as ex):
                assert ex.quote.calls == 0 and ex.models == ("jev-1.16.0",)
                assert abs(ex.attribution.none - 0.20) <= 0.005 and abs(ex.attribution.full - 0.64) <= 0.005
                assert ex.attribution.values["tape"] > 0.05  # it was -0.07 on jev-1.14.0
                assert {k for k, _ in ex.reading.carries} == {"n1", "tape", "n9", "n8"}
            case other:
                pytest.fail(f"expected an explanation from the ledger, got {other}")
    finally:
        sys.modules.pop(spec.name, None)
