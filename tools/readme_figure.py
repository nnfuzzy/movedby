"""Draws the README's figure from the tutorial's shipped ledger: no key, nothing called.

    uv run --extra plot python tools/readme_figure.py docs/bars-nvidia-jev.png

The picture is Jev on the NVIDIA case, as the tutorial reads it. It is drawn with the fonts
this machine has; the theme names the ones it would rather use.
"""

import sys
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tutorial"))

import nvidia  # noqa: E402

from movedby.judges import TypeSafe  # noqa: E402
from movedby.plot import bars, family  # noqa: E402
from movedby.result import Ok  # noqa: E402
from movedby.run import Explanation  # noqa: E402
from movedby.theme import HOUSE  # noqa: E402


def main(out: Path) -> int:
    match nvidia.run(TypeSafe()):
        case Ok(Explanation() as ex):
            fig = bars(ex, nvidia.case())
            FigureCanvasAgg(fig)
            out.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(out, dpi=160, facecolor=fig.get_facecolor())
            print(f"wrote {out} with {family(HOUSE.font)} and {family(HOUSE.display)}")
            return 0
        case other:
            print(f"the shipped ledger does not answer the plan: {other}")
            return 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
