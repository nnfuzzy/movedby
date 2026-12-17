"""Writes tutorial/nvidia.ipynb. From movedby/, with the tutorial group:

    uv run --group tutorial python tutorial/build_notebook.py tutorial/nvidia.ipynb
    uv run --group tutorial jupyter nbconvert --to notebook --execute --inplace tutorial/nvidia.ipynb
"""

import sys
from pathlib import Path

import nbformat as nbf

OUT = Path(sys.argv[1])
cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))


md("""
# What moved the decision? NVIDIA, the fortnight to 2026-11-25

A decision model reads one state and answers a typed question with probabilities and **no reason**.
`movedby` asks it again with facts taken out and turns the answers into attributions, as SHAP does
for a tabular model, with the floors a paid, noisy, remote judge needs.

**The case.** Jensen Huang resigned on Nov 12, Nvidia reported on Nov 17, the board reinstated him on
Nov 23, the stock rose 31.5% that day and gave back 9.5% over the next two. As of the close on Nov 25:
*where does NVDA close on Dec 3, five trading days later: more than 3% lower, within 3%, or more than
3% higher?* We explain **p(fall)**.

**How this notebook runs.** Every answer the real judges gave is in `nvidia.ledger.jsonl`. Nothing here
calls a provider or needs a key. One sitting: parts 1 to 6, then the stop and five sparring questions.
Part 7 scores the forecast: NVDA closed at $150.57 on Dec 3, within 3% of $149.30.
""")
code("""
%matplotlib inline
import nvidia

from movedby.judges import Decisions, TypeSafe
from movedby.plot import bars, waterfall
from movedby.report import text
""")

md("""
## 1 · The case: a state, eleven facts, one question

**Why.** A judge reads one JSON state. The facts are the parts of it we may take out: ten news items
(deleted, nothing slides in) and the tape (replaced by "no price data given"). The news is in our own
words; `data/nvidia-2026-11-25.json` names each source.
""")
code("""
c = nvidia.case()
print(c.state["tape"])
""")
code("""
for n in c.state["news"]:
    print(n["date"], n["text"])
""")
code("""
assert c.players == ("n10", "n9", "n8", "n7", "n6", "n5", "n4", "n3", "n2", "n1", "tape")
nvidia.QUESTIONS["direction"]["criteria"]
""")
md("""
**Read.** Newest first, as the desk sends news to a judge. Two items say the price fell (n7, n10);
two are the quarter (n3, n4); two are the reinstatement and the rally that followed (n5, n6).

**Try.** Before going on, write down the three items you would expect to raise p(fall) most.
""")

md("""
## 2 · A judge you can read: the method before any money

**Why.** On a judge whose rule we know, we can check the method. `nvidia.rule` starts at 0.25 and adds
0.30 if *any* item says the price fell, 0.10 for the testimony, 0.10 for the tape, and takes 0.15 off
if *any* item mentions revenue and 0.05 for the 30% rally. Two pairs of twins, on purpose.
""")
code("""
rule = nvidia.run_rule().value            # all 2,048 coalitions, repeats, shuffles: a function, free
print(rule.reading.word, "·", rule.quote.calls, "calls")
print(text(rule, c))
""")
code("""
R = nvidia.RECORD["rule"]
assert all(nvidia.near(rule.attribution.values[k], R["shapley"].get(k, 0.0)) for k in c.players)
assert all(nvidia.near(rule.attribution.loo[k], R["loo"].get(k, 0.0)) for k in c.players)
assert nvidia.near(rule.attribution.gap, 0.0)  # Shapley values add up to the whole move
""")
code("""
bars(rule, c)
""")
md("""
**Read.** n7 and n10 each get **0.15** by Shapley and **0.00** by leave-one-out: take either out and
the other still says "fell". The revenue twins (n3, n4) hide the same way at -0.075. Leave-one-out is
betlab101's probe; this is its blind spot. The rings on the chart are leave-one-out.

**Try.** Make the rule need *both* "fell" items (an AND): leave-one-out then hands out 0.30 twice for a
move of 0.30, and the Shapley values still add up.
""")

md("""
## 3 · The plan, the quote and the ledger

**Why.** A real judge costs money and can't be asked twice for free. The plan is data: both ends, each
fact left out, 20 sampled orders, the full state several times (the noise; five by default, three when
this ledger was paid) and in five other orders (the order floor). Without `pay=True` you get a quote;
with every answer already in the ledger you get the explanation and pay nothing.
""")
code("""
jev = nvidia.run(TypeSafe()).value        # no pay=True: every answer is in the ledger
print(jev.quote)
assert jev.quote.calls == 0
assert jev.quote.cached == nvidia.RECORD["jev"]["calls"]
""")
md("""
**Read.** 177 requests, each keyed by the SHA-256 of the exact bytes sent. Change one word of a
headline and every request holding it is new; the others stay cached.
""")

