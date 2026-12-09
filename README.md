# movedby

**What moved the decision.** SHAP- and LIME-style attribution for typed decision models: Jev (TypeSafe), Kairos (DMind), OpenAI's Decisions API, or any Python function that answers with a probability.

movedby is a [targeting.ai](https://targeting.ai) lab project.

## movedby for the impatient

```bash
pip install movedby     # Python 3.12 or newer
movedby demo            # no key, no file; nothing is sent
```

```text
An invented rule answers here, not a model: no key, nothing is sent, nothing is paid.
Four headlines and one question: "Does at least one headline push the trade the other way?"

judge invented rule (served invented rule) · target p(against) · Exact(most=10)
25 calls this run, 0 cached · 0 input tokens · $0.0000 for every answer used
no fact 0.100 → every fact 0.450 (move +0.350); the values miss the move by +0.000
floors: repeats 0.450 0.450 0.450 0.450 0.450 (spread 0.000) · order floor 0.000 from 5 orders · noise line 0.000 from 5 repeats → line 0.050
reading: MOVED

  fact         value     loo        halves                           what it says
  h0          +0.229  +0.100                carries                  Yields rise
  h2          +0.129  +0.000                carries, hidden from loo Bonds slide
  h1          -0.013  +0.000                                         Fed holds
  h3          +0.004  +0.000                                         Tech rallies

"Bonds slide" carries 0.13 by Shapley value and 0.00 left out alone: "Yields rise" covers for it.
A probe that takes out one fact at a time misses it. That is the first thing movedby is for.

Next: movedby demo --window (needs pip install "movedby[desk]"), or a case of your own on a real judge:
https://github.com/nnfuzzy/movedby#readme
```

Four headlines went to a judge, and movedby asked it again with headlines taken out: 25 answers, reduced to one value for each fact. Here the judge is a Python rule, so a first look costs nothing. That table is the whole idea: a fact can carry the answer and still be invisible to a probe that takes out one fact at a time.

Where to next:

| you want | where |
|---|---|
| the same as a window | `movedby demo --window`, with the extra `desk` (Two windows, below) |
| the same in 17 lines of Python | The same in Python, below |
| a model instead of the rule | On a real judge, below: Jev, Kairos or OpenAI's Decisions, and a key |
| three judges on one question, with news as the state | `movedby play` (Two windows, below) |

## Two windows

```bash
pip install "movedby[desk]"              # PySide6 and matplotlib
movedby play                 # an empty case
movedby play case.json       # a case file, a bare state, or where a new case will lie
movedby desk tutorial/nvidia-jev.json    # the NVIDIA case from its shipped ledger: no key, nothing asked
```

![The playground on an invented case, the tab "The state": the state as JSON on the left; on the right a table of four fetched items of which one is dated after the as-of day and cannot be ticked; under the tabs one line that says what the case holds, three rows for three rules with their answers, repeats and other orders, the two pay buttons and the desk's button](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/play.png)

`movedby play` puts `compare`, `news` and the desk behind one window: two tabs above, the judges always on screen below. Opening, importing, pasting, ticking and typing ask no judge and no provider. Three buttons ask: the two pay buttons and Fetch. A button's label is its quote. More: [the playground's window](https://github.com/nnfuzzy/movedby/blob/main/docs/playground.md).

![The desk on the NVIDIA case, read from top to bottom: who was asked, the bill with nothing left to pay, the floors as dots inside a band, the chart with three facts in the accent, the table of facts and the ledger's last rows](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/desk.png)

One window over one case and its ledger, read from top to bottom: who was asked what and when, the bill, the floors, the chart, the facts, and the ledger's rows with the newest last. Opened like this, the window reads. With `--pay` the bill is also a button, and its label is the quote. Opening the window still asks nothing. More: [the desk](https://github.com/nnfuzzy/movedby/blob/main/docs/desk.md).

Both windows come in a light theme and a dark one (`--theme dusk`). The tutorial's files, such as the NVIDIA case above, come with a clone of the repository and not with the package; `movedby demo --window` needs neither.

## What it is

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

```bash
pip install movedby            # or: uv add movedby
pip install "movedby[plot]"    # with the two charts
```

Python 3.12 or newer. Two dependencies: httpx and numpy.

## The same in Python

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

| judge | variable | the key comes from |
|---|---|---|
| `TypeSafe()` (Jev) | `TYPESAFE_API_KEY` | TypeSafe |
| `Kairos()` | `KAIROS_API_KEY` | Minara, the gateway that serves DMind's Kairos |
| `Decisions()` | `OPENAI_API_KEY` | OpenAI |

A judge needs its provider's key only when it sends a request. movedby reads the process environment and never opens a `.env` file, so a key kept in a file has to be loaded first. Without `pay=True` you get the quote. With every answer already in the ledger you get the explanation, and pay nothing.

`Kairos()` and `Decisions()` take the same case and the same questions. What each judge takes in one request, what is known of its price, and how a key is handled: [judges and keys](https://github.com/nnfuzzy/movedby/blob/main/docs/judges.md).

## The reading

Every explanation carries its floors and one reading.

**The line** a value must clear is the largest of three:
- the line you state;
- the order floor: how far the answer moves when the same facts come in another order (five shuffles);
- the noise line: what the largest of n values crosses 5 times in 100 by chance.

**The word:**
- `moved`: a fact clears the line;
- `saturated`: both ends at the same edge of the scale;
- `flat`: nothing moves;
- `below the order floor`: reordering moves the answer as much as everything together does;
- `hidden`: the move clears every floor, and no single fact does.

![Jev on the NVIDIA case: three facts clear the line and are drawn in the accent, the rest is grey](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/bars-nvidia-jev.png)

`movedby.report` prints it as text or JSON. `movedby.plot` (the `plot` extra) draws the values against the line, with leave-one-out as a ring, and the walk from no fact to every fact.

How the noise line is sized, what gets named, and how well the line holds on a noisy judge: [the reading](https://github.com/nnfuzzy/movedby/blob/main/docs/reading.md).

## The command line

```bash
movedby demo                      # the first run: an invented rule, no key, nothing sent
movedby plan case.json            # the quote; calls nothing
movedby run case.json --pay       # the explanation; --json for machines
movedby control --judge jev --pay # the three planted cases and their gates (48 calls); exit 1 on a failed gate
movedby compare case.json         # the case put to Jev, Kairos and Decisions side by side; names no fact
movedby news fetch --help         # a state from a news search: fetched once, saved, then read from the file
```

A case file names the judge, the state, the facts (`list_facts` makes every item of a list a fact), the questions, the target, the estimator and the line. The format is in `movedby/casefile.py`. A malformed file comes back as a list of its problems.

A case file is trusted input: a `function` judge names a Python module, and loading the file imports it.

No command asks anything without `--pay`; it prints the quote instead. More: [case files, and three judges side by side](https://github.com/nnfuzzy/movedby/blob/main/docs/commands.md), [news into a state](https://github.com/nnfuzzy/movedby/blob/main/docs/news.md), [what a paid run guards against, and how to stop one](https://github.com/nnfuzzy/movedby/blob/main/docs/paid-runs.md).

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

Three cases, each read from a ledger shipped with it, so each runs without a key: NVIDIA in the fortnight to 2026-11-25, gold taken on 2026-12-02, and "said versus did", which holds what a judge says about a fact against what the fact did. What each judge answered, with the dates and the limits of each reading: [the tutorial](https://github.com/nnfuzzy/movedby/blob/main/docs/tutorial.md).

```bash
uv sync --group tutorial
uv run --group tutorial jupyter lab tutorial/nvidia.ipynb
```

## Development

```bash
uv sync
uv run pytest                 # sockets disabled: no test can call a provider
uv run mypy src/movedby       # the package ships py.typed
```

Tested on Python 3.12, 3.13 and 3.14, and with the lowest versions `pyproject.toml` allows. The pictures' commands, the golden cases and the paid live check: [development](https://github.com/nnfuzzy/movedby/blob/main/docs/development.md). `RELEASING.md` has the steps of a release.

## Licence and notice

MIT licence. movedby is an independent project: it is not affiliated with or endorsed by TypeSafe, DMind, Minara or OpenAI, whose names are used here only to say which models it can ask.

The recorded answers in `tutorial/` and `tests/golden/` are outputs of those providers' models, published as measurements with their dates. They say how a model answered these requests on that day. A provider can change the model behind a name, and another question can give another picture.

Nothing here is investment advice. The tutorial asks about a stock because its facts are public and its outcome can be checked.
