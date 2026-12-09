From the [movedby README](https://github.com/nnfuzzy/movedby#readme): what a paid run guards against, and how to stop one.

# What a paid run guards against

- **No access** (no key, 401, 403). The first call goes out alone. If it is refused, nothing is recorded and nothing else is asked, so fixing the key and running again asks everything.
- **A ledger that cannot be written.** What is still queued is cancelled, and the error says how many answers were asked and lost.
- **A failed call** (a timeout, a 500, an answer that cannot be read). It becomes a row with its error and is asked again only with `retry_failed=True` (`--retry-failed`).
- **A judge dearer than quoted.** After the first 20 calls a per-token judge's tokens per character are measured, and the rest is gated against what is left of the budget. The first quote counts a judge's own bound (`Price.tokens_per_call`, `Price.tokens_per_char`): Jev bills about 220 tokens with every call on top of its characters, so it is counted at 260 a call and 0.45 a character, and a test holds every billed call of the shipped ledgers under its quote.
- **A write that was cut off.** A last ledger line without its newline holds no row; it is skipped on reading and removed by the next write.

## Stopping a paid run

```python
import threading
from movedby.run import Stopped

halt = threading.Event()    # set it from a timer, a signal handler, another thread
result = explain(judge, case, P("against"), Exact(), ledger=ledger, line=0.05, pay=True, stop=halt.is_set)
match result:
    case Err(Stopped(written=written, left=left)):
        print(f"{written} answers are in the ledger, {left} calls were not asked")
```

`stop` is asked before each call starts. Once it says yes, no further call starts, the calls on their way finish and are written, and the result is `Err(Stopped(written, left))`. Nothing that was asked is lost and nothing is asked twice: the next run asks exactly what was left, and its reading is that of a run nobody stopped. `stop` is asked from the thread that is about to make the call, so it has to be quick and safe to call from any thread.
