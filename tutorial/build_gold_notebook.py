"""Writes tutorial/gold.ipynb. From movedby/, with the tutorial group:

    uv run --group tutorial python tutorial/build_gold_notebook.py tutorial/gold.ipynb
    uv run --group tutorial jupyter nbconvert --to notebook --execute --inplace tutorial/gold.ipynb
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
# The banks said rally. The price said no. Gold on 2026-12-02

**Wednesday morning, 2 December 2026.** You remember the headlines from the autumn: every bank had a
year-end target for gold far above the price. Two weeks ago UBS said **$4,500**. This morning gold stands
at **$3,617**, a third below its January record of $5,589, and UBS has just cut the same target to
$4,250. That is still 17% above the price, four weeks before the year ends. The Fed meets next week and
the market expects it to raise rates again.

You ask three decision models one typed question: *where does gold close on Thursday 10 December, the
day after the Fed decides: more than 3% lower, within 3%, or more than 3% higher than Tuesday's close?*
Then you ask what this notebook is about: **what moved each answer.** The banks, the Fed, or the price
itself? We explain **p(rise)**, the rally.

**How this notebook runs.** Every answer the judges gave is in `gold.ledger.jsonl`. Nothing here calls a
provider or needs a key. Jev and Decisions were asked on Friday 4 December, two days after the case was
taken: 550 calls, none failed, about 2.3 US cents. Kairos was asked on Sunday 6 December: 62 calls,
none failed, no price known. Part 9 scores the live case: gold closed at $3,682.59 on 10 December, within 3%.

Everything said about a judge below is about **this case, asked on that day, with the floors printed
beside it.** It is one case and no rate.

| part | what happens | the lesson it is there for |
|---|---|---|
| 1 | the case: a state, eleven facts, one question | a fact is something you can take out |
| 2 | a judge you can read | three items that each suffice hide each other |
| 3 | the banks as one voice | a story is left out at once |
| 4 | the bill, before anything is paid | parts share requests; the plan is data |
| 5 | three judges on Wednesday's question | the floors come before the reading |
| 6 | the banks as one voice, for the real judges | what a group is worth when its members hide |
| 7 | the forecast as a dial | "removed" means what the removal rule says |
| 8 | four weeks earlier: a case that is over | a fact can move a judge the wrong way |
| 9 | 10 December | the market's answer |
""")
code("""
%matplotlib inline
import gold

from movedby.judges import Decisions, Kairos, TypeSafe
from movedby.plot import bars, waterfall
from movedby.report import text
from movedby.run import Explanation
from movedby.target import Choice, Loss

JUDGES = {"jev": TypeSafe(), "decisions": Decisions(), "kairos": Kairos()}
""")

md("""
## 1 · Wednesday morning: the case

**Why.** A judge reads one JSON state. The facts are the parts of it we may take out: ten news items
(deleted, nothing slides in) and the tape (replaced by "no price data given"). The news is in our own
words and `data/gold-2026-12-02.json` names the page each item was checked on. The tape is one sentence
made from the daily closes; the sentence ships, the closes do not.
""")
code("""
c = gold.case()
print(c.state["tape"])
""")
code("""
sources = {n["id"]: n for n in gold.load()["news"]}
for fact in c.facts[:-1]:
    n = sources[fact.id]
    print(f"{fact.id:<14} {n['date']}  {n['text']}")
""")
code("""
print(c.questions["direction"]["instructions"])
for option, meaning in c.questions["direction"]["criteria"].items():
    print(f"  {option}: {meaning}")
assert c.players == ("ubs-dec", "ism", "odds", "hormuz", "dollar", "specs", "ubs-nov", "waller", "goldman",
                     "central-banks", "tape")
""")
md("""
**Read.** Three items are bank forecasts (`ubs-dec`, `ubs-nov`, `goldman`). Four are about the Fed and
the dollar (`ism`, `odds`, `dollar`, `waller`). Two are about who holds gold (`specs`,
`central-banks`). One is the Strait of Hormuz, and one is the price itself.

A judge is sent the dates and the texts. It is not sent the ids or the sources.

**Try.** Before you run anything else, write down which of the eleven you expect to move a forecast for
the next seven trading days the most, and in which direction. You will check it in part 5.
""")

