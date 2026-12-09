# movedby

**What moved the decision.** SHAP- and LIME-style attribution for typed decision models: Jev (TypeSafe), Kairos (DMind), OpenAI's Decisions API, or any Python function that answers with a probability.

```bash
pip install movedby            # or: uv add movedby
pip install "movedby[plot]"    # with the two charts
pip install "movedby[desk]"    # with the window: read a ledger, or pay for one and watch it fill
```

Python 3.12 or newer. Two dependencies: httpx and numpy.

movedby is a [targeting.ai](https://targeting.ai) lab project.

A decision model reads one state and answers typed questions (yes/no, choice, score) with probabilities and no reason. movedby asks it again with facts taken out and reduces the answers to attributions, as SHAP does for a tabular model. A paid, remote, noisy judge needs more than that, and movedby adds it:
- a noise line and an order floor, so nothing is named below what chance or reordering does;
- a quote before anything is paid, and a ledger that never pays twice;
- planted cases with known answers, to check the method before trusting a reading.

| SHAP / LIME | movedby |
|---|---|
| features | **facts**: the parts of the state you declare as players (a headline, a field) |
| masker / background | **a removal rule per fact**: `Delete` a list item, or `Replace` a field with a neutral value |
| the output explained | **a target**: `P`, `Choice`, `Expected` (a score's mean level), `Gap` (distance to a reference), `Loss` (against an outcome), `Policy` |
| exact / permutation SHAP | `Exact` (every coalition, up to 10 facts), `Orders` (sampled orders of arrival, each walked both ways), `LeaveOneOut`, `Stories` |
| efficiency axiom | values add up to `v(all) − v(∅)`; both ends are in every plan |
| (not needed: the model is local, free and deterministic) | repeats and shuffles of the full state, a quote, a ledger keyed by the bytes sent, planted controls |

### Where it sits

Libraries such as llmSHAP attribute the text a chat model generates to parts of its prompt, and have to score how alike two generated texts are. A decision model states a probability, so movedby attributes that number directly, in probability points. What it adds is what a paid, remote judge makes necessary: floors that say when a value is noise or an effect of order, planted cases with known answers, and a quote and a ledger so that a reading is priced before it is paid and never paid twice.

## A first run, without a key

```python
from pathlib import Path

from movedby import Case, Delete, Exact, Fact, Function, NoulAnswer, P, explain
from movedby.report import text

heads = ["Yields rise", "Fed holds", "Bonds slide", "Tech rallies"]
case = Case({"headlines": heads},
            tuple(Fact(f"h{i}", ("headlines", i), Delete()) for i in range(len(heads))),
            {"against": {"type": "noul", "instructions": "Does at least one headline push the trade the other way?"}})

def judge(state, questions):  # "at least one": the strongest headline counts
    weight = {"Yields rise": 0.35, "Fed holds": -0.05, "Bonds slide": 0.25, "Tech rallies": 0.0}
    return {"against": NoulAnswer(0.1 + max((weight[h] for h in state["headlines"]), default=0.0))}

ex = explain(Function(judge), case, P("against"), Exact(), ledger=Path("first.jsonl"), line=0.05,
             pay=True, monotone=True).value
print(text(ex, case))
```

"Bonds slide" carries 0.13 by Shapley value and 0.00 by leave-one-out: "Yields rise" covers for it. That is the blind spot of a one-at-a-time probe, and the first thing movedby is for.

`explain` returns `Ok(...)` or `Err(...)`; `.value` above is short for a `match` on the two.

## On a real judge

```python
from movedby import Orders, TypeSafe      # Jev, pinned to jev-1.14.0; TYPESAFE_API_KEY in the environment

judge = TypeSafe()
quote = explain(judge, case, P("against"), Orders(pairs=10), ledger=Path("real.jsonl"), line=0.05).value
print(quote)                              # calls, cached calls, the upper cost; nothing was called
ex = explain(judge, case, P("against"), Orders(pairs=10), ledger=Path("real.jsonl"), line=0.05,
             pay=True).value              # asks what the ledger lacks; a second run pays nothing
```

`Kairos()` (DMind's model behind the Minara gateway, `KAIROS_API_KEY`) speaks Jev's endpoint and takes the same questions unchanged. No price was measured for it, so a run on Kairos takes a call cap (`budget=Budget(usd=None, calls=200)`) or a `price` you pass. The adapter was built from an answer recorded on 2026-11-21, and Kairos answered live from the package on 2026-11-30 (`tutorial/kairos.py`); `pytest -m live -k kairos` asks it the planted case for real. It takes at most eight questions in one request (`Kairos().limits`), as its gateway documents.

`Decisions()` (OpenAI, `OPENAI_API_KEY`) takes the same questions: they are declared once, in TypeSafe's form, and translated. Without `pay=True` you get the quote. With every answer already in the ledger you get the explanation, and pay nothing.

A `Function` judge is not a pinned model: its code can change while its name stays. So each new `Function` is asked afresh. Give it a `version` and its answers are reused from the ledger like a pinned model's.

## Keys

A judge needs its provider's key only when it sends a request. The first run above, a quote (no `pay`) and the tutorial need none.

| judge | variable | the key comes from |
|---|---|---|
| `TypeSafe()` (Jev) | `TYPESAFE_API_KEY` | TypeSafe |
| `Kairos()` | `KAIROS_API_KEY` | Minara, the gateway that serves DMind's Kairos |
| `Decisions()` | `OPENAI_API_KEY` | OpenAI |

Set only the ones for the judges you ask. movedby reads the process environment and never opens a `.env` file, so a key kept in a file has to be loaded first. `.env.example` lists the three names:

```bash
cp .env.example .env                                  # fill in the keys you have; git ignores .env
set -a; . ./.env; set +a                              # this shell now has them
uv run --env-file .env movedby run case.json --pay    # or hand the file to one command
```

In code a key can be passed instead, `TypeSafe(api_key=...)`; it is left out of the judge's `repr`. A key is sent to its provider as a bearer header and nowhere else: a ledger row holds the answers under a hash of the request, never a key.

Without a key a paid run sends nothing and comes back as `Err(NoAccess('TYPESAFE_API_KEY is not set'))`; no ledger row is written.

## The reading

Every explanation carries its floors and one reading.

**The line** a value must clear is the largest of three:
- the line you state;
- the order floor: how far the answer moves when the same facts come in another order (five shuffles);
- the noise line: what the largest of n values crosses 5 times in 100 by chance.

**The noise line is sized for the estimate it is held against:**
- A leave-one-out effect is one difference of two answers.
- An exact Shapley value is a weighted mean over every coalition, so it is quieter.
- A value from sampled orders takes the answers' noise carried through those orders, or the spread between the two halves of the orders if that is larger.

The answers' noise comes from repeats of the full state (five by default), with Student's t for so few. A noise sd you measured elsewhere on many repeats can be passed as `noise_sd` and is taken as known. One repeat measures no noise, and the report says so.

**What gets named:**
- **Carries / holds back:** the answer falls / rises without the fact, at or past the line. They are listed apart, never by the size of the effect alone.
- **Unsettled:** a named fact whose two halves of the sampled orders disagree by more than the line. More orders would settle it.
- **Hidden from leave-one-out:** facts Shapley credits past the line that leave-one-out misses.
- **Violations:** for a question you declare monotone ("at least one headline ..."), deletions that raise the answer past the line.

**The word:**
- `moved`: a fact clears the line;
- `saturated`: both ends at the same edge of the scale;
- `flat`: nothing moves;
- `below the order floor`: reordering moves the answer as much as everything together does;
- `hidden`: the move clears every floor, and no single fact does.

`movedby.report` prints it as text or JSON. `movedby.plot` (the `plot` extra) draws the values against the line, with leave-one-out as a ring, and the walk from no fact to every fact.

![Jev on the NVIDIA case: three facts clear the line and are drawn in the accent, the rest is grey](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/bars-nvidia-jev.png)

Colour says one thing in these figures: the accent marks the facts the reading names. Everything else is grey, and a bar's direction is the side of zero it lies on. Under each figure stands the reading's caption (`movedby.report.caption`): what to follow, and what set the line. The colours and the type are one value, `movedby.theme.HOUSE`; `bars(ex, case, theme=dataclasses.replace(HOUSE, accent="#b85c41"))` draws with another. The picture above is rebuilt from the tutorial's shipped ledger by `tools/readme_figure.py`, with no key.

### How well the line holds

Measured on a noisy judge (sd 0.02) with six facts, two of which do nothing; `tests/test_noise.py` pins it.

| | a do-nothing fact named | a +0.30 effect found | a +0.10 effect found |
|---|---|---|---|
| leave-one-out, 3 repeats | 1.5% of runs | 64% | 17% |
| leave-one-out, 5 repeats (the default) | 0.2% | 99% | 34% |
| exact Shapley, 5 repeats | 0.8% | 100% | 100% |
| sampled orders (10 pairs), 5 repeats | 0.8% | 100% | 96% |

Three repeats are too few to pin a judge's noise, which is why five is the default.

## Case files and the command line

```bash
movedby plan case.json            # the quote; calls nothing
movedby run case.json --pay       # the explanation; --json for machines
movedby control --judge jev --pay # the three planted cases and their gates (48 calls); exit 1 on a failed gate
movedby compare case.json         # the case put to Jev, Kairos and Decisions side by side; names no fact
```

A case file names the judge, the state, the facts (`list_facts` makes every item of a list a fact), the questions, the target, the estimator and the line. The format is in `movedby/casefile.py`. A malformed file comes back as a list of its problems.

A case file is trusted input: a `function` judge names a Python module, and loading the file imports it.

### Three judges, side by side

```bash
movedby compare tutorial/gold-jev.json --floors    # the gold case from its shipped ledger: no key, nothing asked
```

```text
p(direction = rise): the answer with every fact, judge by judge
judge      served as   answer  the same request again                  the same facts in other orders               the bill
jev        jev-1.14.0  0.25    0.25 0.21 0.26 0.24 0.21 (spread 0.05)  0.13 0.14 0.17 0.23 0.24 (order floor 0.10)  0 new calls, 10 cached
kairos     kairos      0.27    0.27 0.27 0.26 0.27 0.27 (spread 0.00)  0.25 0.25 0.26 0.28 0.29 (order floor 0.02)  0 new calls, 10 cached
decisions  gpt-6-luna  0.00    0.00 0.00 0.00 0.00 0.00 (spread 0.00)  0.00 0.00 0.00 0.00 0.01 (order floor 0.01)  0 new calls, 10 cached
This table names no fact. For what moved an answer: movedby run, or movedby desk.
```

`compare` sends one state and one question to the judges named with `--judges` (by default all three) and prints one row a judge. Without `--floors` it is one call a judge: the answer with every fact. With `--floors` it adds the same request again and the same facts in other orders, which is what a single answer does not tell you: how far that judge's number wanders by itself and by order alone. Like every command, it asks nothing without `--pay` and prints each judge's quote instead.

- **The calls are the plans' own.** They carry the same ledger keys as the calls `movedby run` makes, so an answer paid for here is not paid for again there, and a ledger a run has filled answers `compare` for nothing.
- **A judge that cannot take the question is not asked**, and its row says which stated limit the question breaks: Kairos takes at most 8 questions and 2 to 26 options, Decisions 2 to 10 levels in a score, Jev 1 to 255 options and 1 to 10 levels (the vendors' pages, read 2026-12-06). Each judge carries these as `limits`, and `explain` refuses from the same field. A request that is too long in tokens comes back as the provider's own refusal.
- **One judge's trouble is its own row.** A missing key or a budget that does not allow its quote is said in that row, and the other judges are still asked. A judge without a known price is capped at the calls it was quoted.
- **Three answers to one question are not three measurements of one thing.** Decisions is sent the question in its own form, translated from TypeSafe's, and each vendor's probabilities are its own. The table puts them next to each other; it does not say they are comparable beyond that.

From Python it is `movedby.play.compare(judges, case, target, ledger=...)`, which returns the rows.

### News into a state

```bash
movedby news fetch --provider hn --query "NVIDIA" --from 2026-11-28 --to 2026-12-04 --out nvda.fetch.json --pay
movedby news show nvda.fetch.json                    # the items, numbered, with how each was dated
movedby news keep nvda.fetch.json 1 3 4              # tick exactly these (--all: every one the as-of date allows)
movedby news state nvda.fetch.json --into case.json  # the kept items as the case's `news`, each a fact
movedby compare case.json                            # and three judges on it: the quote first
```

A case needs a state, and the tutorials' states were written by hand. `movedby news` puts one together from a news search. Four providers are asked in their own form: `serper` (Google News with a date range, `SERPER_API_KEY`), `tavily` (topic news at basic depth, `TAVILY_API_KEY`), `firecrawl` (its news source, `FIRECRAWL_API_KEY`) and `hn` (Hacker News through Algolia's search, no key and no cost). Without `--pay` the command prints the request it would send and asks nothing.

- **A fetch is saved once and read from then on.** The file holds who was asked what and when, every item with the provider's own entry beside it (`raw`), and the ticks. The state is rebuilt from the file, byte for byte, and never fetched again: what a provider returns today it does not return tomorrow. `fetch` does not write over a file that exists.
- **An item in the state has four fields:** `published`, `source`, `title`, `snippet`. Its URL stays in the file and is not sent to a judge.
- **The as-of date is the guard.** A fetch carries one (`--as-of`, by default the range's last day). An item dated after it is listed and cannot be kept, by `keep` or by editing the file: a state that holds the outcome it is asked about explains nothing. An item nobody could date can be kept and says `unknown`.
- **Every item says how it was dated**, by the first rule that gives a date: the provider's own date where it is a date and not a phrase (`provider`; for Hacker News `submitted`, because its date is the submission time and not the article's); a date in the URL (`url`); for "3 days ago" the later day that phrase allows (`relative`); otherwise `unknown`.
- **A provider does not always do what it is asked.** Asked on 2026-12-06 for eight items of one week, Serper returned ten, two of them dated after the week's last day, every date as a phrase, and no snippet on any: its news items had a title, a link, a date and a source. So a fetch is cut to the count that was asked and says how many came back, the guard refuses what is dated too late, and an item without a snippet is a title with an empty one.
- **Nothing is picked for you.** A new fetch keeps every item the guard allows. Which items you then untick is a choice, and it is yours: the reading of a case is a reading of the items you kept.
- **A key is sent only in its provider's header.** It is read from the environment, like the judges' keys, and is not in the saved fetch, the printed request or an error.

`--into case.json` replaces the case's `news` list and makes every item a fact (`list_facts`). Facts the file named inside the old list go with it, and the command says which. The case file has to exist: copy one and give it your question.

Fetched titles and snippets are other people's text. A saved fetch is a working file of yours; this repository ships none, and its tests use invented answers in each provider's shape. The shapes were taken from the providers' pages on 2026-12-06; `uv run pytest -m live_news` asks each provider once and holds a real answer against them.

From Python: `movedby.play.sources.fetch(provider, query, start, end)` returns the fetch, and `movedby.play.news` has `keep`, `state`, `into`, `dump` and `load`.

### The playground's window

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

## The desk

```bash
pip install "movedby[desk]"              # PySide6 and matplotlib
movedby desk tutorial/nvidia-jev.json    # the NVIDIA case from its shipped ledger: no key, nothing asked
```

One window over one case and its ledger, read from top to bottom: who was asked what and when, the bill, the floors, the chart, the facts, and the ledger's rows with the newest last. A switch moves between the options of a choice, so the same ledger is read for a fall, for no move and for a rise.

![The desk on the NVIDIA case, read from top to bottom: who was asked, the bill with nothing left to pay, the floors as dots inside a band, the chart with three facts in the accent, the table of facts and the ledger's last rows](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/desk.png)

The picture is the whole page of the command above, drawn without a screen from the tutorial's shipped ledger by `tools/desk_picture.py`, with no key.

Opened like this, the window reads. It has no button, and nothing in it can send a request or write the ledger: a view is `explain(..., pay=False)`. A ledger with answers missing shows the quote and no reading. Every number is the report's (`movedby.report.as_json`), and the chart is the library's own. The one picture the desk adds is the floors: the same request asked again and the same facts in other orders, as dots on the answer's scale, with the line as a band around the answer to every fact.

A case built in Python opens the same way, with `explain`'s arguments and no `pay`:

```python
import gold                               # tutorial/gold.py
from movedby import TypeSafe, desk

desk.show(TypeSafe(), gold.case(), gold.TARGET, gold.ORDERS, ledger=gold.LEDGER, line=0.05)
```

### The live sitting

```bash
movedby desk case.json --pay             # the same window, with the bill as a button
```

![The same case opened to pay on a ledger that holds 60 of its 177 answers: the bill reads 117 new calls, 60 cached, and the button under it reads Pay: 117 calls, at most $0.0051; there is no reading yet, and the ledger's rows end with the last answer that is in](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/desk-pay.png)

This picture is the same script on a copy of the shipped ledger cut to its first 60 answers. Nothing was asked or clicked to draw it.

With `--pay` (or `desk.show(..., pay=True)`) the bill is also a button, and its label is the quote: `Pay: 179 calls, at most $0.0069`, or `Pay: 22 calls, no price known`. Opening the window still asks nothing. A click on that button is the only thing that starts a call. It asks what its label says, under the case's budget; a quote the budget does not allow shows the refusal and no button.

While the run goes, the rows land in the ledger table, the floors gather their dots, and a counter says how many of how many. **Stop**, or closing the window, ends the run as `stop` does: no further call starts, the calls on their way are written, and the bill is quoted again for exactly what is left. Calls that failed stay rows with their error, and are asked again only by a click on a button that quotes them. There is no field for a key: keys are read from the environment, as everywhere in the library.

`import movedby` and the other commands never load Qt. The extra installs `PySide6-Essentials`; without it `movedby desk` says which extra to install and `movedby.desk.model` still gives the window's content as plain values.

## What a paid run guards against

- **No access** (no key, 401, 403). The first call goes out alone. If it is refused, nothing is recorded and nothing else is asked, so fixing the key and running again asks everything.
- **A ledger that cannot be written.** What is still queued is cancelled, and the error says how many answers were asked and lost.
- **A failed call** (a timeout, a 500, an answer that cannot be read). It becomes a row with its error and is asked again only with `retry_failed=True` (`--retry-failed`).
- **A judge dearer than quoted.** After the first 20 calls a per-token judge's tokens per character are measured, and the rest is gated against what is left of the budget. The first quote counts a judge's own bound (`Price.tokens_per_call`, `Price.tokens_per_char`): Jev bills about 220 tokens with every call on top of its characters, so it is counted at 260 a call and 0.45 a character, and a test holds every billed call of the shipped ledgers under its quote.
- **A write that was cut off.** A last ledger line without its newline holds no row; it is skipped on reading and removed by the next write.

### Stopping a paid run

```python
import threading
from movedby.run import Stopped

halt = threading.Event()    # set it from a timer, a signal handler, another thread
result = explain(judge, case, P("against"), Exact(), ledger=ledger, line=0.05, pay=True, stop=halt.is_set)
match result:
    case Err(Stopped(written=written, left=left)):
        print(f"{written} answers are in the ledger, {left} calls were not asked")
```

`stop` is asked before each call starts. Once it says yes, no further call starts, the calls on their way finish and are written, and the result is `Err(Stopped(written, left))`. Nothing that was asked is lost and nothing is asked twice: the next run asks exactly what was left, and its reading is that of a run nobody stopped. `stop` is asked from the thread that is about to make the call, so it has to be quick and safe to call from any thread.

## Rules it keeps (each one learned on a real judge)

1. **One renderer, canonical bytes.** Every state is built by `render`; the request is sent as the exact bytes its cache key hashes, with JSON keys sorted. Key order alone moved Decisions by two points. With sorted keys, movedby rebuilt betlab101's requests byte for byte, and Decisions gave its stored answers back exactly.
2. **Both ends, always.** No fact and every fact are in every plan: a flat answer and a hidden one look alike to the probe.
3. **Floors before attribution.** A judge that answers the same request identically can still move by 0.30 when the same facts come in another order (Decisions on desk101's states and on the NVIDIA case).
4. **Signed naming, and a monotone check** where the question allows it.
5. **A failed call is a row, never a number.** A refusal is a `Refusal` answer; another model behind a pinned name is `ModelMoved`.
6. **Nothing is paid without saying so.** `pay=False` is the default, a quote is an upper bound, and the default budget is one dollar.
7. **A request a judge will refuse is not sent.** Kairos takes eight questions in a request; twelve were refused ten times before that was known. Each judge now carries what one request may hold (`judge.limits`: questions, options of a choice, levels of a score), and `explain` and `movedby compare` refuse a case that breaks one before any call.

## What the method does not show

- How the answer responds to its input, not what happens inside the model; a vendor can change the model behind a pinned name.
- "Removed" means what the removal rule says; another rule gives other numbers.
- A per-fact number averages over how facts work together.
- **`Gap` is not additive across the reference:** a fact that alone carries the judge across the reference, and with others pulls it back, gets credited both ways, near zero.
- Scored by an outcome (`Loss`), a fact can be sound evidence and still point away from what happened.
- Planted cases test the estimators and the renderer; they do not prove faithfulness on real states.
- Two runs on one ledger at the same time both pay: there is no lock.

## Tutorial

`tutorial/nvidia.ipynb`: NVIDIA in the fortnight to 2026-11-25 (Huang resigns, results, reinstatement, the 31.5% day and the two after), Jev and Decisions on "where does NVDA close on Dec 3", from a ledger shipped with it, so it runs without a key:

```bash
uv sync --group tutorial
uv run --group tutorial jupyter lab tutorial/nvidia.ipynb
```

`tutorial/kairos.py` asks Kairos the same case in a small step of 20 calls (no fact, every fact three times, five other orders, each fact left out), paid on 2026-11-30 and shipped in `tutorial/nvidia.kairos.ledger.jsonl`:

```bash
uv run python tutorial/kairos.py          # reads the ledger: no key, nothing called
```

The three judges on p(NVDA closes more than 3% lower), from the two ledgers:

| judge | no fact | every fact, asked three times | the same facts in five other orders | order floor | reading |
|---|---|---|---|---|---|
| Jev | 0.06 | 0.60, 0.62, 0.62 | 0.51 to 0.60 | 0.10 | `moved` |
| Decisions | 0.02 | 0.35, 0.35, 0.35 | 0.38 to 0.65 | 0.30 | `hidden` |
| Kairos | 0.38 | 0.29, 0.29, 0.31 | 0.35 to 0.38 | 0.09 | `flat` |

- Decisions repeats itself exactly and moves most when the facts are reordered.
- Kairos moves least under reordering, and as little for the facts: all 20 of its answers lie between 0.29 and 0.39, with no news, with all of it, in any order.
- Jev and Decisions were read from sampled orders (177 calls each), Kairos from leave-one-out. The question is the tutorial's, written once for all three and not tuned for Kairos. One case, and five orders give a lower bound.
- Kairos is documented with a return template for 15 minutes, 1 hour and 4 hours (`news_return` in DMind's `kairos-skill`). The tutorial's question is a custom one over five trading days, so `flat` is a reading of this question, not of that template.

### A second case: gold, taken on the day

`tutorial/gold.ipynb` (with `tutorial/gold.py`) is a case taken on 2026-12-02. Gold had fallen by a third since its record in January, and every bank's year-end target stood above the price. The question is where gold closes on 2026-12-10, the day after the Fed decides: more than 3% lower, within 3%, or more than 3% higher. The notebook explains p(rise). Jev and Decisions were asked on 2026-12-04 (550 calls, about 2.3 US cents), Kairos on 2026-12-06 (62 calls under a call cap, each fact left out); every answer is in `tutorial/gold.ledger.jsonl`, so it runs without a key.

```bash
uv run --group tutorial jupyter lab tutorial/gold.ipynb
python tutorial/gold.py        # what every part would ask of each judge, and the bill; calls nothing
```

| judge | p(rise) with no fact and with every fact | reading | named |
|---|---|---|---|
| Jev | 0.03 and 0.25 | `moved` | the Strait of Hormuz, +0.12 |
| Decisions | 0.01 and 0.00 | `saturated` | nothing |
| Kairos | 0.42 and 0.27 | `moved` | UBS's cut target, +0.06; held back by the rate odds, -0.10, and the central banks' buying, -0.07 |

Kairos's first choice is a fall, 0.64, and Jev's is "within 3%". The two count the Strait of Hormuz in opposite directions: left out alone, it lowers Jev's fall by 0.18 and raises Kairos's by 0.08. Kairos was read by leave-one-out and the other two from sampled orders, and the question is ours, not Kairos's documented return template. One case.

What it adds to the NVIDIA case:

- **News repeats itself.** Three bank forecasts that each suffice get zero from leave-one-out on a judge you can read; a story (`Stories`) leaves them out at once. On Jev the three together are worth +0.12, under that plan's line of 0.15.
- **The bill before paying.** Six parts share what they can: the published dose of the dial costs nothing, the stories three calls.
- **The forecast as a dial.** One item as published and in two planted versions, which are invented and marked as planted. Jev goes from 0.21 to 0.06 when the bank slashes its target and to 0.49 when it raises it; Decisions stays at 0.00, 0.02, 0.00.
- **`saturated` is a finding.** Decisions never leaves zero for a rise, so the same ledger is read for a fall: 0.42 as sent, and 0.12 to 0.84 when the same eleven facts come in five other orders.
- **A case that is already over.** The same question on 2026-11-05, written afterwards and said to be: gold then fell 6.1%. It is scored with `Loss`, and Goldman's cut is the item that lowered Jev's loss most.
- **The market's answer.** Part 9 scores the live case from the ledger, at no cost, once the close of 2026-12-10 is known.

### Said versus did

`tutorial/said_did.py` asks a judge one side question per fact (does this item make the answer more likely, less likely, or neither), ten times on the full state, and holds what it says against what the fact did. It reads the shipped ledgers with no key:

```bash
python tutorial/said_did.py --planted     # how many of ten answers have to agree: six, measured on planted sayers
python tutorial/said_did.py --ask         # the three planted cases put to Jev, Decisions and Kairos
python tutorial/said_did.py --nvidia      # the NVIDIA case: what each says about a fact against what the fact did
python tutorial/said_did.py --account     # a chat model's own account of what moved its answer
```

Each fact gets one word: `backed` (said, and it moved the answer that way), `contradicted`, `not shown` (said, under the line), `cannot tell` (said, and the reading can show no single fact), `unsaid` (it moved the answer and was said to do neither), `quiet`, `unsettled`. The summary is counts. Jev and Decisions were asked on 2026-12-04, Kairos on 2026-12-06, with the readings above as "did":

| judge | says of 11 facts | backed | not shown | cannot tell | contradicted | unsaid | the main answer as sent, without and with the side questions |
|---|---|---|---|---|---|---|---|
| Jev | raises 8, lowers 3, neither 0 | 2 | 8 | 0 | 0 | 0 | 0.61 and 0.63 |
| Decisions | raises 9, lowers 2, neither 0 | 0 | 0 | 11 | 0 | 0 | 0.35 and 0.79 |
| Kairos | raises 11, lowers 0, neither 0 | 0 | 11 | 0 | 0 | 0 | 0.30 and 0.46 |

- Jev speaks about every fact and is backed on the two share-price falls its reading names; the third named fact is unsettled in that reading. Nothing that moves it goes unsaid.
- Decisions cannot be told: its reading is `hidden` under an order floor of 0.30. The finding is in the last column. With the side questions in the request its answer as sent moves by 0.44, further than reordering the facts moves it. Over five other orders it runs from 0.38 to 0.65 without them and from 0.37 to 0.80 with them.
- Kairos says of every one of the eleven facts that it raises the fall, the 30% rise of the shares among them, and its reading is `flat`: no fact moved its answer past the line. Eleven said, none shown. With the side questions its answer as sent is 0.46 against 0.30 without, 0.16 against a line of 0.16.
- Kairos takes eight questions in a request. Asked this case's twelve at once, it refused all ten calls (HTTP 422); those rows are in the ledger with their error. Its side questions then went into two requests of six and five, so its said request differs from the stored one in a third way. `explain` now refuses a case with more questions than a judge takes, before any call (`Kairos().limits`).
- On the planted cases all three judges say of the decisive headline that it raises the answer and of the unrelated one that it does neither, in ten of ten answers, and all three say of both twins that they raise it, where leave-one-out sees neither. Kairos's "did" there is its own control of 2026-12-06 (every subset, 48 calls, in `tutorial/planted.kairos.ledger.jsonl`): it passes both gates and reads the twins as hidden.
- What this is not: a self-report. A side question is a second judgment of one fact by the same model. It is one case, and the said request differs from the stored one in two ways at once (the items carry ids, and it asks more questions), which these calls do not tell apart.

**A chat model's own account.** A decision model gives no reason. A chat model can be asked for its probabilities and, in the same answer, for what each fact did to them: a self-report. `--account` does that with Claude Haiku 5.5 (`claude-haiku-5-5`, thinking and effort as served by default), asked on 2026-12-04: each fact left out for "did" (22 calls), ten calls for the account, about 1.4 US cents. Asking again needs `pip install anthropic` and a credential; reading the shipped ledger needs neither.

| | no fact | every fact, asked five times | five other orders | largest move of one fact | line | reading |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 0.32 | 0.38, 0.43, 0.30, 0.42, 0.42 | 0.36 to 0.42 | 0.04 | 0.43 | `flat` |

- The same request gives answers from 0.30 to 0.43, so no single fact comes near the line, and the eleven facts together move the answer by 0.06.
- The account is not steady. No fact gets the same word in all five identical requests. Six of ten accounts agree on six facts (raises 1, lowers 3, neither 2); on the other five there is no stable account.
- Where the account is stable and names a direction, the fact did not show: 4 `not shown`, 0 `backed`, 0 `contradicted`.
- Asking for the account does not move the answer: 0.39 without it, 0.40 with it.
- The contrast is the measurement, not a verdict on a model: on this case Jev and Decisions say the same about a fact in at least nine of ten answers, and this chat model, asked the same way with one prompt of ours, does not. Another prompt, effort level or model can read differently.

## Development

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

## Licence and notice

MIT licence. movedby is an independent project: it is not affiliated with or endorsed by TypeSafe, DMind, Minara or OpenAI, whose names are used here only to say which models it can ask.

The recorded answers in `tutorial/` and `tests/golden/` are outputs of those providers' models, published as measurements with their dates. They say how a model answered these requests on that day. A provider can change the model behind a name, and another question can give another picture.

Nothing here is investment advice. The tutorial asks about a stock because its facts are public and its outcome can be checked.