md("""
## 4 · Jev: the floors first, then the reading

**Why.** Nothing is named below the judge's own noise or below what order alone does (five shuffles).
The line is the largest of the stated 0.05, the noise line and the order floor. For sampled orders the
noise line is the larger of two things: the answers' noise carried through the twenty orders, and the
spread between the two halves of the orders.
""")
code("""
f, J = jev.floors, nvidia.RECORD["jev"]
print("order floor", round(f.order_floor, 3), "· noise line", round(f.noise_line, 3), "from", f.noise_from)
assert nvidia.near(f.order_floor, J["order_floor"])
assert nvidia.near(f.noise_line, J["noise_line"])
assert nvidia.near(jev.line, J["line"])
""")
code("""
print(text(jev, c))
assert jev.reading.word == J["word"]
assert tuple(k for k, _ in jev.reading.carries) == J["carries"]
assert (jev.reading.hidden_from_loo, jev.reading.unsettled) == (J["hidden_from_loo"], J["unsettled"])
""")
code("""
bars(jev, c)
""")
code("""
waterfall(jev, c)
""")
md("""
**Read.** p(fall) goes from 0.06 with no news to 0.60 with all of it. Above the line of 0.11 three items
carry it: "fell about 7%" (n7, +0.27), "fell 8% at the open" (n10, +0.17) and the resignation (n1,
+0.12). **n10 is the rule's twin, in real news**: leave-one-out gives it -0.05, because n7 still says it.
The report marks n1 **unsettled**: its two halves (+0.19 / +0.05) lie further apart than the line.

Leave-one-out alone could have named none of the three here. Its column is one difference per fact, and
with three repeats behind the noise its line is 0.24. Three repeats are too few to pin a judge's noise,
which is why the default is five now.

**Try.** `jev.floors.loo_noise_line` against `jev.floors.noise_line`: the same noise, held against one
difference and against an average over twenty orders.
""")

md("""
## 5 · Decisions: deterministic, and order-bound

**Why.** The same question to OpenAI's Decisions API, same state, same plan.
""")
code("""
dec, D = nvidia.run(Decisions()).value, nvidia.RECORD["decisions"]
print(text(dec, c))
""")
code("""
print("repeats", dec.floors.repeats, "· the same eleven facts in five other orders:", dec.floors.shuffles)
assert dec.reading.word == D["word"]
assert nvidia.near(dec.line, D["line"])
assert nvidia.near(min(dec.attribution.loo.values()), D["largest_loo"])
""")
code("""
bars(dec, c)
""")
md("""
**Read.** Decisions answers the same request identically (the repeats), yet the same facts in another
order move p(fall) by up to **0.30**, almost the whole move of 0.33. Deleting a single item swings it by
up to **0.44**. Shapley spreads that out, and nothing clears the line: the reading is **hidden**. The
tape comes closest (+0.26, leave-one-out -0.01). On desk101's states it was the same (2026-11-25).

**A borderline word.** The move (0.33) clears the order floor (0.30) by three points, and five
shuffles give only a lower bound on that floor: with more orders the reading may well become
"below the order floor".

**Try.** Compare the tape's value for Jev (-0.07) and for Decisions (+0.26). Same numbers, read in
opposite directions.
""")

md("""
## 6 · Before trusting any of it: the planted cases

**Why.** Three invented markets with known answers: one decisive headline, one unrelated headline, and
the decisive headline stated twice. These are betlab101's stored answers from 2026-11-21, no call.
""")
code("""
from movedby.controls import CASES, planted, verdict

P = planted()
for judge in ("jev", "decisions"):
    for name in CASES:
        print(judge, verdict(name, P[name].case.players, nvidia.planted_answers(name, judge), P[name].marked))
""")
code("""
gates = [verdict(n, P[n].case.players, nvidia.planted_answers(n, j), P[n].marked)
         for j in ("jev", "decisions") for n in ("single", "irrelevant")]
assert all(v.passed for v in gates)
""")
md("""
**Read.** Both judges find the decisive headline and ignore the unrelated one on its totals. Both hide
the planted twin from leave-one-out, as Jev hid n10 above. The irrelevant gate reports Decisions' one
step of -0.20 that its totals cannot see.

---

## Stop here. That is one sitting.

**What the method does not show.** How the answer responds to its input, not what happens inside the
model. "Removed" means deleted (or "no price data given" for the tape); another convention gives other
numbers. A per-fact number averages over how facts work together. And nothing here says the market will
fall: p(fall) is the judge's number, not a forecast we stand behind.

**Five questions for the next sparring session**
1. Jev names three items, two of which say the same thing. Should a report name a *story* (n7 + n10)
   instead of headlines, and who decides what a story is?
2. Decisions' order floor is 0.30. A property of the judge, or of a JSON list in which position carries
   meaning? In production, would you shuffle, average over orders, or not use it for attribution?
3. The tape is -0.07 for Jev and +0.26 for Decisions. Which reading goes on a page, and with what caveat?
4. Twenty orders left n1 at +0.19 / +0.05, and the report marks it unsettled. Pay about 200 more calls
   (under a cent) to settle it, or leave the mark?
5. On Dec 3 the outcome scores the forecast, not the explanation. What would it take to say a judge
   "leaned on the right news"? How many such cases?
""")

md("""
## 7 · After the close on 2026-12-03: the market answers

**Why.** With the outcome known, the target becomes the loss: a positive value means the fact made the
forecast worse. Changing the target changes no request, so this costs nothing.
""")
code("""
OUTCOME = 0   # NVDA closed at $150.57 on 2026-12-03, 0.9% above $149.30: within 3%, so not a fall
if OUTCOME is not None:
    from movedby.target import Loss
    scored = nvidia.run(TypeSafe(), target=Loss(nvidia.TARGET, OUTCOME)).value
    print(text(scored, c))
""")

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"] = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                  "language_info": {"name": "python"}}
nbf.write(nb, OUT)
print(f"{OUT}: {len(cells)} cells, {sum(c.cell_type == 'code' for c in cells)} code")