md("""
## 2 · A judge you can read

**Why.** Before paying a model, run the method on a judge whose inside you can see. `gold.rule` is six
lines of Python. Three of its rules matter here:

- it adds 0.15 to p(rise) if *any* item speaks of a "gold target" (all three bank items do);
- it takes 0.10 off if *any* item speaks of a "rate increase" (the futures and the governor both do);
- `ism` and `specs` do nothing at all.
""")
code("""
import inspect
print(inspect.getsource(gold.rule))
""")
code("""
rule = gold.run_rule().value          # every coalition of eleven facts: 2,048 calls of a function, free
print(text(rule, c))
""")
code("""
R = gold.RECORD["rule"]
assert all(gold.near(rule.attribution.values[k], R["shapley"].get(k, 0.0)) for k in c.players)
assert all(gold.near(rule.attribution.loo[k], R["loo"].get(k, 0.0)) for k in c.players)
assert gold.near(rule.attribution.gap, 0.0)   # Shapley values add up to the whole move
assert set(rule.reading.hidden_from_loo) >= {"ubs-dec", "ubs-nov", "goldman"}
bars(rule, c)
""")
md("""
**Read.** Take any one bank item out and the rule's answer does not move: the other two still say
"gold target". Leave-one-out therefore gives each of the three **zero**, although together they are the
largest thing in the state. The Shapley values see it, and share the 0.15 as 0.05 each. The same holds
for the two items about a rate increase.

This is the first lesson, and it matters for this case more than for most: **news repeats itself.**
Three banks, two Fed items. Whoever reads a real judge with leave-one-out alone would conclude that
forecasts do not matter.

**Try.** In `gold.rule`, change the bank rule so that it needs *two* of the three items. Run the cell
again: leave-one-out now gives each bank 0.15 while the whole move through the banks is still 0.15.
Leave-one-out does not add up; the Shapley values still do.
""")

md("""
## 3 · The banks as one voice

**Why.** If three items are one piece of news told three times, ask about them as one. A *story* is a
group of facts left out at once. The case names three: the banks, the Fed and the dollar, who holds
gold. Everything else stays on its own.
""")
code("""
cs = gold.case(stories=True)
for story in cs.stories:
    print(" + ".join(story))
""")
code("""
rule_stories = gold.run_rule(stories=True).value
print(text(rule_stories, cs))
assert gold.near(rule_stories.attribution.values["ubs-dec+ubs-nov+goldman"], gold.RECORD["rule"]["banks"])
""")
md("""
**Read.** Left out together, the banks are worth the whole 0.15, and the Fed story the whole 0.10 the
other way. Nothing was hidden by a twin.

A story is your claim, not the method's: you decide which items belong together. Part 6 asks the same
of the real judges, where nobody can read the rule.
""")

md("""
## 4 · The bill, before anything is paid

**Why.** A real judge costs money and cannot be asked twice for free. The plan is data: every request is
known before the first call, so the quote is exact in calls. Six parts are asked of each judge.
""")
code("""
for name, judge in JUDGES.items():
    new, usd = gold.bill(judge)
    cost = "no price known" if usd is None else f"at most about ${usd:.3f}"
    print(f"{name}: {sum(new.values())} calls in all; still to pay: {cost}")
    for part, n in new.items():
        print(f"    {part:<28} {n:>4}")
    assert new == gold.RECORD["calls"][name]
""")
md("""
**Read.** Three things to see.

- **The published dose of the dial costs nothing.** It is the live state, byte for byte, so its answers
  are the live part's answers. A request is keyed by the SHA-256 of the exact bytes sent.
- **The banks as one voice costs three calls**, one per story left out. Everything else it needs, the
  live part has asked already.
- **Kairos gets less.** It has no price we know of, so it is held to a cap in calls and asked
  leave-one-out only. After part 2 you know what that cannot see.

Jev and Decisions were paid on 4 December with the first two lines below, Kairos on 6 December with
the third:

```
python tutorial/gold.py --judge jev --pay
python tutorial/gold.py --judge decisions --pay
python tutorial/gold.py --judge kairos --pay
```

A second start asks only what has no answer yet. With the shipped ledger all three ask nothing.
""")

