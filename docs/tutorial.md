From the [movedby README](https://github.com/nnfuzzy/movedby#readme): the three tutorial cases and what the judges answered, with dates and limits.

# Tutorial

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

## A second case: gold, taken on the day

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

## Round two: both forecasts settled, and bitcoin on two versions of Jev

Both live cases of the first round ended **flat**. Closes are Twelve Data's, read on 2026-12-17; the notebooks score them from the shipped ledgers at no cost.

| case | outcome | Jev 1.14 | Decisions | Kairos |
|---|---|---|---|---|
| NVIDIA, close of 2026-12-03 | $150.57 against $149.30, +0.9%: flat | p(fall) 0.60 | p(fall) 0.35 | p(fall) about 0.30 |
| gold, close of 2026-12-10 | $3,682.59 against $3,617.17, +1.8%: flat | p(flat) 0.52 | p(flat) 0.58 | p(flat) 0.10 |

- On NVIDIA, Jev was the furthest from the outcome, and the two share-price falls it leaned on are what raised its loss.
- On gold, Jev and Decisions put about half on flat; Kairos had put most on a fall. Gold was flat on that day only: the close a day earlier was about 6% above the tape.
- Two cases score a forecast. They do not rank the judges.

On 2026-12-16 TypeSafe released Jev 1.16. The NVIDIA case was asked again on `jev-1.16.0`, the same 177 requests (the answers are in `tutorial/nvidia.jev-1.16.ledger.jsonl`):

| | jev-1.14.0 (2026-11-26) | jev-1.16.0 (2026-12-17) |
|---|---|---|
| no fact to every fact, p(fall) | 0.06 to 0.60 | 0.20 to 0.64 |
| order floor, noise line | 0.103, 0.108 | 0.073, 0.064 |
| named | the two share-price falls, the resignation unsettled | the resignation, the tape, the rate bets, the Senate hearing |
| the tape | -0.07 | +0.11 |

The forecast barely moved and the explanation did: a reading belongs to the version that gave it, and the ledger keeps the two apart. One case, one run each: it does not say which version reads better.

`tutorial/bitcoin.ipynb` (with `tutorial/bitcoin.py`) is the fresh case, taken on 2026-12-17: bitcoin had lost a quarter of its price in three weeks. The question is the close of 2026-12-23 against $44,038.03, with a band of 5%. Four judges read the same bytes (577 calls, none failed, in `tutorial/bitcoin.ledger.jsonl`):

| judge | fall | flat | rise |
|---|---|---|---|
| Jev 1.16 | 0.59 | 0.34 | 0.07 |
| Jev 1.14 | 0.32 | 0.59 | 0.09 |
| Decisions | 0.12 | 0.88 | 0.00 |
| Kairos | 0.34 | 0.36 | 0.30 |

- The two versions of Jev disagree on the same bytes. Both name the ETF outflows and the liquidations; the tape pushes 1.16 toward a fall (+0.10) and holds 1.14 back from one (-0.17), as on NVIDIA.
- Kairos reads flat: no fact moves it past its line.
- The last part of the notebook waits for the close of 2026-12-23.

    uv run python tutorial/bitcoin.py                 # every judge from the ledger: nothing asked
    movedby desk tutorial/bitcoin-jev.json            # the case on jev-1.16.0, in the window

## Said versus did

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
