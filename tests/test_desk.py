"""The desk reads a paid ledger and never calls, and the core never loads Qt.

Nothing in this file needs Qt: what the window shows is built by `movedby.desk.model` as
plain values, and these tests hold those values to the library's own report. The window
itself is in `test_desk_window.py`.
"""

import json
import os
import subprocess
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest
from desk_cases import SHIPPED, TUTORIAL, shipped, tutorial

from movedby.answers import NoulAnswer
from movedby.case import Case, Delete, Fact
from movedby.casefile import load
from movedby.cli import main
from movedby.desk import facts, head, ledger, options, read
from movedby.desk.model import FACT_COLUMNS, LEDGER_COLUMNS
from movedby.estimators import Exact
from movedby.judges import Function
from movedby.ledger import load as load_ledger
from movedby.report import as_json, floors_caption, quote_text, what_set_the_line
from movedby.result import Err, Ok
from movedby.run import Explanation, Quote, explain
from movedby.target import Choice, Loss, P

ROOT = Path(__file__).parent.parent
QT = ("PySide6", "shiboken6", "PyQt6", "PyQt5", "PySide2")


def library(spec, target=None):
    """What the library says about the same case, asked directly."""
    return explain(spec.judge, spec.case, target or spec.target, spec.estimator, ledger=spec.ledger,
                   line=spec.line, budget=spec.budget, repeats=spec.repeats, shuffles=spec.shuffles,
                   monotone=spec.monotone, noise_sd=spec.noise_sd)


def explained(spec, target=None) -> Explanation:
    match library(spec, target):
        case Ok(Explanation() as ex):
            return ex
        case other:
            raise AssertionError(other)


# --- C2: the desk reads and never calls ---------------------------------------------------


@pytest.mark.parametrize(("which", "judge"), SHIPPED)
def test_every_number_is_the_reports_and_the_judge_is_never_asked(which, judge, tmp_path):
    spec = shipped(which, judge, tmp_path)
    before = spec.ledger.read_bytes()
    view = read(spec)
    assert view.problem is None
    assert view.left == 0
    assert view.report == as_json(explained(spec), spec.case)
    assert view.explanation == explained(spec)
    assert spec.judge.asked == []
    assert spec.ledger.read_bytes() == before


@pytest.mark.parametrize(("which", "judge"), SHIPPED)
def test_switching_the_target_gives_that_targets_report(which, judge, tmp_path):
    spec = shipped(which, judge, tmp_path)
    before = spec.ledger.read_bytes()
    choices = options(spec)
    assert choices == tuple(Choice("direction", o) for o in ("fall", "flat", "rise"))
    for target in choices:
        view = read(spec, target)
        assert view.target == target
        assert view.report == as_json(explained(spec, target), spec.case)
    assert spec.judge.asked == []
    assert spec.ledger.read_bytes() == before


def test_the_switch_offers_a_bare_choice_its_options_and_any_other_target_itself(tmp_path):
    spec = shipped("nvidia", "jev", tmp_path)
    scored = Loss(Choice("direction", "fall"), 1.0)
    assert options(replace(spec, target=scored)) == (scored,)
    assert options(replace(spec, target=P("direction"))) == (P("direction"),)
    named = (Choice("direction", "rise"), scored)
    assert options(spec, named) == named


def test_the_rows_are_the_plans_own_in_the_files_order(tmp_path):
    spec = shipped("gold", "jev", tmp_path)
    gold = tutorial("gold")
    wanted = set(gold.keys(spec.judge, "live"))
    file_rows = load_ledger(spec.ledger).value
    view = read(spec)
    assert view.of == len(file_rows) == 612  # 550 of Jev and Decisions, 62 of Kairos
    assert list(view.rows) == [r for r in file_rows if r["key"] in wanted]
    assert 0 < len(view.rows) < view.of
    assert {r["judge"] for r in view.rows} == {"jev"}


def test_a_ledger_with_answers_missing_shows_the_quote_and_no_reading(tmp_path):
    spec = shipped("nvidia", "jev", tmp_path)
    lines = spec.ledger.read_bytes().splitlines(keepends=True)
    spec.ledger.write_bytes(b"".join(lines[:50]))  # the first fifty answers, of 177
    before = spec.ledger.read_bytes()
    view = read(spec)
    match library(spec):
        case Ok(Quote() as q):
            pass
        case other:
            raise AssertionError(other)
    assert view.bill == quote_text(q)
    assert view.left == q.calls > 0
    assert view.report is None
    assert view.explanation is None
    assert view.problem is None
    assert facts(view) == ()
    assert spec.judge.asked == []
    assert spec.ledger.read_bytes() == before


def test_a_ledger_that_cannot_be_read_is_said_and_not_raised(tmp_path):
    spec = shipped("nvidia", "jev", tmp_path)
    lines = spec.ledger.read_bytes().splitlines(keepends=True)
    spec.ledger.write_bytes(lines[0] + b"not a row\n" + b"".join(lines[1:]))
    view = read(spec)
    assert view.report is None
    assert view.rows == ()
    assert view.problem is not None
    assert "line 2" in view.problem