md("""
## 5 · Three judges on Wednesday's question

**Why.** The floors come first. Nothing is named below the judge's own noise (the same request five
times) or below what order alone does (the same facts in five other orders). The line is the largest of
the stated 0.05, the noise line and the order floor.
""")
code("""
live = {name: gold.run(judge) for name, judge in JUDGES.items()}
for name, result in live.items():
    print(f"--- {name} ---")
    if isinstance(result.value, Explanation):
        print(gold.floors_text(result.value))
        print()
    gold.show(result, c)
    print()
""")
code("""
gold.overview("live")          # p(rise): the rally
""")
code("""
P = gold.RECORD["paid"]
jev, dec, kai = live["jev"].value, live["decisions"].value, live["kairos"].value
assert (round(jev.attribution.none, 2), round(jev.attribution.full, 2)) == P["jev"]["rise"]["ends"]
assert tuple(k for k, _ in jev.reading.carries) == P["jev"]["rise"]["carries"] == ("hormuz",)
assert dec.reading.word == P["decisions"]["rise"]["word"] == "saturated"
assert (round(kai.attribution.none, 2), round(kai.attribution.full, 2)) == P["kairos"]["rise"]["ends"]
assert tuple(k for k, _ in kai.reading.holds_back) == P["kairos"]["rise"]["holds_back"]
bars(jev, c)
""")
md("""
**Read.** The numbers are p(rise), a close more than 3% higher on 10 December.

- **No judge puts the rally first.** Jev gives it 0.25, Kairos 0.27. Decisions gives it 0.00, five times
  out of five.
- **Jev moved, and the fact it names is not a bank.** It goes from 0.03 with no fact to 0.25 with all
  eleven. Order alone moves its answer by 0.10, so the line is 0.10, and one fact clears it:
  `hormuz`, +0.12 (0.125 before rounding). The three bank items come to +0.06 (`ubs-nov`), +0.02 (`ubs-dec`) and -0.01
  (`goldman`).
- **Decisions reads `saturated`.** Its answer for a rise is at zero with no fact and at zero with every
  fact. There is nothing to attribute. "What moved the rally" has no answer for a judge that never left
  the floor, and the reading says so instead of printing eleven small bars.

- **Kairos starts high and the news takes it down.** With no fact it gives the rally 0.42, with all
  eleven 0.27. It was asked leave-one-out only (part 4), so each of its numbers is one fact taken out,
  and a story told three times could hide from it (part 2). One item carries its rally: UBS's cut target
  (+0.06). Two hold it back: the rate odds (-0.10) and the central banks' buying (-0.07). Its floors
  are small: the same request gave 0.27 four times and 0.26 once, five other orders 0.25 to 0.29.

A judge that is sure about one option can still be undecided about the others. So ask about the option
it is undecided on: the same answers from the ledger, another target, no call.
""")
code("""
gold.overview("live", target=gold.FALL)          # p(fall): a close more than 3% lower
""")
code("""
dec_fall = gold.run(Decisions(), "live", target=gold.FALL).value
print(gold.floors_text(dec_fall))
assert len(set(dec_fall.floors.repeats)) == 1
assert (min(dec_fall.floors.shuffles), max(dec_fall.floors.shuffles)) == (0.12, 0.84)
assert dec_fall.reading.word == P["decisions"]["fall"]["word"] == "below the order floor"
""")
md("""
**Read.**

- **Decisions on a fall: the order of the news matters more than the news.** It says 0.42, the same
  number five times. With the same eleven facts in five other orders it says 0.12, 0.16, 0.32, 0.47 and
  0.84. The whole move from no fact to every fact is 0.40; order alone does 0.42. Nothing can be named,
  and the honest summary of this judge on this case is: no rally, and between "fall" and "within 3%" it
  depends on which item came first.
- **Jev on a fall names four facts.** The dollar (+0.20) and the rate odds (+0.16) raise it. Hormuz
  (-0.16) and the tape (-0.13) lower it.
- **The tape is worth a second look.** A price that fell on 14 of 20 sessions makes Jev's fall *less*
  likely and its rise more likely. On this case Jev reads the fallen price as room for a rebound, not
  as a trend.
- **Kairos puts the fall first: 0.64**, up from 0.25 with no fact. The rate odds (+0.17), the central
  banks' buying (+0.09) and Hormuz (+0.08) raise it. UBS's cut target lowers it (-0.07).
- **The same two items, the other sign.** Compare like with like, each fact left out alone. Hormuz
  lowers Jev's fall by 0.18 and raises Kairos's by 0.08. The central banks' buying lowers Jev's fall by
  0.09 and raises Kairos's by 0.09. Two judges, one state, and the same items counted in opposite
  directions: on this case.

**Your note from part 1.** Did you expect a bank item? Or the Fed? For Jev's rally it was a strait.

**Try.** Run `gold.overview("live", target=Choice("direction", "flat"))`. Where did the probability go
that the news took away from "within 3%"?
""")

