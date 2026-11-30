"""The public surface: what `import movedby` gives, and what it must not pull in."""

import subprocess
import sys
from pathlib import Path

import movedby
from movedby import Case, Delete, Exact, Explanation, Fact, Function, NoulAnswer, Ok, P, TypeSafe, explain
from movedby.report import text


def test_everything_in_all_is_there():
    assert all(hasattr(movedby, name) for name in movedby.__all__)
    assert movedby.__version__[0].isdigit()


def test_a_first_run_needs_only_the_top_level_names(tmp_path):
    heads = ["Yields rise", "Fed holds", "Bonds slide"]
    case = Case({"headlines": heads}, tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(3)),
                {"against": {"type": "noul", "instructions": "Does a headline push the other way?"}})

    def judge(state, questions):
        return {"against": NoulAnswer(0.1 + 0.3 * ("Yields rise" in state["headlines"]))}

    match explain(Function(judge), case, P("against"), Exact(), ledger=tmp_path / "first.jsonl", line=0.05,
                  pay=True):
        case Ok(Explanation() as ex):
            assert ex.reading.carries == (("h0", 0.3),) or ex.reading.carries[0][0] == "h0"
            assert "Yields rise" in text(ex, case)
        case other:
            raise AssertionError(other)


def test_the_shipped_judges_are_judges_to_a_type_checker(tmp_path):
    # A frozen dataclass has read-only fields; the protocol must not ask for writable ones.
    snippet = tmp_path / "snippet.py"
    snippet.write_text(
        "from movedby import Decisions, Function, Judge, Kairos, TypeSafe\n"
        "judges: list[Judge] = [TypeSafe(), Kairos(), Decisions(), Function(lambda state, questions: {})]\n"
    )
    done = subprocess.run([sys.executable, "-m", "mypy", str(snippet)], capture_output=True, text=True,
                          cwd=Path(__file__).parent.parent, check=False)
    assert done.returncode == 0, done.stdout


def test_importing_movedby_does_not_import_matplotlib():
    done = subprocess.run([sys.executable, "-c", "import movedby, sys; print('matplotlib' in sys.modules)"],
                          capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "False"
    assert isinstance(TypeSafe().name, str)
