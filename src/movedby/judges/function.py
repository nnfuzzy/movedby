"""Any Python function as a judge: `fn(state, questions) -> answers`.

For the test zoo, for the examples that run without a key, and for a rule you want to
check before paying for a model. A function that raises is a failed call, kept as a row.

A function is not a pinned model: its code can change between two runs while its name
stays. So by default every new `Function` is asked afresh and takes nothing from the
ledger. Give it a `version` and you vouch that this name and version answer the same way:
then its answers are reused like a pinned model's.
"""

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from movedby.answers import Answers
from movedby.judges.base import AskError, Limits, Price, Served, Transport
from movedby.result import Err, Ok, Result

FREE = Price(per_call=0.0)


@dataclass(frozen=True)
class Function:
    fn: Callable[[Mapping, Mapping], Answers]
    name: str = "function"
    price: Price = FREE
    version: str | None = None
    limits: Limits | None = None  # what one request may hold, when the thing behind the function states it
    instance: str = field(default_factory=lambda: uuid.uuid4().hex[:12], init=False, repr=False,
                          compare=False)

    def request(self, state: Mapping, questions: Mapping) -> dict:
        who = f"@{self.version}" if self.version else f"#{self.instance}"
        return {"url": f"function:{self.name}{who}", "body": {"state": state, "questions": questions}}

    def send(self, request: Mapping) -> Result[dict, AskError]:
        try:
            answers = self.fn(request["body"]["state"], request["body"]["questions"])
        except Exception as e:
            return Err(Transport(None, f"{self.name}: {type(e).__name__}: {e}"))
        return Ok({"model": self.name, "answers": answers})

    def parse(self, body: Mapping) -> Result[Served, AskError]:
        return Ok(Served(body["answers"], body["model"], {}))