md("""
## 6 · The banks as one voice, for the real judges

**Why.** Part 2 showed that three items which each suffice get nothing from leave-one-out. For a real
judge we cannot read the rule, so we ask: what are the three bank items worth when they leave together?
Three more calls per judge.
""")
code("""
voices = {name: gold.run(judge, "the banks as one voice") for name, judge in JUDGES.items()}
for name, result in voices.items():
    print(f"--- {name} ---")
    gold.show(result, cs)
    print()
""")
code("""
for name in JUDGES:
    story = voices[name].value
    print(f"{name}: the banks together {story.attribution.values[gold.BANKS]:+.2f}, line {story.reading.line:.2f}")
    assert gold.near(story.attribution.values[gold.BANKS], P[name]["banks"])
    assert gold.near(story.reading.line, P[name]["banks_line"])
""")
md("""
**Read.** Hold the story's number against the three single numbers of part 5.

- **Jev: the three banks together are worth +0.12.** Their single values were +0.06, +0.02 and -0.01,
  so they add a little to each other. This is not the rule judge's pattern of a large story behind
  three zeros: Jev does not move much on forecasts, said three times or once. For comparison, Hormuz
  alone is +0.10 here and the tape +0.15.
- **And +0.12 is not named.** This plan compares single answers, so its line is 0.15, where the
  sampled orders of part 5 had 0.10. A number is held to the line of the plan that made it, never to
  another plan's.
- **Decisions: 0.00 for every story.** Still at the floor.
- **Kairos: the banks together +0.06**, at its line of 0.05. That is the newest UBS item alone (+0.06
  in part 5); the two older bank items add nothing to it. The four Fed items as one story hold its
  rally back by 0.18, more than any single one of them (the rate odds, -0.10).

A *cut* target is two messages at once: a forecast above the price, and a downgrade. Part 8 shows which
of the two Jev heard four weeks earlier.
""")

md("""
## 7 · The forecast as a dial

**Why.** Taking a fact out answers "what if nobody had said it". It does not answer "what if it had
said the opposite". So we turn the newest item like a dial and leave everything else as it is:

- **as published**: UBS cut its end-2026 target to $4,250 from $4,500;
- **planted: raised**: to $4,900, with the advice to buy now;
- **planted: slashed**: to $3,400, below the price, with the advice to sell into rallies.

The two planted versions are **invented for this part**. They are no news and are marked as planted
wherever they appear.
""")
code("""
for dose, planted in gold.DOSES.items():
    print(f"{dose:<18} {planted or gold.case().state['news'][0]['text']}")
""")
code("""
print(f"{'judge':<10} {'dose':<18} {'without it':>10} {'with it':>8} {'move':>6} {'line':>6}  reading")
for name, judge in JUDGES.items():
    for dose in gold.DOSES:
        result = gold.run(judge, f"the dial: {dose}")
        if isinstance(result.value, Explanation):
            a, r = result.value.attribution, result.value.reading
            print(f"{name:<10} {dose:<18} {a.none:>10.2f} {a.full:>8.2f} {a.full - a.none:>+6.2f} "
                  f"{r.loo_line:>6.2f}  {r.word}")
        else:
            print(f"{name:<10} {dose:<18} not paid yet")
""")
code("""
for name in JUDGES:
    for dose in gold.DOSES:
        ex = gold.run(JUDGES[name], f"the dial: {dose}").value
        assert (round(ex.attribution.full, 2), ex.reading.word) == P[name]["dial"][dose]
""")
md("""
**Read.** `without it` is the same number in all three rows of a judge: the state with the item taken
out. `with it` is the dose.

- **Jev follows the dial.** Slashed: the rally goes from 0.21 to 0.06, past its line, and the item is
  named as holding it back. Raised: from 0.21 to 0.49, the largest move in this notebook.
- **The raised dose is not named, and the reason is the lesson.** With the raised target in the state,
  Jev's answer runs from 0.23 to 0.54 over five other orders. The order floor of *that* state is 0.31,
  larger than the move of 0.28. The slashed state has a floor of 0.08. Each dose is a different
  request and has its own floors.
- **As published: +0.04.** A target that has just been cut and still stands 17% above the price is, for
  Jev on this case, close to no news. That is Wednesday morning's puzzle in one number.
- **Decisions: 0.00, 0.02, 0.00.** Even a raised target with the advice to buy leaves its rally at
  0.02.
- **Kairos names the published cut and neither planted dose.** As published: 0.20 to 0.27, over its
  line. Slashed below the price: 0.20 to 0.18, `flat`. Raised: 0.20 to 0.31, and not named, for the
  reason Jev's raised dose is not: with the raised target in the state its answer runs from 0.33 to
  0.50 over five other orders, an order floor of 0.19.

So Jev hears a bank that says something new, in either direction, and barely hears one that repeats
itself. Two planted doses on one item of one case: a reading, not a law.

**Lesson.** "Removed" means what the removal rule says. Deleting, replacing by a neutral sentence and
replacing by the opposite are three different questions, and an explanation has to name which it asked.
""")

