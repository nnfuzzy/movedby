"""Writes the NVIDIA tutorial case as two case files, one a judge, for `movedby desk`.

    uv run python tools/case_files.py

The files are `tutorial/nvidia-jev.json` and `tutorial/nvidia-decisions.json`. They hold
the state the tutorial builds in Python, so the shipped ledger answers them: opening one
asks nothing and needs no key. Run this again when the tutorial's case changes; a test
fails until the files match.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tutorial"))

import nvidia  # noqa: E402


def main() -> int:
    for kind in ("jev", "decisions"):
        out = ROOT / "tutorial" / f"nvidia-{kind}.json"
        out.write_text(json.dumps(nvidia.case_file(kind), indent=1, ensure_ascii=False) + "\n")
        print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
