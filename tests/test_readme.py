"""The README is the front page, on GitHub and on PyPI. These tests hold what was promised of it for 0.2.1.

- It opens with "movedby for the impatient": two commands, no code, and the output a reader will see.
- It is short (at most 3,000 words; 0.2.0's had 7,182), and both windows are pictured by line 80.
- What left it went to `docs/`, word for word: every sentence of 0.2.0's README is in the README
  or in `docs/`, or is listed in `tests/golden/readme-0.2.0.dropped.json` with a reason.
- What it names exists: files, commands, links.
"""

import json
import re
import tempfile
from pathlib import Path

from movedby import demo
from movedby.cli import parser

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
DOCS = sorted((ROOT / "docs").glob("*.md"))
OLD = ROOT / "tests" / "golden" / "readme-0.2.0.md"
DROPPED = ROOT / "tests" / "golden" / "readme-0.2.0.dropped.json"
REPO = "https://github.com/nnfuzzy/movedby"
RAW = "https://raw.githubusercontent.com/nnfuzzy/movedby/main/"
IMPATIENT = "movedby for the impatient"
WORDS_MOST = 3000
IMPATIENT_WORDS_MOST = 200
SAID_ONCE = {  # each was said three or four times in 0.2.0's README
    "Kairos's limit of eight questions": r"eight questions|at most 8 questions|at most eight",
    "the install line of the windows": r'pip install "movedby\[desk\]"',
    "that keys are read from the environment": r"read from the environment|reads the process environment",
    "that nothing is paid twice": r"never paid twice|never pays twice|not paid for again",
}


def blocks(text: str) -> list[tuple[str, int, list[str]]]:
    """The fenced blocks of a markdown text: language, the line of the opening fence, the lines inside."""
    found, inside, lang, start, body = [], False, "", 0, []
    for n, line in enumerate(text.split("\n"), 1):
        if line.startswith("```"):
            if inside:
                found.append((lang, start, body))
            else:
                lang, start, body = line[3:].strip(), n, []
            inside = not inside
        elif inside:
            body.append(line)
    return found


def prose(text: str) -> list[tuple[int, str]]:
    """The lines outside fenced blocks, numbered."""
    out, inside = [], False
    for n, line in enumerate(text.split("\n"), 1):
        if line.startswith("```"):
            inside = not inside
        elif not inside:
            out.append((n, line))
    return out


def section(text: str, title: str) -> str:
    """One `## ` section, without its heading."""
    lines = text.split("\n")
    heads = [(n, line[3:]) for n, line in prose(text) if line.startswith("## ")]
    at = next(n for n, name in heads if name == title)
    end = next((n for n, _ in heads if n > at), len(lines) + 1)
    return "\n".join(lines[at:end - 1])


def squeeze(text: str) -> str:
    return " ".join(text.split())


def units(text: str) -> list[str]:
    """A text in the pieces the no-loss check counts: a line of code, a row, a heading, a sentence of prose."""
    out, inside = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            inside = not inside
            continue
        line = squeeze(line)
        if not line:
            continue
        if inside or line.startswith("|") or line.startswith("!["):
            out.append(line)
        elif line.startswith("#"):
            out.append(line.lstrip("#").strip())
        else:
            out.extend(s for s in re.split(r'(?<=[.!?:])\s+(?=[A-Z`"*\[(])', line) if s)
    return out


# --- for the impatient ------------------------------------------------------------------------------


def test_the_first_section_is_for_the_impatient_and_starts_early():
    heads = [(n, line[3:]) for n, line in prose(README.read_text()) if line.startswith("## ")]
    line, title = heads[0]
    assert title == IMPATIENT
    assert line < 25


def test_the_impatient_type_two_commands_and_no_code():
    part = section(README.read_text(), IMPATIENT)
    typed = [line.split("#")[0].strip() for lang, _, body in blocks(part) if lang == "bash" for line in body]
    assert [line for line in typed if line] == ["pip install movedby", "movedby demo"]
    assert not [lang for lang, _, _ in blocks(part) if lang == "python"]


def test_the_impatient_read_at_most_two_hundred_words_around_the_blocks():
    words = sum(len(line.split()) for _, line in prose(section(README.read_text(), IMPATIENT)))
    assert 0 < words <= IMPATIENT_WORDS_MOST, words


