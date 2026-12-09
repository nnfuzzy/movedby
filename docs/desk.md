From the [movedby README](https://github.com/nnfuzzy/movedby#readme): `movedby desk`, the window over one case and its ledger.

# The desk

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

## The live sitting

```bash
movedby desk case.json --pay             # the same window, with the bill as a button
```

![The same case opened to pay on a ledger that holds 60 of its 177 answers: the bill reads 117 new calls, 60 cached, and the button under it reads Pay: 117 calls, at most $0.0051; there is no reading yet, and the ledger's rows end with the last answer that is in](https://raw.githubusercontent.com/nnfuzzy/movedby/main/docs/desk-pay.png)

This picture is the same script on a copy of the shipped ledger cut to its first 60 answers. Nothing was asked or clicked to draw it.

With `--pay` (or `desk.show(..., pay=True)`) the bill is also a button, and its label is the quote: `Pay: 179 calls, at most $0.0069`, or `Pay: 22 calls, no price known`. Opening the window still asks nothing. A click on that button is the only thing that starts a call. It asks what its label says, under the case's budget; a quote the budget does not allow shows the refusal and no button.

While the run goes, the rows land in the ledger table, the floors gather their dots, and a counter says how many of how many. **Stop**, or closing the window, ends the run as `stop` does: no further call starts, the calls on their way are written, and the bill is quoted again for exactly what is left. Calls that failed stay rows with their error, and are asked again only by a click on a button that quotes them. There is no field for a key: keys are read from the environment, as everywhere in the library.

`import movedby` and the other commands never load Qt. The extra installs `PySide6-Essentials`; without it `movedby desk` says which extra to install and `movedby.desk.model` still gives the window's content as plain values.
