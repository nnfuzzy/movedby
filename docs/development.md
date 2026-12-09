From the [movedby README](https://github.com/nnfuzzy/movedby#readme): the checks, the pictures' commands and the golden cases.

# Development

```bash
uv sync
uv run pytest                 # sockets disabled: no test can call a provider
uv run mypy src/movedby       # the package ships py.typed
uv run movedby desk tutorial/nvidia-jev.json   # the reading window on a shipped ledger; asks nothing
uv run python tools/desk_picture.py docs/desk.png                   # the README's picture of the desk, rebuilt
uv run python tools/desk_picture.py docs/desk-pay.png nvidia jev 60 # and the one with the bill as a button
uv run python tools/play_picture.py docs/play.png                   # the playground, from invented news and three rules
uv run python tools/play_picture.py docs/play-question.png 1        # and its second tab
uv run python tools/play_picture.py docs/play-dusk.png 0 dusk       # and the first tab in the dark theme
uv run pytest -m live         # opt-in and paid: the planted `single` case on Jev, Kairos and Decisions; a judge without its key is skipped
```

`tests/golden/` holds three planted cases about invented places and the 96 answers Jev and Decisions gave to every subset of them (betlab101, 2026-11-21); the golden test reproduces betlab101's numbers from those rows.

Tested on Python 3.12, 3.13 and 3.14, and with the lowest versions `pyproject.toml` allows. The window's tests run offscreen with the PySide6 that `uv sync` installs; without it they are skipped. `RELEASING.md` has the steps of a release.
