From the [movedby README](https://github.com/nnfuzzy/movedby#readme): case files, and three judges side by side.

# Case files and the command line

```bash
movedby plan case.json            # the quote; calls nothing
movedby run case.json --pay       # the explanation; --json for machines
movedby control --judge jev --pay # the three planted cases and their gates (48 calls); exit 1 on a failed gate
movedby compare case.json         # the case put to Jev, Kairos and Decisions side by side; names no fact
```

A case file names the judge, the state, the facts (`list_facts` makes every item of a list a fact), the questions, the target, the estimator and the line. The format is in `movedby/casefile.py`. A malformed file comes back as a list of its problems.

A case file is trusted input: a `function` judge names a Python module, and loading the file imports it.

## Three judges, side by side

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
