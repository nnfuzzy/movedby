From the [movedby README](https://github.com/nnfuzzy/movedby#readme): the floors, the line, what gets named, and how well the line holds.

# The reading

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

## How well the line holds

Measured on a noisy judge (sd 0.02) with six facts, two of which do nothing; `tests/test_noise.py` pins it.

| | a do-nothing fact named | a +0.30 effect found | a +0.10 effect found |
|---|---|---|---|
| leave-one-out, 3 repeats | 1.5% of runs | 64% | 17% |
| leave-one-out, 5 repeats (the default) | 0.2% | 99% | 34% |
| exact Shapley, 5 repeats | 0.8% | 100% | 100% |
| sampled orders (10 pairs), 5 repeats | 0.8% | 100% | 96% |

Three repeats are too few to pin a judge's noise, which is why five is the default.

## Where it sits

Libraries such as llmSHAP attribute the text a chat model generates to parts of its prompt, and have to score how alike two generated texts are. A decision model states a probability, so movedby attributes that number directly, in probability points. What it adds is what a paid, remote judge makes necessary: floors that say when a value is noise or an effect of order, planted cases with known answers, and a quote and a ledger so that a reading is priced before it is paid and never paid twice.
