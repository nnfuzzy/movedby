"""Jev, TypeSafe's System One model: `POST /v1/systemone`, the state as a JSON object.

Questions are sent as declared (`{id: {type, instructions, criteria}}`, types `noul`,
`choice`, `score`); answers come back keyed by id. The model is pinned (`jev-latest`
is an alias that moves: it went from 1.13 to 1.14 on 2026-10-14) and checked on every
answer. The same shape serves Kairos behind the Minara gateway (`movedby.judges.kairos`).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

import httpx

from movedby.answers import Answer, NoulAnswer, Refusal
from movedby.judges.base import (
    AskError,
    Limits,
    Malformed,
    ModelMoved,
    Price,
    Served,
    graded,
    numbers,
    post,
    probability,
)
from movedby.result import Err, Ok, Result

# TypeSafe's models page, read 2026-12-06: jev-1.14.0 costs USD 0.042 per million input tokens and
# output tokens are free. Until 0.2.0 this was a flat 0.012 US cents a call, the betlab101 pilot's
# average for its own, longer states; on the tutorial's states that was three to four times too much.
#
# The quote's bound, measured 2026-12-06 on 396 billed calls of the shipped ledgers and on 177 of
# a case of the same day: Jev bills about 220 tokens with every call and about 0.4 for each character
# of the request, so 0.5 a character alone was under every call with few facts (0.92 a character on a
# state with none). 260 and 0.45 hold every one of those calls, the closest by 31 tokens.
PRICE = Price(per_input_token=0.042 / 1_000_000, tokens_per_call=260, tokens_per_char=0.45)


@dataclass(frozen=True)
class TypeSafe:
    model: str = "jev-1.14.0"
    url: str = "https://api.typesafe.ai/v1/systemone"
    key_env: str = "TYPESAFE_API_KEY"
    api_key: str | None = field(default=None, repr=False)
    timeout: float = 60.0
    client: httpx.Client | None = field(default=None, repr=False, compare=False)
    name: str = "jev"
    price: Price = PRICE
    limits: Limits = Limits(options=(1, 255), levels=(1, 10))  # docs.typesafe.ai, the primitives, read 2026-12-06

    def request(self, state: Mapping, questions: Mapping) -> dict:
        return {"url": self.url, "body": {"model": self.model, "state": state, "questions": questions}}

    def send(self, request: Mapping) -> Result[dict, AskError]:
        return post(request["url"], request["body"], key_env=self.key_env, api_key=self.api_key,
                    timeout=self.timeout, client=self.client)

    def parse(self, body: Mapping) -> Result[Served, AskError]:
        return served(body, self.model)


def served(body: Mapping, model: str) -> Result[Served, AskError]:
    """A System One answer, read: the model must be the one expected, every answer of a known type."""
    if body.get("model") != model:
        return Err(ModelMoved(model, body.get("model")))
    answers = body.get("answers")
    if not isinstance(answers, Mapping):
        return Err(Malformed(f"no answers object in {str(body)[:200]}"))
    out = {}
    for question, raw in answers.items():
        match read(question, raw):
            case Ok(answer):
                out[question] = answer
            case Err() as failed:
                return failed
    return Ok(Served(out, model, numbers(body.get("usage"))))


def read(question: str, raw) -> Result[Answer, AskError]:
    kind = raw.get("type") if isinstance(raw, Mapping) else None
    match kind:
        case "noul":
            match probability(question, raw.get("noul")):
                case Ok(p):
                    return Ok(NoulAnswer(p))
                case Err() as failed:
                    return failed
        case "choice" | "score":
            return graded(question, kind, raw.get("probabilities") or {}, raw)
        case "refusal":
            return Ok(Refusal(str(raw.get("reason") or "")))
    return Err(Malformed(f"answer to {question!r} has an unknown type {kind!r}"))
