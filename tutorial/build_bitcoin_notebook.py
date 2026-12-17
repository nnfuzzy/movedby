"""Writes tutorial/bitcoin.ipynb. From movedby/, with the tutorial group:

    uv run --group tutorial python tutorial/build_bitcoin_notebook.py tutorial/bitcoin.ipynb
    uv run --group tutorial jupyter nbconvert --to notebook --execute --inplace tutorial/bitcoin.ipynb
"""

import sys
from pathlib import Path

import nbformat as nbf

OUT = Path(sys.argv[1])
cells = []


def md(source: str) -> None:
    cells.append(nbf.v4.new_markdown_cell(source.strip()))


def code(source: str) -> None:
    cells.append(nbf.v4.new_code_cell(source.strip()))


md("""
# Round two: bitcoin, and a judge in two versions

The first round is settled. NVIDIA closed at $150.57 on 3 December and gold at $3,682.59 on
10 December: both within 3% of where they started, both **flat**. Jev had put 0.60 on a fall of
NVIDIA and 0.52 on a flat gold.

On 16 December TypeSafe released Jev 1.16. This case was taken the next morning. Bitcoin had lost a
quarter of its price in three weeks. The question: *where does bitcoin close on 23 December, seven
days later: more than 5% lower, within 5%, or more than 5% higher?*

Four judges read the same bytes: Jev 1.16, Jev 1.14, Decisions and Kairos. Every answer is in
`bitcoin.ledger.jsonl` (577 calls on 2026-12-17, none failed, about 2.2 US cents by token counts plus
22 calls to Kairos, which has no listed price). Nothing here needs a key or pays.

Nothing here is investment advice.
""")

md("""
## 1 · Thursday morning: the case

**Why.** A reading is about one state. Look at it before you look at any number: ten news items,
newest first, and one sentence about the price.
""")
code("""
import bitcoin
from movedby.result import Ok
from movedby.target import Choice

c = bitcoin.case()
print(c.state["tape"])
print()
for fact, item in zip(c.players, c.state["news"]):
    print(f"{fact:<13} {item['date']}  {item['text'][:88]}")
print()
print(c.questions["direction"]["instructions"])
for option, says in c.questions["direction"]["criteria"].items():
    print(f"  {option}: {says}")
""")
md("""
**Check.** Eleven facts: ten news items and the tape. The judge is sent dates and texts, never the
ids or the sources.
""")
code("""
assert len(c.players) == 11 and c.players[-1] == "tape"
assert set(c.state["news"][0]) == {"date", "text"}
""")

md("""
## 2 · The forecasts, before the market answers

**Why.** Write the forecast down while the outcome is open. Each row is one judge's answer to the
full state, for the three options.
""")
code("""
FORECAST = {}
print(f"{'judge':<10} {'fall':>6} {'flat':>6} {'rise':>6}")
for name, make in bitcoin.JUDGES.items():
    row = {}
    for option in ("fall", "flat", "rise"):
        match bitcoin.run(make(), target=Choice("direction", option)):
            case Ok(ex):
                row[option] = ex.attribution.full
    FORECAST[name] = row
    print(f"{name:<10} {row['fall']:>6.2f} {row['flat']:>6.2f} {row['rise']:>6.2f}")
""")
md("""
**Check.** The two versions of Jev disagree on the same bytes: 1.16 puts most on a fall, 1.14 most
on flat. One of them will be closer on 23 December; one case does not say which version is better.
""")
code("""
assert FORECAST["jev-1.16"]["fall"] > 0.5 > FORECAST["jev-1.14"]["fall"]
assert max(FORECAST["jev-1.14"], key=FORECAST["jev-1.14"].get) == "flat"
assert all(abs(sum(row.values()) - 1) < 0.02 for row in FORECAST.values())
""")

md("""
## 3 · What moved each version of Jev

**Why.** The same question to both: which facts carried p(fall)? Read the `value` column and the
words beside it; a fact is named only when it clears the line.
""")
code("""
READING = {}
for name in ("jev-1.16", "jev-1.14"):
    result = bitcoin.run(bitcoin.JUDGES[name]())
    READING[name] = result.value
    print(f"--- {name} ---")
    bitcoin.show(result, c)
    print()
""")
md("""
**Check.** Both name the ETF outflows and the liquidations. The tape changed sides: it pushes 1.16
toward a fall and holds 1.14 back from one. The same happened on the NVIDIA case (see
`docs/tutorial.md`).
""")
code("""
new, old = (dict(READING[n].attribution.values) for n in ("jev-1.16", "jev-1.14"))
assert new["tape"] > 0 > old["tape"]
for name in ("jev-1.16", "jev-1.14"):
    carried = {k for k, _ in READING[name].reading.carries}
    assert {"etf-out", "liquidations"} <= carried, (name, carried)
print(f"tape: {old['tape']:+.2f} on 1.14, {new['tape']:+.2f} on 1.16")
""")

md("""
## 4 · All four at a glance

**Why.** One row per judge: both ends, the line a fact must clear, the order floor, the word for the
reading and what is named.
""")
code("""
bitcoin.overview()
""")
md("""
**Try.** Call `bitcoin.overview(Choice("direction", "flat"))`. Which judges move toward flat when
they are given the news, and which away from it?
""")

md("""
## 5 · 23 December: the market's answer

Bitcoin closed at $44,038.03 on 16 December. The 5% lines are $41,836.13 and $46,239.93. Once the
close of 23 December is known (Twelve Data's daily bar, a day ends at midnight UTC), write it into
`OUTCOME` and run the cell: the same answers from the ledger, scored, at no cost.
""")
code("""
from movedby.target import Loss

OUTCOME = None   # "fall", "flat" or "rise" once bitcoin's close of 2026-12-23 is known

if OUTCOME is None:
    print("Not known yet: bitcoin's close of 2026-12-23.")
else:
    for name, make in bitcoin.JUDGES.items():
        print(f"--- {name}: the Brier loss of p({OUTCOME}), outcome {OUTCOME} ---")
        bitcoin.show(bitcoin.run(make(), target=Loss(Choice("direction", OUTCOME), 1.0)), c)
        print()
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"}})
nbf.write(nb, OUT)
print(f"{OUT}: {len(cells)} cells, {sum(c.cell_type == 'code' for c in cells)} code")