def test_the_bill_of_a_paid_ledger_is_the_librarys_sentence(tmp_path):
    spec = shipped("nvidia", "decisions", tmp_path)
    view = read(spec)
    assert view.bill == quote_text(explained(spec).quote)
    assert view.bill.startswith("0 new calls")


# --- the head, the facts and the ledger as rows of words ------------------------------------


@pytest.mark.parametrize(("which", "judge", "day", "served"), [
    ("nvidia", "jev", "2026-11-26", "jev-1.14.0"),
    ("gold", "decisions", "2026-12-04", "gpt-6-luna"),
])
def test_the_head_says_who_was_asked_what_and_when(which, judge, day, served, tmp_path):
    spec = shipped(which, judge, tmp_path)
    view = read(spec)
    said = dict(head(view))
    assert said["question"] == view.report["target"] == view.title
    assert said["judge"] == judge
    assert said["served"] == served
    assert said["answered"] == day
    assert said["reading"] == view.report["reading"]["word"]
    ends = view.report["ends"]
    assert said["from no fact to every fact"] == f"{ends['none']:.2f} → {ends['full']:.2f}"


def number(shown: str) -> float | None:
    return float(shown) if shown else None


@pytest.mark.parametrize(("which", "judge"), SHIPPED)
def test_the_facts_table_holds_the_reports_numbers_largest_first(which, judge, tmp_path):
    view = read(shipped(which, judge, tmp_path))
    rows = facts(view)
    assert len(FACT_COLUMNS) == 6
    assert {len(row) for row in rows} == {6}
    told = view.report["facts"]
    assert [row[0] for row in rows] == sorted(told, key=lambda k: -abs(told[k]["value"] or 0.0))
    for name, value, loo, halves, mark, says in rows:
        fact = told[name]
        assert number(value) == (None if fact["value"] is None else round(fact["value"], 3))
        assert number(loo) == round(fact["loo"], 3)
        assert [float(x) for x in halves.split(" / ")] == [round(x, 2) for x in fact["halves"]]
        assert mark == fact["mark"]
        assert says == fact["says"]


def test_stories_follow_the_facts(tmp_path):
    gold = tutorial("gold")
    base = shipped("gold", "jev", tmp_path)
    case, estimator = gold.plan(base.judge, "the banks as one voice")
    view = read(replace(base, case=case, estimator=estimator))
    assert view.report["stories"]
    rows = facts(view)
    tail = rows[len(view.report["facts"]):]
    assert [row[0] for row in tail] == list(view.report["stories"])
    assert [float(row[1]) for row in tail] == [round(v, 3) for v in view.report["stories"].values()]


def test_the_ledger_table_says_what_each_row_was_and_answered(tmp_path):
    spec = shipped("nvidia", "jev", tmp_path)
    view = read(spec)
    rows = ledger(view)
    assert len(rows) == len(view.rows)
    assert {len(row) for row in rows} == {len(LEDGER_COLUMNS)} == {8}
    floors = view.report["floors"]
    as_sent = [row for row in rows if row[2] == "every fact" and row[3] == "as sent"]
    assert sorted(float(row[5]) for row in as_sent) == sorted(round(x, 3) for x in floors["repeats"])
    reordered = [row for row in rows if row[3] != "as sent"]
    assert sorted(float(row[5]) for row in reordered) == sorted(round(x, 3) for x in floors["shuffles"])
    assert {row[2] for row in reordered} == {"every fact"}
    none = [row for row in rows if row[2] == "no fact"]
    assert [float(row[5]) for row in none] == [round(view.report["ends"]["none"], 3)]
    assert [row[0] for row in rows] == [r["at"] for r in view.rows]
    assert any(row[2] == "all but n7" for row in rows)


# --- the floors as a picture ------------------------------------------------------------------


def dots(fig, label):
    (found,) = [c for c in fig.axes[0].collections if c.get_label() == label]
    return [float(x) for x, _ in found.get_offsets()]


@pytest.mark.parametrize(("which", "judge"), SHIPPED)
def test_the_strip_places_each_answer_where_the_report_has_it(which, judge, tmp_path):
    pytest.importorskip("matplotlib")
    from matplotlib.colors import to_hex

    from movedby.desk.strip import strip
    from movedby.theme import HOUSE

    view = read(shipped(which, judge, tmp_path))
    ex, floors = view.explanation, view.report["floors"]
    fig = strip(ex, scale=(0.0, 1.0))
    ax = fig.axes[0]
    assert dots(fig, "_repeats") == pytest.approx(floors["repeats"])
    assert dots(fig, "_orders") == pytest.approx(floors["shuffles"])
    (band,) = [p for p in ax.patches if p.get_label() == "_band"]
    assert band.get_x() == pytest.approx(ex.floors.full - ex.reading.line)
    assert band.get_width() == pytest.approx(2 * ex.reading.line)
    assert to_hex(band.get_facecolor()) == HOUSE.ground
    assert ax.get_xlim() == (0.0, 1.0)
    colours = {to_hex(c) for coll in ax.collections for c in (*coll.get_facecolors(), *coll.get_edgecolors())}
    assert HOUSE.accent not in colours  # the accent is kept for the facts a reading names
    words = " ".join(" ".join(t.get_text().split()) for t in fig.texts)
    assert floors_caption(ex) in words