def test_the_output_the_readme_shows_is_what_the_command_prints():
    part = section(README.read_text(), IMPATIENT)
    (shown,) = [body for lang, _, body in blocks(part) if lang == "text"]
    with tempfile.TemporaryDirectory() as folder:
        printed = demo.page(demo.explanation(Path(folder) / "demo.jsonl").value)
    assert "\n".join(shown) == printed


def test_the_python_first_run_reads_as_the_demo_does():
    """The block a reader pastes is run as it stands in the README, and gives the demo's reading."""
    part = section(README.read_text(), "The same in Python")
    (code,) = ["\n".join(body) for lang, _, body in blocks(part) if lang == "python"]
    with tempfile.TemporaryDirectory() as folder:
        space: dict = {}
        there = code.replace('Path("first.jsonl")', f'Path({folder!r}) / "first.jsonl"')  # its ledger, out of the way
        assert there != code
        exec(compile(there, "README.md", "exec"), space)
        ours = demo.explanation(Path(folder) / "demo.jsonl").value
    theirs = space["ex"]
    assert theirs.attribution.values == ours.attribution.values and theirs.attribution.loo == ours.attribution.loo
    assert theirs.reading == ours.reading


# --- short, and the windows early -------------------------------------------------------------------


def test_the_readme_is_at_most_three_thousand_words():
    assert len(README.read_text().split()) <= WORDS_MOST


def test_both_windows_are_pictured_by_line_eighty():
    pictured = {name: n for n, line in prose(README.read_text()) for name in ("docs/play.png", "docs/desk.png")
                if line.startswith("![") and name in line}
    assert set(pictured) == {"docs/play.png", "docs/desk.png"}
    assert max(pictured.values()) <= 80, pictured


def test_what_was_said_several_times_is_said_once():
    lines = [line for _, line in prose(README.read_text())]
    lines += [line for lang, _, body in blocks(README.read_text()) if lang != "text" for line in body]
    for what, pattern in SAID_ONCE.items():
        hits = [line for line in lines if re.search(pattern, line)]
        assert len(hits) <= 1, (what, hits)


# --- nothing lost -----------------------------------------------------------------------------------


def test_every_sentence_of_the_old_readme_is_kept_moved_or_dropped_with_a_reason():
    now = squeeze("\n".join(squeeze(u) for path in [README, *DOCS] for u in units(path.read_text())))
    dropped = {entry["text"]: entry["why"] for entry in json.loads(DROPPED.read_text())}
    old = units(OLD.read_text())
    lost = [u for u in old if u not in now and u not in dropped]
    assert not lost, f"{len(lost)} of {len(old)} are neither kept nor listed as dropped, first: {lost[:3]}"
    assert all(why.strip() for why in dropped.values())
    assert not [text for text in dropped if text not in old], "a dropped entry is no sentence of the old README"
    assert not [text for text in dropped if text in now], "listed as dropped, and still there"


# --- what it names exists ---------------------------------------------------------------------------


def test_every_link_is_absolute_and_a_link_into_the_repository_finds_its_file():
    for path in [README, *DOCS]:
        for target in re.findall(r"\]\(([^)\s]+)\)", path.read_text()):
            assert target.startswith("https://"), (path.name, target)  # PyPI resolves no relative link
            for prefix in (f"{REPO}/blob/main/", f"{REPO}/tree/main/", RAW):
                if target.startswith(prefix):
                    assert (ROOT / target.removeprefix(prefix).split("#")[0]).exists(), (path.name, target)


def test_every_file_named_exists():
    for path in [README, *DOCS]:
        named = set(re.findall(r"`((?:tutorial|tools|tests|docs|src)/[\w./-]+)`", path.read_text()))
        assert not [name for name in named if not (ROOT / name).exists()], path.name


def test_every_command_shown_is_one_the_command_line_has():
    (choices,) = [a.choices for a in parser()._actions if a.dest == "command"]
    for path in [README, *DOCS]:
        shown = {m for lang, _, body in blocks(path.read_text()) if lang == "bash" for line in body
                 for m in re.findall(r"^(?:uv run (?:--[\w-]+ \S+ )*)?movedby (\w+)", line)}
        assert shown <= set(choices), (path.name, shown - set(choices))


def test_the_moved_sections_are_reachable_from_the_readme():
    linked = set(re.findall(rf"\]\({REPO}/blob/main/(docs/[\w-]+\.md)", README.read_text()))
    assert linked == {f"docs/{path.name}" for path in DOCS}