md("""
## 8 · Four weeks earlier: a case that is over

**Why.** Wednesday's question has no answer yet. The same question on **5 November** has one. That day
Goldman Sachs cut its target to $4,150 with gold at $4,114, the funds held a record tonnage, and the
market gave a December rate increase four chances in five. Seven sessions later gold closed at $3,864:
**6.1% lower.**

This case was written on 2 December by someone who knew the end. Its five items were chosen with that
knowledge, which a case taken on the day does not suffer from. Read it as an exercise in scoring, not as
evidence about a judge.
""")
code("""
cb = gold.case("back")
print(cb.state["tape"])
print()
for fact in cb.facts[:-1]:
    print(f"{fact.id:<14} {cb.state['news'][fact.path[1]]['date']}  {cb.state['news'][fact.path[1]]['text']}")
print()
print(gold.load("back")["outcome"])
""")
code("""
for option in ("fall", "flat", "rise"):
    said = {name: gold.run(JUDGES[name], "four weeks earlier", target=Choice("direction", option)).value
            for name in JUDGES}
    row = "   ".join(f"{name} {ex.attribution.full:.2f}" for name, ex in said.items())
    print(f"p({option}) on 5 November:  {row}")
    assert all(round(ex.attribution.full, 2) == P[name]["back"][option] for name, ex in said.items())
""")
code("""
gold.overview("four weeks earlier", target=gold.FALL)
""")
md("""
**Read.** Gold then fell 6.1%. On 5 November Jev and Decisions had "within 3%" as their first choice:
Jev with 0.52, Decisions with 0.92. Jev left 0.36 for the fall. Decisions left 0.07. Kairos had the
fall first, with 0.56. With no fact at all it already gave the fall 0.31, where the other two gave it
0.01 and 0.02; what the six facts added is 0.25. Two clear its line: the rate odds raise the fall
(+0.16) and the tape lowers it (-0.07). Kairos was asked each fact left out, not every coalition.

With six facts, Jev and Decisions were asked **every** coalition: 64 requests, exact Shapley values, no
sampling. For Jev's fall three facts carry: Goldman's cut (+0.28), the rate odds (+0.19) and the Fed's
September increase (+0.14).

Now the question changes from "what moved the answer" to **"what made the forecast better or worse"**.
The outcome was a fall, so we score p(fall) against 1 with the Brier loss. A fact with a *negative*
number lowered the loss: it pushed the judge towards what happened.
""")
code("""
scored = Loss(Choice("direction", "fall"), 1.0)
for name, judge in JUDGES.items():
    print(f"--- {name}: the Brier loss of p(fall), outcome fall ---")
    gold.show(gold.run(judge, "four weeks earlier", target=scored), cb)
    print()
""")
md("""
**Read.**

- **Jev's loss fell from 0.98 to 0.41**, and the item that lowered it most was Goldman's cut (-0.37),
  then the rate odds (-0.29) and the Fed's increase (-0.20). On that day Jev read the bank's *cut* as
  bad news for gold, not as a forecast above the price, and that reading pointed the right way.
- **The record fund holdings and the central-bank buying each raised the loss by 0.11.** Both are sound
  facts. This once they pointed away from what happened.
- **Decisions' loss went from 0.96 to 0.87.** Almost sure of "within 3%", it had little to lose or gain
  from any single item, and the reading is `below the order floor`.
- **Kairos's loss went from 0.48 to 0.19**, and one item lowered it past the line: the rate odds
  (-0.16). It starts lower than the other two because its answer with no fact is not near zero.

A fact can move a judge a long way and move it the wrong way. One settled case, chosen afterwards, says
nothing about a judge's skill. The mean over many cases does.

**Try.** Change the outcome in `scored` to 0.0, as if gold had not fallen. Every sign flips. The
attribution of a loss is about the outcome as much as about the judge.
""")

