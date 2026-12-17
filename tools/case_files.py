"""Writes the tutorials' cases as case files, for `movedby desk` and `movedby compare`.

    uv run python tools/case_files.py

The files are `tutorial/nvidia-jev.json`, `tutorial/nvidia-decisions.json` and
`tutorial/gold-jev.json` and `tutorial/bitcoin-jev.json`. They hold the states the tutorials build in Python, so the shipped
ledgers answer them: opening one asks nothing and needs no key. Run this again when the tutorial's case changes; a test
fails until the files match.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tutorial"))

import bitcoin  # noqa: E402
import gold  # noqa: E402
import nvidia  # noqa: E402


def main() -> int:
    for kind in ("jev", "decisions"):
        out = ROOT / "tutorial" / f"nvidia-{kind}.json"
        out.write_text(json.dumps(nvidia.case_file(kind), indent=1, ensure_ascii=False) + "\n")
        print(f"wrote {out.relative_to(ROOT)}")
    out = ROOT / "tutorial" / "gold-jev.json"
    out.write_text(json.dumps(gold.case_file("jev"), indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    out = ROOT / "tutorial" / "bitcoin-jev.json"
    out.write_text(json.dumps(bitcoin.case_file(), indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
