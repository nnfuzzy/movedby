From the [movedby README](https://github.com/nnfuzzy/movedby#readme): the three judges, what each takes, and where a key goes.

# Judges and keys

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