md("""
## Stop here: what this case taught

**About the three judges, on this case: Jev and Decisions asked on 2026-12-04, Kairos on 2026-12-06.**

1. **The banks did not move the answer much.** Three forecasts above the price are worth +0.12 together
   on Jev's 0.25 for a rally, under the line; nothing on Decisions; +0.06 on Kairos's 0.27, at its line.
2. **A cut target is two messages.** Still above the price, and lower than before. On 5 November Jev
   took Goldman's cut as its strongest push towards a fall.
3. **Jev hears a bank that says something new.** Slashed: 0.21 to 0.06. Raised: 0.21 to 0.49. Cut but
   still far above the price, as published: +0.04.
4. **Decisions rules the rally out and cannot settle the rest.** 0.00 for a rise whatever it is given;
   for a fall, 0.12 to 0.84 by the order of the same eleven facts.
5. **For Jev the fallen price speaks for a rebound**, not for a trend.
6. **Kairos puts the fall first on both days**: 0.64 for 10 December, 0.56 on the settled case. The
   rate odds are its largest item both times. It was read by leave-one-out only, and it counts the
   strait and the central banks' buying towards a fall where Jev counts both against one.

**About the method.**

7. **News repeats itself, and leave-one-out is blind to it.** Three items that each suffice get zero
   each. Use sampled orders, or leave the story out at once.
8. **Explain the option the judge is undecided about.** `saturated` is a finding, and the same ledger
   answers another target for nothing.
9. **A number is held to the line of its own plan.** 0.10 for the sampled orders, 0.15 for the stories,
   0.31 and 0.08 for two doses of one item.
10. **"Removed" has a rule.** Deleted, and replaced by the opposite, are different questions.
11. **The plan is data.** Every request is known before the first call, parts share what they can, and
    the published dose cost nothing.
12. **A case written afterwards is an exercise, and one case carries no rate.**

**What this notebook does not show.** Whether any judge is right about 10 December. Whether the same
holds on another day or another asset. What happens inside a model: a vendor can change the model
behind a name, and the ledger rows carry the served id (`jev-1.14.0`, `gpt-6-luna`, `kairos`) and the
time. Kairos is documented with a return template for 15 minutes, 1 hour and 4 hours; the question here
is ours, over six trading days, so its readings are of this question and not of that template. It was
asked two days after the other two, with the same state. And the news is in our own words, checked
against news pages and one dealer's weekly review, not against the banks' own notes.

**Sparring questions.**

1. In part 2 the three banks get 0.05 each. What would they get if the rule needed all three?
2. Part 4 says the published dose costs nothing. What single character would you have to change in the
   state to make it cost ten calls?
3. Decisions says 0.42 for a fall five times in a row. Why is that no evidence that 0.42 is a stable
   answer?
4. In part 7 the raised dose moves Jev by 0.28 and is not named; the slashed dose moves it by 0.15 and
   is. Defend that to someone who only looks at the size of the move.
5. Part 8 scores p(fall). What would you have to believe to score p(rise) against 0 instead, and would
   the facts get the same numbers?
""")

md("""
## 9 · Thursday, 10 December: the market's answer

The Fed raised its rate on Wednesday the 9th. Gold closed at $3,682.59 on Thursday, 1.8% above the
$3,617.17 of the tape (Twelve Data, read on 2026-12-17): flat, between the 3% lines at
$3,508.66 and $3,725.69. `OUTCOME` below holds it. Run the cell: the same answers from the ledger, scored, at
no cost.
""")
code("""
OUTCOME = "flat"   # gold closed at $3,682.59 on 2026-12-10, 1.8% above $3,617.17

if OUTCOME is None:
    print("Not known yet: gold's close of 2026-12-10.")
else:
    for name, judge in JUDGES.items():
        print(f"--- {name}: the Brier loss of p({OUTCOME}), outcome {OUTCOME} ---")
        gold.show(gold.run(judge, "live", target=Loss(Choice("direction", OUTCOME), 1.0)), c)
        print()
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"},
})
nbf.write(nb, OUT)
print(f"wrote {OUT} ({len(cells)} cells)")
