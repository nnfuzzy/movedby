# Changelog

## 0.2.0 (2026-12-06)

The desk: one theme for every figure, a window that reads a case and its ledger, a paid run that can be stopped, and the same window with the bill as a button. The core is unchanged in what it installs: httpx and numpy; the window is the extra `desk`.

- **The desk's pictures, and one paid run through the button.** The README shows the window twice, both drawn without a screen by `tools/desk_picture.py` from the tutorial's shipped ledger: the NVIDIA case read (`docs/desk.png`), and the same case opened to pay on a ledger cut to its first 60 answers (`docs/desk-pay.png`). On 2026-12-06 the three planted cases were paid for through the button on Jev (`jev-1.14.0`, 48 calls, no error): the first window was stopped after 7 calls, quoted the other 9, and the second click asked exactly those; `movedby control --judge jev` then read the same ledger and asked nothing. That run was driven by a script without a screen.
- **The desk, live.** `movedby desk CASE.json --pay` and `movedby.desk.show(..., pay=True)`: the bill is also a button whose label is the quote (`movedby.report.pay_text`: "Pay: 179 calls, at most $0.0215"). A click is the only thing that starts a call; it runs `explain(pay=True, stop=...)` on a thread of its own under the case's budget, and a quote the budget does not allow shows the refusal and no button. While the run goes the window looks at the ledger a few times a second: rows land in the table, the floors gather their dots (`movedby.desk.strip.forming`), a counter says how many of how many. Stop and closing the window end the run as `stop` does, and the bill is quoted again for what is left. Failed calls are asked again only by a click on a button that quotes them. A refused key shows the refusal and writes no row. There is no field for a key. Without `--pay` the window is what it was: it has no button. All of this is tested without a screen against a Python function that takes a moment to answer; no paid judge has been asked through the window yet.
- **A paid run can be stopped.** `explain(..., stop=...)` takes a callable that is asked before each call starts. Once it says yes, no further call starts, the calls on their way finish and are written, and the result is `Err(Stopped(written, left))` (`movedby.run.Stopped`). The next run asks exactly what was left, and its reading is that of a run nobody stopped. This holds with one worker and with several, and in both parts of a per-token judge's run. Without `pay`, or with nothing left to ask, `stop` is never asked. A side effect: after a refused key or a ledger that cannot be written, calls a worker had already taken from the queue no longer start.
- **The desk, reading.** The extra `desk` (PySide6-Essentials and matplotlib) and `movedby desk CASE.json`: one window over a case and its ledger with the head, the bill, the floors, the library's chart, the facts and the ledger's rows, and a switch between the options of a choice. `movedby.desk.show(...)` opens a case built in Python. The window reads and cannot ask: it has no button, a view is `explain(..., pay=False)`, and a ledger with answers missing shows the quote. `movedby.desk.model` is the window's content as plain values and needs neither Qt nor matplotlib; `movedby.desk.strip` draws the floors as dots with the line as a band; `movedby.report.floors_caption` says them in words. `import movedby` and the other commands never load Qt. The NVIDIA case ships as two case files (`tutorial/nvidia-jev.json`, `tutorial/nvidia-decisions.json`) that the shipped ledger answers.
- **One theme for every figure.** `movedby.theme` holds the colours and the type, and the charts read it. The accent marks exactly the facts a reading names; everything else is grey, and a bar's direction is the side of zero it lies on, so the red and blue for the sign are gone. Each step of the walk has a dark edge at the end it arrives at. Under each figure stands the reading's caption (`movedby.report.caption`): what to follow, and what set the line. `bars` and `waterfall` take a `theme`; the colour names `UP`, `DOWN`, `BAND` and their siblings are gone from `movedby.plot`. The README has its first picture, rebuilt from the tutorial's ledger by `tools/readme_figure.py`.
- **Tutorial: Kairos on the NVIDIA case.** `tutorial/kairos.py` asks Kairos what Jev and Decisions were asked, in a small step of 20 calls paid on 2026-11-30; the answers ship in `tutorial/nvidia.kairos.ledger.jsonl`, so the script runs without a key. Kairos reads `flat`: its answers lie between 0.29 and 0.39 whatever it is given, and reordering moves it by 0.09. The README has the three judges side by side. This was the first live run of the Kairos adapter from the package.
- **README: a notice, and Kairos's documented horizons.** A "Licence and notice" section says that the recorded answers are third-party model outputs published as dated measurements, that the project is not affiliated with the providers (Minara now named), and that nothing is investment advice. The tutorial section says that Kairos's documented return template covers 15 minutes to 4 hours, while the tutorial asks about five trading days.
- **Tutorial: said versus did, the free part.** `tutorial/said_did.py` compares what a judge says about a fact (a side question per fact: raises, lowers or neither, asked ten times on the full state) with what the fact did to its answer, and gives one word per fact: `backed`, `contradicted`, `not shown`, `cannot tell`, `unsaid`, `quiet`, `unsettled`. How many of the ten answers have to agree is measured on four planted sayers over 1,000 seeded runs (`--planted`): six. No judge is asked yet; the paid part follows. Nothing under `src/` changed.
- **Tutorial: said versus did, asked of two judges.** `tutorial/said_did.py --ask` puts the three planted cases to a judge with one side question per headline, and `--nvidia` does the same on the NVIDIA case and holds what is said against the stored reading. Jev and Decisions were asked on 2026-12-04 (80 calls; the answers ship in `tutorial/said.planted.ledger.jsonl` and `tutorial/nvidia.said.ledger.jsonl`). Both pass the planted gates. On NVIDIA Jev is backed on 2 of the 11 facts it speaks about and contradicted on none; Decisions cannot be told, and its answer as sent moves from 0.35 to 0.79 when the side questions are in the request. The README has the table. Kairos was not asked.
- **Tutorial: a chat model's own account.** `tutorial/said_did.py --account` asks Claude Haiku 5.5 for its probabilities and for what each fact did to them, and holds that account against what each fact did when it was left out. Asked on 2026-12-04 (32 calls; the answers ship in `tutorial/nvidia.account.ledger.jsonl`): its answer to the same request runs from 0.30 to 0.43, the reading is `flat`, and no fact gets the same word in all five identical requests. The chat judge lives in the tutorial script and uses the Anthropic SDK, which is in the `dev` and `tutorial` dependency groups only.
- **Tutorial: a second case, gold.** `tutorial/gold.ipynb` and `tutorial/gold.py`: a case taken on 2026-12-02 (every bank's target above a price that had fallen by a third), the same question four weeks earlier with its end known, and six parts asked of each judge. New against the NVIDIA case: stories, the bill with shared requests, the forecast as a dial with two planted doses, a settled case scored with `Loss`, and `saturated` as a finding. Jev and Decisions were asked on 2026-12-04 (550 calls; the answers ship in `tutorial/gold.ledger.jsonl`); Kairos was not. The news is in our own words with each source named, and the price ships as one sentence.

## 0.1.0 (2026-11-30)

The first version: Jev and OpenAI Decisions, four estimators, the floors, the planted controls, the ledger, the quote, the command line, two charts and the NVIDIA tutorial.

- `case`, `render`: facts with a removal rule (`Delete`, `Replace`); one renderer, with a seeded shuffle for the order floor; requests sent as the canonical bytes their cache key hashes.
- `estimators`: `LeaveOneOut`, `Exact`, `Orders` (seeded, each order walked forwards and backwards), `Stories`; plans are data; every plan asks both ends and each fact left out.
- `answers`, `target`: one answer shape for every provider; `P`, `Choice`, `Expected`, `Gap`, `Loss`, `Policy`; a missing, refused or mismatched answer is an `Err`.
- `judges`: `TypeSafe` (Jev, pinned `jev-1.14.0`), `Decisions` (`gpt-6-luna`, questions translated from TypeSafe's form), `Function`; pure `request` / `parse`, one `send`, no retry.
- `ledger`, `run`: an append-only JSONL ledger keyed by request; `explain` quotes without `pay`, gates on a budget, re-measures a per-token price after the first calls, and explains from the ledger.
- `floor`, `read`: repeat floor, order floor, the noise line for the largest of n effects; signed naming, the monotone check, the five reading words.
- `controls`: the three planted cases from betlab101 (single, irrelevant, twin) and their gates.
- `casefile`, `cli`, `report`: case files, `movedby plan | run | control`, text and JSON.
- `plot` (extra `plot`): the values against the line with leave-one-out as a ring, and the waterfall.

### Before the tag, 2026-11-30

- **Keys.** The README says which variable each judge reads, that movedby reads the process environment and never a `.env` file, how to load one, and what a run without a key returns. `.env.example` lists the three names; git ignores `.env`.

### Prepared for release, 2026-11-29

- **Kairos.** `Kairos()` asks DMind's model behind the Minara gateway on Jev's endpoint: asked as `DMIND/Kairos`, answering as `kairos`, and that pair is the pin. No price is known, so it runs under a call cap. Named `kairos` in case files and `movedby control`. The answer-reading code is shared with Jev.
- **Python 3.12.** The package needs 3.12, not 3.13; tested on 3.12, 3.13 and 3.14.
- **Floors that are true.** `httpx>=0.27`, `numpy>=1.26`, `matplotlib>=3.8` for the charts; the suite passes on exactly those.
- **Packaging.** Project links, keywords and classifiers; a CI workflow (three Pythons, the lowest dependencies, the built wheel alone running the README's first example) and a release workflow that publishes through PyPI's trusted publishing on a version tag. Both take effect in the standalone repository.

### Before the first public commit, 2026-11-30

- **The tutorial ships no price series.** The 40 daily closes of NVDA came through a market-data vendor's API and are gone from `tutorial/data/`. What ships is the one sentence the judges were sent about the price, with its source named. The sentence is byte for byte what was sent, so the shipped ledger still holds every answer and the notebook still runs without a key (`tests/test_tutorial.py`).

### After the review of the release pull request, 2026-11-29

Twenty findings, each reproduced by a test that failed first (`tests/test_hardening.py`).

- **The renderer.** Lists that hold facts are found before anything is taken out, so a fact inside a later list item is removed from that item and not from the one that moved up. A list whose facts are replaced, not deleted, is reordered for the order floor too.
- **Money.** A paid run on a judge without a price needs a call cap; without one it is refused (`Unpriced`), where it used to run unbounded. `movedby control` uses a cap of 16 calls a case on such a judge, so it runs on Kairos.
- **The reading.** The rounding allowance at the line is relative to the line, and a value of zero reaches no line; halves that agree are settled also on a line of zero.
- **The ledger.** A write cut off inside a character costs its own row only; a whole row that is not text is an error naming its line.
- **Stored and provider answers.** A stored answer with a damaged number is unreadable instead of raising later; a score too large for a float is out of range; a Decisions probability list of the wrong type, or an entry without its value, is malformed.
- **Case files and cases.** Facts that are not a list, a path step that is neither key nor index, a file that is not text, a fact without a path, and a story whose label is also a fact's name all come back as problems.
- **The planted twin.** Twins that move nothing are no longer said to count on their own.
- **Release.** Only a pushed tag publishes to PyPI; the rehearsal installs exactly the version under review.

### After the review of 2026-11-28

- **The noise line.** Student's t on the repeats (five by default, three before); sized for the estimator (`exact_factor`, `orders_factor`, the halves' spread on top for sampled orders). A do-nothing fact was named in 14.5% of noisy runs before and in at most 1.5% after.
- **The reading.** `loo_line` for the leave-one-out column and violations; `unsettled` for named facts whose halves disagree; the report says what the noise line rests on; float ties at the line no longer decide.
- **Access.** No key, 401 or 403: the first call goes out alone, a refusal writes no row and stops the run (`NoAccess`).
- **The ledger.** A write failure cancels what is queued and reports the answers lost; a cut-off last line is skipped and removed; a line that is no row is an error naming it; rows are fsynced.
- **Money.** The re-quote uses measured tokens per character; usage stays on rows whose answer was rejected.
- **Inputs.** A `Policy` that raises, a target that is not finite, a damaged stored answer, and every malformed case-file field come back as problems. Stories are validated; `Stories()` takes the case's.
- **`Function` judges** are asked afresh by each new instance unless they carry a `version`.
- **Typing and API.** `Judge` has read-only members; mypy clean; the names a run needs are importable from `movedby`.
