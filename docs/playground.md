From the [movedby README](https://github.com/nnfuzzy/movedby#readme): `movedby play`, the window over `compare`, `news` and the desk.

# The playground's window

```bash
pip install "movedby[desk]"
movedby play                 # an empty case
movedby play case.json       # a case file, a bare state, or where a new case will lie
movedby play case.json --theme dusk   # the same window in the dark theme
```

![The playground on an invented case, the tab "The state": the state as JSON on the left; on the right a table of four fetched items of which one is dated after the as-of day and cannot be ticked; under the tabs one line that says what the case holds, three rows for three rules with their answers, repeats and other orders, the two pay buttons and the desk's button](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/play.png)

![The same window on the tab "The question": the id, the type and the target's option, the instructions and the criteria on the left, the request one rule is sent on the right; the judges' pane under the tabs is unchanged](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/play-question.png)

![The first tab again in the dark theme "dusk": slate paper, soft light words, the buttons that can be pressed light](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/play-dusk.png)

The three pictures are drawn by `tools/play_picture.py` at 1,280 × 800 from invented news and three Python rules. No vendor's model answered anything in them.

`movedby play` puts `compare`, `news` and the desk behind one window: two tabs above, the judges always on screen below.

- **The state** (first tab, left). A JSON object, pasted and taken, or opened from a file. A movedby case file brings its facts, its question and its plan. A bare state has no facts, so each of its top-level fields becomes one and each item of a top-level list becomes one.
- **News into the state** (first tab, right). One request to a provider fills a table of items with a tick each. The ticked items are the state's `news`, each a fact. An item dated after the as-of day is listed and cannot be ticked. The fetch is saved beside the case (`case.fetch.json` for `case.json`; a fetch that `movedby news` saved there under another name is found by the news it holds), and a later fetch moves it aside and does not write over it.
- **The question** (second tab). One typed question (yes/no, choice, score) and, beside it, the request each judge is sent for it; for Decisions that is the translated one. A case with several questions still loads; the window edits the first and sends the others as they are.
- **The judges** (under the tabs, whichever is open). One line says what the case holds: its facts, its news, its question and what is read from the answer. Under it, `movedby compare`'s table, cell for cell. "Ask once" is one call a judge, "The floors" the same request again and in other orders. A button's label is its quote. Only the ticked judges are asked; every judge's row still reads what the ledger holds.
- **The desk.** The case opens in the desk for one judge. What moved an answer is the desk's work, and the desk's own button pays for it.

What the window holds to:

- **Nothing to scroll to.** The window opens no larger than the screen has room for and cannot be made smaller than its layout needs. A test holds that at 1,280 × 800, 1,470 × 860 and 1,710 × 1,000 every field, button and table lies inside the window, on both tabs. A table or a box that holds more than fits scrolls inside itself. The test runs offscreen and does not see what a desktop draws around the window.
- **Nothing without a click.** Opening, importing, pasting, ticking and typing ask no judge and no provider. Three buttons ask: the two pay buttons and Fetch.
- **A place first.** Nothing can be asked or fetched before the case has a place on disk (Save as…). The case file is written before a paid click, so what was asked is what the file says.
- **A stale quote asks nothing.** A click on a pay button whose quote is no longer the case's shows the new quote and stops there.
- **No field for a key.** Keys are read from the environment. A judge or a provider without its key cannot be chosen.
- **Stop is the library's stop.** Stop, or closing the window, starts no further call; the calls on their way are written, and the buttons quote what is left.
- **Signed once.** Each window says who made it, in the soft ink: "targeting.ai lab" beside the playground's title, and "The desk · targeting.ai lab" on a line above the desk's. It is words: no picture, no link, and nothing is fetched for it. No chart carries it, because a figure you save is yours. It stands apart from every judge's name, and the notice below holds: the project is not affiliated with the vendors whose models it asks. The words are the theme's `signature`; `dataclasses.replace(HOUSE, signature="")` is a theme that shows none.
- **Two themes, by name.** `--theme house` is the light one and the default. `--theme dusk` is a dark one that is not black: slate paper and soft light words, for a window that stays open for hours. `MOVEDBY_THEME=dusk` in the environment says it once for both windows, and `--theme` wins over it. The desk takes the same word, and the desk opened from the playground wears the playground's theme, its charts included. Both themes are held to the same contrasts by a test, and a second test counts the pixels each window draws under each theme. What the platform draws itself (a tick's box, a scroll bar) is asked to follow the theme; that was looked at on one Mac and is in no test.

Not in the window: more than one question to edit, images, Firecrawl's reading of a whole article, and a schedule. The window's tests run offscreen against Python rules and an invented fetch; no vendor and no provider was asked through the window in any test.

From Python: `movedby.play.show(path, theme=movedby.theme.DUSK)` opens it (the theme is optional), and `movedby.play.draft` is the case while it is put together, as plain values (`taken`, `fetched`, `ticked`, `asked`, `spec`, `save`).
