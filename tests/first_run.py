"""The README's first run, taken from the README and run: no key, no network, nothing left behind.

CI runs it against the built wheel alone in a fresh environment, so the first things a reader
types are known to work from an install:

- `movedby demo` prints, line for line, the output the README shows under "movedby for the impatient";
- the Python block under "The same in Python" runs as it stands there and gives the README's own
  claim: "Bonds slide" carries 0.13 by Shapley value and 0.00 by leave-one-out.

Run it from anywhere: `python tests/first_run.py`. It reads the README next to this folder.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

README = (Path(__file__).resolve().parents[1] / "README.md").read_text().split("\n")


def block(heading: str, lang: str) -> str:
    """The first fenced block of `lang` under a `## ` heading of the README."""
    start = README.index("## " + heading)
    opening = next(i for i in range(start, len(README)) if README[i] == "```" + lang)
    closing = next(i for i in range(opening + 1, len(README)) if README[i] == "```")
    assert not [i for i in range(start + 1, opening) if README[i].startswith("## ")], f"no {lang} block: {heading}"
    return "\n".join(README[opening + 1:closing])


with tempfile.TemporaryDirectory() as folder:
    os.chdir(folder)  # the block writes its ledger where it is run

    printed = subprocess.run([sys.executable, "-m", "movedby.cli", "demo"], capture_output=True, text=True, check=True)
    shown = block("movedby for the impatient", "text")
    assert printed.stdout.rstrip("\n") == shown, "movedby demo prints something else than the README shows"
    assert os.listdir(folder) == [], "movedby demo left a file behind"
    print(printed.stdout, end="")

    space: dict = {}
    exec(compile(block("The same in Python", "python"), "README.md", "exec"), space)
    os.chdir(Path(__file__).resolve().parent)  # the folder is about to go

ex = space["ex"]
bonds = ex.attribution.values["h2"]
alone = ex.attribution.loo["h2"]
assert round(bonds, 2) == 0.13, bonds
assert round(alone, 2) == 0.00, alone
assert abs(sum(ex.attribution.values.values()) - (ex.attribution.full - ex.attribution.none)) < 1e-9
print("first run: ok")