def test_the_floors_caption_counts_the_answers_and_says_what_set_the_line(tmp_path):
    ex = read(shipped("gold", "decisions", tmp_path)).explanation
    f = ex.floors
    said = floors_caption(ex)
    assert said.startswith(f"The same request {len(f.repeats)} times: the answers lie within {f.repeat_spread:.2f}.")
    assert f"The same facts in {len(f.shuffles)} other orders: the answer moves by up to {f.order_floor:.2f}." in said
    assert said.endswith(what_set_the_line(ex))


def test_a_reading_with_one_request_and_no_other_order_says_so(tmp_path):
    def judge(state, questions):
        return {"against": NoulAnswer(0.2 + 0.2 * len(state["headlines"]))}

    case = Case({"headlines": ["a", "b"]}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(2)),
                {"against": {"type": "noul"}})
    ex = explain(Function(judge), case, P("against"), Exact(), ledger=tmp_path / "l.jsonl", line=0.05, pay=True,
                 repeats=1, shuffles=0).value
    said = floors_caption(ex)
    assert "The request was asked once." in said
    assert "No other order was asked." in said


# --- the NVIDIA case as a case file, so `movedby desk` opens it -----------------------------


@pytest.mark.parametrize("kind", ["jev", "decisions"])
def test_the_shipped_case_file_is_the_tutorials_case_and_its_ledger_answers_it(kind, tmp_path):
    nvidia = tutorial("nvidia")
    path = TUTORIAL / f"nvidia-{kind}.json"
    assert json.loads(path.read_text()) == nvidia.case_file(kind)
    match load(path):
        case Ok(spec):
            pass
        case Err(bad):
            raise AssertionError(bad)
    assert spec.case == nvidia.case()
    assert (spec.target, spec.estimator, spec.repeats, spec.line) == (nvidia.TARGET, nvidia.ORDERS,
                                                                      nvidia.PAID_REPEATS, 0.05)
    assert spec.ledger == nvidia.LEDGER
    before = spec.ledger.read_bytes()
    view = read(spec)
    assert view.left == 0
    assert view.report == read(shipped("nvidia", kind, tmp_path)).report
    assert spec.ledger.read_bytes() == before


# --- C5: the core stays the core ---------------------------------------------------------------

PROBE = """
import sys
import movedby
from movedby.cli import main
code = main(["plan", sys.argv[1]])
import movedby.desk
loaded = sorted({m.split(".")[0] for m in sys.modules} & {"matplotlib", *sys.argv[2:]})
print(loaded)
sys.exit(1 if loaded or code else 0)
"""


def test_neither_import_nor_plan_nor_the_desks_model_loads_qt_or_matplotlib(tmp_path):
    case = tmp_path / "case.json"
    case.write_text(json.dumps({
        "judge": {"kind": "function", "ref": "cli_judges:against"},
        "state": {"headlines": ["Yields rise", "Fed holds"]},
        "list_facts": [{"path": ["headlines"], "prefix": "h"}],
        "questions": {"against": {"type": "noul", "instructions": "Does a headline push against?"}},
        "target": {"p": "against"}, "estimator": "exact", "line": 0.05,
    }))
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).parent)}
    done = subprocess.run([sys.executable, "-c", PROBE, str(case), *QT], env=env, capture_output=True,
                          text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip().endswith("[]")


def names(requirements):
    return {r.split(">")[0].split("=")[0].split("<")[0].strip().lower() for r in requirements}


def test_the_core_needs_httpx_and_numpy_and_qt_comes_only_with_the_extra():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert names(project["dependencies"]) == {"httpx", "numpy"}
    extras = project["optional-dependencies"]
    assert names(extras["desk"]) == {"pyside6-essentials", "matplotlib"}
    assert names(extras["plot"]) == {"matplotlib"}


# --- the command ---------------------------------------------------------------------------------


def test_movedby_desk_without_the_extra_says_which_one_to_install(tmp_path, monkeypatch, capsys):
    for name in [m for m in sys.modules if m.split(".")[0] in QT or m == "movedby.desk.window"]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, "PySide6", None)  # importing it now fails, as on a machine without it
    code = main(["desk", str(TUTORIAL / "nvidia-jev.json")])
    assert code == 1
    assert 'pip install "movedby[desk]"' in capsys.readouterr().err


def test_movedby_desk_on_a_bad_case_file_says_the_problems_and_opens_nothing(tmp_path, capsys):
    path = tmp_path / "case.json"
    path.write_text("{}")
    assert main(["desk", str(path)]) == 1
    assert "the case has problems" in capsys.readouterr().err
